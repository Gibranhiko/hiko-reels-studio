"""Configuraciones pequeñas sobre el mismo Project. No requiere servicios."""
from datetime import datetime
from pathlib import Path
import shutil
import subprocess
import re

from reel import Project, ff, read, write, probe
from studio import guard

ROOT = Path(__file__).resolve().parents[1]
MODES = {'story': ('9:16', 24), 'presenter': ('9:16', 30),
         'documentary': ('16:9', 24), 'custom': ('1:1', 24)}
FORMATS = {'16:9': (16, 9), '9:16': (9, 16), '1:1': (1, 1)}


def size(aspect, short):
    x, y = FORMATS[aspect]
    return tuple(2 * round(n * short / min(x, y) / 2) for n in (x, y))


def create(name, mode, aspect=None, root=ROOT):
    if not re.fullmatch('[a-z0-9][a-z0-9-]*', name):
        raise ValueError('Usa minúsculas ASCII, números y guiones')
    parent = root / 'proyectos'
    parent.mkdir(exist_ok=True)
    guard(parent)
    base = parent / name
    base.mkdir()
    for folder in ('guion', 'imagenes', 'audio', 'video-ia', 'portada', 'registros', 'fuentes'):
        (base / folder).mkdir()
    cfg = read(ROOT / 'plantillas/proyecto.json')
    default, fps = MODES[mode]
    w, h = size(aspect or default, 1080)
    cfg.update(workflow=mode, title=name)
    cfg['video'].update(width=w, height=h, fps=fps, oversample=2)
    cfg['providers'] = dict(voice='local', video='local', images='local',
                            transcription='whisper', animation='blender', music='local', effects='local')
    cfg['voice'].pop('provider',None)
    cfg['generation']['tts_usd_per_1000'] = 0
    if mode == 'presenter':
        cfg['video']['contrast'] = 1.05
        cfg['voice']['filters'] = 'highpass=f=70,acompressor=threshold=0.16:ratio=2:attack=20:release=160:makeup=1.3,alimiter=limit=0.9:level=0:latency=1'
        cfg['subtitles'] = None
        cfg['scenes'] = [dict(id='cam', start=0, end=10, video='fuentes/camara.mp4', camera={'zoom':[1,1]})]
    if mode == 'documentary':
        cfg['scenes'][0]['chapter'] = 'Introducción'
        cfg['video']['oversample'] = 1
        cfg['scenes'][0]['camera']['zoom'] = [1, 1.025]
        (base/'guion/fuentes.md').write_text('# Fuentes y fechas por escena\n', encoding='utf8')
    if mode == 'custom':
        cfg['scenes'][0]['camera']['zoom'] = [1,1]
    write(base/'proyecto.json', cfg)
    shutil.copyfile(ROOT/'plantillas/direccion.json', base/'guion/direccion.json')
    return base


def version():
    return datetime.now().strftime('%Y%m%d-%H%M%S-%f')


def save_config(p):
    path = p.root/'proyecto.json'
    path_backup = p.root/'registros'/('proyecto-'+version()+'.json')
    path_backup.parent.mkdir(exist_ok=True)
    shutil.copyfile(path, path_backup)
    tmp = path.with_suffix('.json.part')
    write(tmp, p.c)
    tmp.replace(path)


def silence_ranges(source, minimum=.65, threshold=-38):
    proc = subprocess.run(['ffmpeg','-nostdin','-hide_banner','-nostats','-i',str(source),
                           '-vn','-af',f'silencedetect=n={threshold}dB:d={minimum}','-f','null','-'],
                          capture_output=True, check=True)
    text = proc.stderr.decode(errors='replace')
    return [(float(a),float(b)) for a,b in re.findall(
        r'silence_start: ([0-9.e+-]+).*?silence_end: ([0-9.e+-]+)',text,re.S)]


def keep_ranges(length, gaps, pad=.18):
    start, keep = 0, []
    for a,b in gaps:
        if b-a <= pad*2:
            continue
        if a > start+.05:
            keep.append((start, min(length, a+pad)))
        start = max(start,b-pad)
    if length-start > pad+.05:
        keep.append((start,length))
    if not keep:
        raise ValueError('Sin voz detectable. Revisa los silencios antes de cortar.')
    return keep


def prepare_camera(p, raw, trim=False, apply=False, cuts=None):
    if p.c.get('workflow')!='presenter':
        raise ValueError('Usa un proyecto presenter')
    source = p.asset(raw)
    if not source.is_file() or not source.is_relative_to(p.root):
        raise ValueError('Copia el video a fuentes/ e indica su ruta relativa')
    meta = probe(source)
    streams = {x['codec_type']:x for x in meta['streams']}
    if not {'video','audio'} <= streams.keys():
        raise ValueError('Se requiere cámara con audio')
    duration = float(streams['video'].get('duration') or meta['format']['duration'])
    gaps = silence_ranges(source)
    ranges = cuts if cuts is not None else (keep_ranges(duration,gaps) if trim else [(0,duration)])
    fps, sr = p.fps, p.c['audio']['sample_rate']
    scenes, filters = [], []
    frames = 0
    for i,(a,b) in enumerate(ranges):
        if not 0<=a<b<=duration+.001 or round(b*fps)<=round(a*fps):
            raise ValueError('Revisa los cortes de cámara')
        first, last = round(a*fps),round(b*fps)
        start, frames = frames/fps, frames+last-first
        scenes.append(dict(id=f'cam_{i:03}',video=raw,seek=first/fps,start=start,end=frames/fps,
                           camera={'zoom':[1,1]}))
        filters.append(f'[0:a]atrim=start={first/fps}:end={last/fps},asetpts=PTS-STARTPTS,'
                       f'aresample={sr},apad,atrim=end_sample={round((last-first)*sr/fps)}[a{i}]')
    if not scenes:
        raise ValueError('Faltan cortes')
    report = dict(silences=gaps, keep=ranges, duration=frames/fps, applied=apply)
    if not apply:
        return report
    if p.c.get('subtitles') or p.asset(p.c['voice']['file']).exists():
        raise ValueError('Ya hay voz o subtítulos. Crea otra versión para cambiar los cortes.')
    filters.append(''.join(f'[a{i}]' for i in range(len(scenes)))+f'concat=n={len(scenes)}:v=0:a=1[out]')
    output = p.root/'audio/narracion.wav'
    if output.exists():
        raise FileExistsError(output)
    ff(['-i',source,'-filter_complex',';'.join(filters),'-map','[out]','-ac',1,output])
    p.c['scenes'] = scenes
    p.c['voice']['file'] = 'audio/narracion.wav'
    save_config(p)
    return report


def transcribe(p, model, language):
    from faster_whisper import WhisperModel
    path = p.root/'audio/subtitulos.srt'
    if path.exists() or p.c.get('subtitles') and p.asset(p.c['subtitles']['file']).exists():
        raise FileExistsError('Ya hay subtítulos. Conserva la versión aprobada.')
    engine = WhisperModel(model, device='cpu', compute_type='int8', local_files_only=True)
    import numpy as np
    raw = ff(['-i',p.asset(p.c['voice']['file']),'-vn','-ar',16000,'-ac',1,
              '-f','f32le','pipe:1'],capture_output=True).stdout
    segments,_ = engine.transcribe(np.frombuffer(raw,dtype='<f4').copy(),language=language,
                                   word_timestamps=True, vad_filter=True)
    cues=[]
    for seg in segments:
        words=seg.words or [seg]
        for i in range(0,len(words),5):
            part=words[i:i+5]
            text=''.join(getattr(w,'word',getattr(w,'text','')) for w in part).strip()
            if text and part[-1].end>part[0].start:
                cues.append(f'{len(cues)+1}\n{stamp(part[0].start)} --> {stamp(part[-1].end)}\n{text}\n')
    if not cues:
        raise ValueError('Whisper no detectó voz')
    path.write_text('\n'.join(cues),encoding='utf8')
    p.c['subtitles']=read(ROOT/'plantillas/proyecto.json')['subtitles']
    save_config(p)
    return {'subtitles':str(path),'cues':len(cues)}


def stamp(t):
    seconds, ms = divmod(round(t*1000),1000)
    return f'{seconds//3600:02}:{seconds//60%60:02}:{seconds%60:02},{ms:03}'


def deliver(p, preview=False, uhd=False):
    v = p.c['video']
    if preview or uhd:
        scale = (640 if preview else 3840)/max(p.w,p.h)
        p.w,p.h = [round(n*scale/2)*2 for n in (p.w,p.h)]
        v.update(width=p.w,height=p.h,oversample=1)
    p.check()
    folder = 'previas' if preview else 'exportaciones'
    p.out = p.root/folder/version()
    p.render()
    if not preview:
        if p.c.get('subtitles'):
            sub=p.asset(p.c['subtitles']['file'])
            shutil.copyfile(sub,p.out/('subtitulos'+sub.suffix))
        if p.c.get('workflow')=='documentary':
            chapters=[]
            for scene in p.c['scenes']:
                if scene.get('chapter'):
                    t=int(scene['start'])
                    chapters.append(f"{t//60:02}:{t%60:02} {scene['chapter']}")
            (p.out/'capitulos.txt').write_text('\n'.join(chapters)+'\n',encoding='utf8')
            ff(['-ss',min(p.duration/2,p.c.get('cover_seconds',1)),'-i',p.out/'reel-final-limpio.mp4',
                '-frames:v',1,'-vf','scale=1280:-2','-q:v',2,p.out/'portada.jpg'])
    return {'folder':str(p.out),'duration':p.duration,'size':[p.w,p.h]}


def blender_clip(p, file, start, end):
    src=p.asset(file)
    if src.suffix.lower()!='.blend' or not src.is_file() or not 1<=start<=end:
        raise ValueError('Revisa escena .blend y rango')
    folder=p.tmp/('blender-'+version())
    folder.mkdir(parents=True)
    subprocess.run(['blender','-b','-Y',str(src),'-o',str(folder/'####'),'-F','PNG',
                    '-s',str(start),'-e',str(end),'-a'],check=True)
    video=p.root/'fuentes'/(src.stem+'-'+version()+'.mp4')
    ff(['-framerate',p.fps,'-start_number',start,'-i',folder/'%04d.png','-frames:v',end-start+1,
        '-pix_fmt','yuv420p','-c:v','libx264','-crf',16,video])
    if abs(float(probe(video)['format']['duration'])-(end-start+1)/p.fps)>.5/p.fps:
        raise ValueError('Secuencia incompleta. Revisa los cuadros de Blender.')
    from studio import record
    record(p.root,list(folder.glob('*.png')))
    return {'video':video.relative_to(p.root).as_posix(),'frames':end-start+1}
