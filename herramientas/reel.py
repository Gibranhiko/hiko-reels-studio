"""Local, configuration-driven reel assembly. Network generation is always explicit."""
import argparse
import hashlib
import json
import math
import pathlib
import shutil
import re
import subprocess

import numpy as np


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def ff(args, **kwargs):
    return subprocess.run(['ffmpeg', '-y', '-hide_banner', '-loglevel', 'error', *map(str,args)], check=True, **kwargs)


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
        'format=duration:stream=codec_type,duration,width,height,r_frame_rate,sample_rate,channels',
        '-of','json',str(path)]))


def filehash(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


class Project:
    def __init__(self, config):
        self.root=config.resolve().parent
        self.c=read(config)
        self.tmp=self.root/'temporales'
        self.out=self.root/'exportaciones'
        self.fps=self.c['video']['fps']
        self.w,self.h=self.c['video']['width'],self.c['video']['height']
        if not self.c.get('scenes'):
            raise ValueError('Agrega al menos una escena')
        if not (1 <= self.fps <= 120 and self.w > 0 and self.h > 0 and not (self.w%2 or self.h%2)):
            raise ValueError('Revisa fps y dimensiones pares')
        self.frames=round(self.c['scenes'][-1]['end']*self.fps)
        self.duration=self.frames/self.fps

    def asset(self, name):
        path=(self.root/name).resolve()
        library=(self.root.parent.parent/'biblioteca').resolve()
        if not (path.is_relative_to(self.root) or path.is_relative_to(library)):
            raise ValueError('Asset outside project/library: '+name)
        return path

    def dependencies(self):
        names=[self.c['voice']['file']]
        if self.c.get('subtitles'): names.append(self.c['subtitles']['file'])
        for s in self.c['scenes']:
            media=s.get('video') or s.get('image')
            if not media: raise ValueError(f"Escena {s['id']}: falta image o video. Prepara primero el render 3D.")
            names.append(media)
        music=self.c['audio'].get('music')
        if music: names.append(music['file'])
        names.extend(x['file'] for x in self.c['audio'].get('effects',[]))
        names.extend(x['file'] for x in self.c['audio'].get('ambiences',[]))
        return sorted(set(names))

    def check(self):
        prev=0
        seen=set()
        for s in self.c['scenes']:
            if not re.fullmatch('[a-zA-Z0-9_-]+',s['id']) or s['id'] in seen:
                raise ValueError('Invalid or duplicate scene id')
            seen.add(s['id'])
            if abs(s['start']-prev)>0.001 or s['end']<=s['start']:
                raise ValueError('Invalid/non-contiguous scene '+s['id'])
            if round(s['end']*self.fps)<=round(prev*self.fps):
                raise ValueError('Escena sin fotogramas: '+s['id'])
            if not 0 <= s.get('dissolve_seconds',0) <= s['end']-prev:
                raise ValueError('Fundido fuera de escena: '+s['id'])
            if not math.isfinite(s.get('seek',0)) or s.get('seek',0)<0:
                raise ValueError('Inicio inválido: '+s['id'])
            prev=s['end']
        missing=[n for n in self.dependencies() if not self.asset(n).is_file()]
        if missing: raise FileNotFoundError('Faltan recursos: '+', '.join(missing))
        meta=probe(self.asset(self.c['voice']['file']))
        stream=next((x for x in meta['streams'] if x['codec_type']=='audio'),None)
        if not stream: raise ValueError('Narración sin audio')
        length=float(stream.get('duration') or meta['format']['duration'])
        if length>self.duration+0.5/self.fps:
            raise ValueError(f'Voz de {length:.3f}s, montaje de {self.duration:.3f}s. Extiende la última escena.')
        assets=[]
        for name in self.dependencies():
            p=self.asset(name)
            if not p.is_file(): raise FileNotFoundError(name)
            assets.append({'path':name,'bytes':p.stat().st_size,'sha256':filehash(p)})
        return {'duration':self.duration,'scenes':len(self.c['scenes']),'assets':assets,'network_calls':0}

    def render(self):
        deps=self.check()
        fingerprint=hashlib.sha256(json.dumps({'config':self.c,'assets':deps['assets'],
            'engine':filehash(pathlib.Path(__file__))},sort_keys=True).encode()).hexdigest()[:16]
        hashes={a['path']:a['sha256'] for a in deps['assets']}
        engine=filehash(pathlib.Path(__file__))
        cache=self.tmp/fingerprint
        cache.mkdir(parents=True,exist_ok=True)
        self.out.mkdir(parents=True,exist_ok=True)
        clips=[]; prev=0
        generated=[]
        for i,s in enumerate(self.c['scenes']):
            end=round(s['end']*self.fps); count=end-prev; prev=end
            target=cache/(s['id']+'.mp4')
            source_path=s.get('video') or s['image']
            visual={k:s[k] for k in ('camera','overlay','dissolve_seconds','seek','contrast') if k in s}
            key=hashlib.sha256(json.dumps([engine,self.c['video'],count,i%2,visual,
                bool(s.get('video')),hashes[source_path],
                filehash(clips[-1]) if clips and s.get('dissolve_seconds') else None],
                sort_keys=True).encode()).hexdigest()
            shared=self.tmp/'escenas'/(key+'.mp4')
            completed=cache/(s['id']+'.done')
            if shared.is_file() and not completed.exists():
                shutil.copyfile(shared,target)
                completed.touch()
                print('Reused scene',s['id'])
            if not (target.exists() and completed.exists()):
                graph=[]
                if s.get('video'):
                    source=self.asset(s['video']); meta=probe(source)
                    seek=s.get('seek',0)
                    source_n=min(count,round((float(meta['format']['duration'])-seek)*self.fps))
                    if source_n<1: raise ValueError('Video fuera de rango: '+s['id'])
                    lead=min(self.fps,max(0,(count-source_n)//2)); tail=max(0,count-source_n-lead)
                    inputs=['-ss',seek,'-i',source]
                    graph.append(f'[0:v]fps={self.fps},trim=end_frame={source_n},setpts=N/({self.fps}*TB),tpad=start_mode=clone:start={lead}:stop_mode=clone:stop={tail}[source]')
                else:
                    inputs=['-loop','1','-framerate',self.fps,'-i',self.asset(s['image'])]
                    graph.append('[0:v]null[source]')
                q=f'(on/{max(1,count-1)})'; ease=f'({q}*{q}*(3-2*{q}))'
                start,finish=s.get('camera',{}).get('zoom',[1.012,1.037] if i%2==0 else [1.037,1.012])
                zoom=f'{start}+({finish-start})*{ease}'
                oversample=1 if start==finish==1 else self.c['video'].get('oversample',3); ow,oh=self.w*oversample,self.h*oversample
                filters=f'scale={ow}:{oh}:force_original_aspect_ratio=increase,crop={ow}:{oh},setsar=1'
                contrast=float(s.get('contrast',self.c['video'].get('contrast',1)))
                if not .5<=contrast<=2: raise ValueError('Contraste entre 0.5 y 2')
                if contrast!=1: filters+=f',eq=contrast={contrast}'
                overlay=s.get('overlay')
                if overlay:
                    if not overlay['text'].isalnum(): raise ValueError('Overlay supports simple text only')
                    filters+=f",drawtext=font='DejaVu Sans':text='{overlay['text']}':fontcolor={overlay['color']}:fontsize={overlay['size']}:x=w*{overlay['x']}:y=h*{overlay['y']}:enable='gte(t,{count/self.fps-overlay['last_seconds']:.5f})'"
                if start==finish==1:
                    graph.append(f"[source]{filters},scale={self.w}:{self.h},format=yuv420p[out]")
                else:
                    graph.append(f"[source]{filters},zoompan=z='{zoom}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d=1:s={self.w}x{self.h}:fps={self.fps},format=yuv420p[out]")
                ff([*inputs,'-filter_complex_threads','2','-filter_complex',';'.join(graph),'-map','[out]',
                    '-frames:v',count,'-r',self.fps,'-video_track_timescale','12288','-an',
                    '-c:v','libx264','-threads','4','-preset','veryfast','-crf','18',target])
                dissolve=s.get('dissolve_seconds',0)
                if dissolve and clips:
                    last=cache/(s['id']+'-previous.png'); transitioned=cache/(s['id']+'-transition.mp4')
                    prior=self.c['scenes'][i-1]
                    last_index=round(prior['end']*self.fps)-round(prior['start']*self.fps)-1
                    ff(['-i',clips[-1],'-vf',f'select=eq(n\\,{last_index})','-frames:v','1',last])
                    graph=f'[0:v]trim=duration={dissolve},settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p,fps={self.fps}[old];[1:v]settb=AVTB,setpts=PTS-STARTPTS,format=yuv420p,fps={self.fps}[new];[old][new]xfade=transition=fade:duration={dissolve}:offset=0,format=yuv420p[out]'
                    ff(['-loop','1','-framerate',self.fps,'-i',last,'-i',target,'-filter_complex_threads','2','-filter_complex',graph,
                        '-map','[out]','-frames:v',count,'-r',self.fps,'-video_track_timescale','12288','-an',
                        '-c:v','libx264','-threads','4','-preset','veryfast','-crf','18',transitioned])
                    transitioned.replace(target)
                    generated.append(last)
                shared.parent.mkdir(exist_ok=True)
                partial=shared.with_suffix('.part')
                shutil.copyfile(target,partial)
                partial.replace(shared)
                completed.touch()
            if abs(float(probe(target)['format']['duration'])-count/self.fps)>.01:
                raise RuntimeError('Scene duration mismatch '+s['id'])
            generated.extend([target, completed, shared])
            clips.append(target)
            print('Scene',s['id'],flush=True)
        playlist=cache/'concat.txt'
        playlist.write_text(''.join(f"file '{p.name}'\n" for p in clips))
        silent=cache/'montaje.mp4'
        ff(['-f','concat','-safe','0','-i',playlist,'-c','copy','-an',silent])
        mix,stats=self.mix(cache)
        clean=self.out/'reel-final-limpio.mp4'; subbed=self.out/'reel-final-subtitulado.mp4'
        ff(['-i',silent,'-i',mix,'-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','192k',
            '-ar',self.c['audio']['sample_rate'],'-t',self.duration,'-movflags','+faststart',clean])
        results=[clean]
        if self.c.get('subtitles'):
            sub=self.asset(self.c['subtitles']['file']).as_posix().replace(':', r'\:')
            style=self.c['subtitles']['style']
            ff(['-i',clean,'-vf',f"subtitles=filename='{sub}':force_style='{style}'",'-c:v','libx264','-threads','4',
                '-preset','veryfast','-crf','18','-c:a','copy','-movflags','+faststart',subbed])
            results.append(subbed)
        outputs={}
        for p in results:
            meta=probe(p); v=next(s for s in meta['streams'] if s['codec_type']=='video')
            if (v['width'],v['height'])!=(self.w,self.h) or abs(float(meta['format']['duration'])-self.duration)>.08:
                raise RuntimeError('Invalid output '+p.name)
            # Decode all streams to detect corrupt frames or packets.
            ff(['-xerror','-i',p,'-f','null','-'])
            outputs[p.name]={'probe':meta,'sha256':filehash(p),'decoded_entire_file':True}
        write(self.out/'verificacion.json',{'inputs':deps,'audio':stats,'outputs':outputs,'new_paid_api_calls':0})
        from studio import record
        record(self.root, generated+[playlist, silent, mix])
        print('DONE',self.duration,flush=True)

    def mix(self, cache):
        cfg=self.c['audio']; sr=cfg['sample_rate']; n=round(self.duration*sr)
        def decode(path,filters='anull'):
            raw=ff(['-i',path,'-vn','-af',filters,'-ar',sr,'-ac','2','-f','f32le','pipe:1'],capture_output=True).stdout
            return np.frombuffer(raw,dtype='<f4').reshape(-1,2).copy()
        def db(x): return float(20*np.log10(max(float(np.sqrt(np.mean(np.square(x,dtype=np.float64)))),1e-12)))
        voice=np.zeros((n,2),dtype=np.float32); v=decode(self.asset(self.c['voice']['file']),self.c['voice'].get('filters','anull'))
        if len(v)>n+math.ceil(sr*.5/self.fps):
            raise ValueError('La voz decodificada excede el montaje')
        voice[:min(n,len(v))]=v[:n]; music=np.zeros_like(voice); effects=np.zeros_like(voice)
        m=cfg.get('music')
        if m:
            raw=decode(self.asset(m['file']),m.get('filters','anull'))
            raw=raw[round(m.get('source_start',0)*sr):]*10**(m['gain_db']/20)
            offset=round(m['start']*sr); length=min(len(raw),n-offset)
            music[offset:offset+length]=raw[:length]
            t=np.arange(n,dtype=np.float64)/sr; points=m['envelope']; env=np.full(n,points[0][1],dtype=np.float32)
            for (a,x),(b,y) in zip(points,points[1:]):
                phase=np.clip((t-a)/(b-a),0,1)
                mask=(t>=a)&(t<=b)
                env[mask]=x+(y-x)*(.5-.5*np.cos(np.pi*phase[mask]))
            env[t>points[-1][0]]=points[-1][1]; music*=env[:,None]
        reference=db(voice[:round(min(cfg.get('reference_seconds',35),self.duration)*sr)])
        from ambience import mix_ambiences
        ambience,ambience_stats=mix_ambiences(cfg.get('ambiences',[]),self.asset,decode,n,sr,reference)
        for spec in cfg.get('effects',[]):
            sound=decode(self.asset(spec['file']),spec.get('filters','anull'))
            step=round(.005*sr); mono=np.mean(sound**2,axis=1)
            energy=np.array([np.sqrt(np.mean(mono[i:i+step])) for i in range(0,len(sound),step)])
            active=np.flatnonzero(energy>max(float(energy.max())*.10,1e-5))
            onset=int(active[0])*step if len(active) else 0; start=max(0,onset-step); count=round(spec['seconds']*sr)
            clip=sound[start:start+count].copy()
            if len(clip)<count: clip=np.pad(clip,((0,count-len(clip)),(0,0)))
            fi=min(round(.005*sr),len(clip)); fo=min(round(.03*sr),len(clip))
            clip[:fi]*=np.linspace(0,1,fi)[:,None]; clip[-fo:]*=np.linspace(1,0,fo)[:,None]
            clip*=10**((reference+spec['relative_db']-db(clip))/20)
            peak=float(np.max(np.abs(clip))); cap=10**(spec.get('peak_db',-24)/20)
            if peak>cap: clip*=cap/peak
            dest=round(spec['cue']*sr)-(onset-start)
            if dest<0 or dest+len(clip)>n: raise ValueError('Effect outside timeline')
            effects[dest:dest+len(clip)]+=clip
        mix=voice+music+effects+ambience; peak=float(np.max(np.abs(mix))); gain=min(1,.97/max(peak,1e-9)); mix*=gain
        out=cache/'mezcla.wav'
        ff(['-f','f32le','-ar',sr,'-ac','2','-i','pipe:0','-c:a','pcm_s24le',out],input=mix.astype('<f4').tobytes())
        return out,{'peak_dbfs':20*math.log10(max(float(np.max(np.abs(mix))),1e-12)),
            'global_gain':gain,'music_gain_db':m['gain_db'] if m else None,'voice_time_stretch':False,'ambiences':ambience_stats}


def main():
    p=argparse.ArgumentParser(); p.add_argument('command',choices=['check','render','clean','tts','fal-submit','fal-poll'])
    p.add_argument("--approve",action="store_true")
    p.add_argument('config',type=pathlib.Path); p.add_argument('--scene')
    a=p.parse_args(); project=Project(a.config)
    if a.command=='check': print(json.dumps(project.check(),ensure_ascii=False,indent=2))
    elif a.command=='render': project.render()
    elif a.command=='clean':
        from studio import clean
        print(json.dumps(clean(project.root), ensure_ascii=False, indent=2))
    else:
        from providers import generate
        generate(project,a.command,a.scene,a.approve)


if __name__=='__main__': main()
