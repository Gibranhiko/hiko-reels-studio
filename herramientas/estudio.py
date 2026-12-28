"""Informes offline. No envía material a proveedores."""
import argparse
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from reel import read, write, filehash

ROOT = Path(__file__).resolve().parents[1]


def profile(name, root=ROOT):
    if not re.fullmatch('[a-z0-9][a-z0-9-]*', name):
        raise ValueError('Perfil inválido')
    folder = root / 'perfiles'
    local = folder / 'locales' / (name + '.json')
    custom = read(local) if local.is_file() else {}
    base = custom.get('extends', name)
    if not re.fullmatch('[a-z0-9][a-z0-9-]*', base):
        raise ValueError('Base inválida')
    cfg = {**read(folder / 'ejemplos' / (base + '.json')), **custom}
    for key in ['caption_lines','caption_width','anchor_y','font_px','freeze_seconds','silence_seconds']:
        if not isinstance(cfg[key], int) or cfg[key]<1:
            raise ValueError(key)
    if cfg['anchor_y']>1920 or cfg['caption_lines']>2:
        raise ValueError('Geometría de subtítulos')
    return cfg


def budget(project):
    c = read(project/'proyecto.json')
    gen = c.get('generation',{})
    fal = gen.get('fal',{})
    jobs = project/'registros/generacion'
    from spending import ledger, amount
    reserved,receipts=ledger(project,gen)
    unit = float(fal.get('seconds',0))*float(fal.get('reserved_usd_per_second',0))
    cap = float(gen.get('budget_usd',0))
    ids = [s['id'] for s in c['scenes'] if s['id'] in fal.get('scenes',{})
           and not (jobs/(s['id']+'.json')).exists()
           and not (s.get('video') and (project/s['video']).is_file())]
    chars = None
    direction = c.get('voice',{}).get('direction')
    if direction and (project/direction).is_file():
        scenes = read(project/direction)['scenes']
        chars = len('\n\n'.join(s.get('directed_text',s['narration']) for s in scenes))
    pending_voice=bool(chars and not (project/c.get('voice',{}).get('file','')).is_file()
                       and not (project/'audio/tts-solicitud.json').exists()
                       and c.get('providers',{}).get('voice','elevenlabs')=='elevenlabs')
    price=amount(gen.get('tts_usd_per_1000',0))
    tts=math.ceil(price*chars*1000)/1000000 if pending_voice else 0
    pending=len(ids)*unit+tts
    return dict(budget_usd=cap, fal_cap_usd=cap, tts_estimated_usd=tts,
                needs_tts_rate=pending_voice and not price, reserved_usd=round(reserved,5), pending=ids,
                reservations=[{k:r.get(k) for k in ('scene','reserved_usd','status')} for r in receipts],
                pending_usd=round(pending,6), within_cap=(not pending_voice or (price>0 and chars<=gen.get('tts_max_characters',0))) and reserved+pending<=cap+1e-9,
                tts_characters=chars, tts_character_cap=gen.get('tts_max_characters',3000),
                tts_already_saved=(project/c.get('voice',{}).get('file','')).is_file(),
                network_calls=0)


def check_srt(path, duration, cfg):
    errors = []
    previous = 0
    def seconds(s):
        h,m,t = s.strip().replace(',','.').split(':')
        return float(h)*3600+float(m)*60+float(t)
    blocks = re.split(r'\n\s*\n',path.read_text(encoding='utf-8-sig').strip())
    for n,block in enumerate(blocks,1):
        try:
            lines=block.splitlines()
            start,end=map(seconds,lines[1].split('-->'))
            if not (previous-.001<=start<end<=duration+.08 and start>=0):
                errors.append(f'SRT {n} tiempo {start}')
            previous=end
            if not 1<=len(lines[2:])<=cfg['caption_lines'] or any(len(line)>cfg['caption_width'] for line in lines[2:]):
                errors.append(f'SRT {n} líneas o ancho en {start}')
        except (IndexError,ValueError):
            errors.append(f'SRT {n} formato')
    return errors


def audit(path,cfg,srt=None):
    report={'errors':[], 'review':[], 'events':[]}
    err,review=report['errors'],report['review']
    def execute(*args):
        return subprocess.run(list(map(str,args)),check=True,capture_output=True,text=True,encoding='utf8',errors='replace')
    try:
        m=json.loads(execute('ffprobe','-v','error','-show_streams','-show_format','-of','json',path).stdout)
        duration=float(m['format']['duration'])
        tracks={s['codec_type']:s for s in m['streams']}
        report['duration']=duration
        if not {'video','audio'}<=tracks.keys():
            err.append('Falta pista de video o audio')
            return report
        v,a=tracks['video'],tracks['audio']
        w,h=v['width'],v['height']
        report.update(resolution=[w,h],fps=v['avg_frame_rate'])
        x,y=cfg['aspect']
        if w*y!=h*x: review.append('Relación de aspecto codificada distinta al perfil')
        if abs(float(v.get('duration',duration))-float(a.get('duration',duration)))>.1:
            err.append('Duración de pistas difiere más de 100 ms')
        if abs(float(v.get('start_time',0))-float(a.get('start_time',0)))>.1:
            review.append('Inicio de pistas separado más de 100 ms')
        vf=f"scale=270:-2,blackdetect=d=0.3:pix_th=0.08,freezedetect=n=-50dB:d={cfg['freeze_seconds']}"
        af=f"silencedetect=n=-50dB:d={cfg['silence_seconds']},ebur128=peak=true:framelog=verbose"
        log=execute('ffmpeg','-nostdin','-nostats','-hide_banner','-xerror','-i',path,
                    '-map','0:v:0','-map','0:a:0','-vf',vf,'-af',af,'-f','null','-').stderr
        for line in log.splitlines():
            for tag,t in re.findall(r'(black_start|black_end|freeze_start|freeze_end|silence_start|silence_end):\s*([0-9.e+-]+)',line):
                report['events'].append([tag,float(t)])
        lufs=float(re.findall(r'\bI:\s+(-?[\d.]+|-inf) LUFS',log)[-1])
        peak=float(re.findall(r'Peak:\s+(-?[\d.]+|-inf) dBFS',log)[-1])
        report.update(lufs=lufs if math.isfinite(lufs) else None,dbtp=peak if math.isfinite(peak) else None)
        if not math.isfinite(peak): err.append('Pista muda')
        if abs(lufs-cfg['target_lufs'])>2: review.append('Sonoridad fuera del objetivo ±2 LU')
        if peak>cfg['max_dbtp']: review.append('Pico verdadero alto')
        if srt: review.extend(check_srt(srt,duration,cfg))
    except (subprocess.CalledProcessError,IndexError,KeyError,ValueError) as exc:
        err.append('Revisar decodificación o medición: '+str(exc)[-300:])
    return report


def cached(path,folder,mode):
    """Caché por contenido y versión de proceso. Transcripción importada del usuario."""
    folder.mkdir(parents=True,exist_ok=True)
    key=filehash(path)
    proxy=folder/(key+'-p1.mp4')
    transcript=folder/(key+'-t1.srt')
    if mode=='proxy' and not proxy.exists():
        import tempfile
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            part=Path(tmp)/'proxy.mp4'
            subprocess.run(['ffmpeg','-loglevel','error','-xerror','-i',str(path),'-map','0:v:0','-map','0:a:0?',
                            '-vf','fps=4,scale=480:-2','-c:v','libx264','-crf','26','-c:a','aac','-ac','1',str(part)],check=True)
            part.replace(proxy)
    return proxy,transcript


def sheet(path, proxy):
    """Muestrea el proxy, combinando cambios de plano y cobertura temporal."""
    import numpy as np
    cmd=['ffmpeg','-loglevel','error','-xerror','-i',str(proxy),'-vf',
         'scale=144:256:force_original_aspect_ratio=decrease,pad=144:256:(ow-iw)/2:(oh-ih)/2',
         '-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    size=144*256*3
    scores=[]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        prev=None
        while data:=proc.stdout.read(size):
            frame=np.frombuffer(data,dtype=np.uint8).reshape(256,144,3)[::4,::4].astype(float)
            scores.append(0 if prev is None else float(np.mean(np.abs(frame-prev))))
            prev=frame
        if proc.wait() or not scores: raise ValueError('Proxy incompleto')
    chosen=set(np.linspace(0,len(scores)-1,8,dtype=int).tolist())
    for i in sorted(range(len(scores)),key=scores.__getitem__,reverse=True):
        if len(chosen)>=12 or scores[i]<5: break
        if all(abs(i-j)>2 for j in chosen): chosen.add(i)
    indices=sorted(chosen)
    select='+'.join(f'eq(n,{i})' for i in indices)
    vf=f"select='{select}',scale=180:320:force_original_aspect_ratio=decrease,pad=180:320:(ow-iw)/2:(oh-ih)/2,tile=4x3"
    subprocess.run(['ffmpeg','-loglevel','error','-y','-i',str(proxy),'-vf',vf,
                    '-frames:v','1',str(path)],check=True)
    return [i/4 for i in indices]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('action',choices=['perfil','auditar','costos','proxy','muestras','transcripcion','subtitulos'])
    p.add_argument('root',type=Path)
    p.add_argument('--perfil',default='presentador')
    p.add_argument('--archivo',default='')
    p.add_argument('--srt',default='')
    args=p.parse_args()
    root=args.root.resolve()
    cfg=profile(args.perfil)
    def asset(s):
        f=(root/s).resolve()
        if not f.is_relative_to(root) or not f.is_file(): raise ValueError('Selecciona un archivo del proyecto')
        return f
    if args.action=='perfil': result=cfg
    elif args.action=='costos':
        result=budget(root)
        write(root/'registros/costos.json',result)
    elif args.action=='subtitulos':
        from captions import generate
        generate(root,cfg)
        return
    elif args.action=='auditar':
        media=asset(args.archivo)
        result=audit(media,cfg,asset(args.srt) if args.srt else None)
        write(root/'registros'/('qc-'+media.stem+'.json'),result)
    else:
        proxy,sub=cached(asset(args.archivo),root/'temporales/analisis','proxy' if args.action=='muestras' else args.action)
        if args.action=='transcripcion' and args.srt:
            data=asset(args.srt).read_bytes()
            if sub.exists() and sub.read_bytes()!=data: raise ValueError('Transcripción distinta en caché')
            sub.write_bytes(data)
        result={'proxy':str(proxy) if proxy.exists() else None,'transcript':str(sub) if sub.exists() else None}
        if args.action=='muestras':
            jpg=proxy.with_suffix('.jpg')
            result.update(sheet=str(jpg),seconds=sheet(jpg,proxy))
            write(jpg.with_suffix('.json'),result)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if result.get('errors'): sys.exit(1)

if __name__=='__main__':
    main()
