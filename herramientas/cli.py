"""Interfaz pública de producción. El mantenimiento puede funcionar sin NumPy."""
import argparse
from datetime import datetime
from importlib.util import find_spec
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from studio import ROOT, archive, clean, inspect, project, guard


def doctor():
    return {'python':sys.version.split()[0], 'python_ok':sys.version_info >= (3,10),
            'required':{**{x:bool(shutil.which(x)) for x in ('ffmpeg','ffprobe')},
                        'numpy':bool(find_spec('numpy'))},
            'optional':{'requests':bool(find_spec('requests')), 'blender':bool(shutil.which('blender')),
                        'faster_whisper':bool(find_spec('faster_whisper')),
                        'local_model':(Path(os.getenv('STUDIO_WHISPER_MODEL',''))/'model.bin').is_file()}}


def demo(name,mode,aspect):
    from workflows import create, deliver, prepare_camera
    from reel import Project, ff, write, read
    base = create(name,mode,aspect)
    p = Project(base/'proyecto.json')
    # Formas de prueba propias. Un tono breve permite revisar sincronía y cortes.
    tone = 'sine=frequency=520:duration=6:sample_rate=48000,volume=0.35,afade=out:st=5.6:d=0.4'
    if mode=='presenter':
        ff(['-f','lavfi','-i','testsrc2=size=640x480:rate=30:duration=6','-f','lavfi','-i',tone,
            '-c:v','libx264','-c:a','aac',base/'fuentes/camara.mp4'])
        prepare_camera(p,'fuentes/camara.mp4',apply=True,cuts=[[0,2],[3,6]])
        p.c['subtitles']=read(ROOT.parent/'plantillas/proyecto.json')['subtitles']
    else:
        ff(['-f','lavfi','-i',tone,base/'audio/narracion.wav'])
        p.c['scenes']=[]
        for i,(bg,ink) in enumerate([('11263b','ffb547'),('205654','d7f2dd'),('40284a','ffc4b5')]):
            media = f'imagenes/{i}.png'
            pattern = f'color=c=0x{bg}:s=800x800'
            for j in range(7):
                offset=32*j+92
                pattern+=f',drawbox=x={offset}:y={offset}:w={800-offset*2}:h={800-offset*2}:c=0x{ink}:t={3+j}'
            ff(['-f','lavfi','-i',pattern,'-frames:v',1,base/media])
            scene=dict(id=f'plano_{i}',start=i*2,end=i*2+2,image=media,
                       dissolve_seconds=.3 if i else 0,camera={'zoom':[1,1.12]})
            if mode=='documentary': scene['chapter']=['El origen','El recorrido','El destino'][i]
            if mode=='custom' and i==1:
                ff(['-f','lavfi','-i','testsrc2=size=480x480:duration=2:rate=24','-c:v','libx264',base/'fuentes/clip.mp4'])
                scene=dict(id='clip',video='fuentes/clip.mp4',start=2,end=4)
            p.c['scenes'].append(scene)
    srt = '1\n00:00:00,080 --> 00:00:01,850\nUna idea.\n\n2\n00:00:02,100 --> 00:00:03,900\nUn corte.\n\n3\n00:00:04,050 --> 00:00:04,950\nTu historia.\n'
    (base/'audio/subtitulos.srt').write_text(srt,encoding='utf8')
    write(base/'proyecto.json',p.c)
    return deliver(Project(base/'proyecto.json'))


def run(a):
    if a.action=='doctor': return doctor()
    if a.action in ('new','demo'):
        if a.action=='demo':
            return demo(a.project or 'demo-'+a.workflow+'-'+datetime.now().strftime('%Y%m%d-%H%M%S'),a.workflow,a.aspect)
        from workflows import create
        return {'project':str(create(a.project,a.workflow,a.aspect))}
    base=project(a.project)
    if a.action=='audit': return inspect(base)
    if a.action=='clean': return clean(base,a.apply)
    if a.action=='archive': return archive(base,a.output,a.apply)
    from reel import Project
    from workflows import deliver, prepare_camera, transcribe, blender_clip
    for sub in ['temporales','registros','audio','fuentes','previas','exportaciones','video-ia','guion','proyecto.json']:
        f=base/sub
        if f.exists() or f.is_symlink(): guard(f)
    p=Project(base/'proyecto.json')
    if a.action=='check': return p.check()
    if a.action in ('preview','render'):
        return deliver(p, a.action=='preview', getattr(a,'uhd',False))
    if a.action=='camera':
        return prepare_camera(p,a.source,a.trim,a.apply,json.loads(a.cuts) if a.cuts else None)
    if a.action=='transcribe':
        return transcribe(p,a.model,a.language)
    if a.action=='blender':
        return blender_clip(p,a.file,a.start,a.end)
    if a.action=='costs':
        from estudio import budget
        return budget(base)
    if a.action=='qc':
        from estudio import audit,profile
        cfg=profile(a.profile)
        cfg['aspect']=[p.w,p.h]
        result=audit(p.asset(a.file),cfg)
        print(json.dumps(result,ensure_ascii=False,indent=2))
        if result['errors']: raise ValueError('Revisa los errores de control de calidad')
        return
    if a.action in ('tts','fal-submit','fal-poll'):
        from providers import generate
        return generate(p,a.action,getattr(a,'scene',None),a.approve)


def main():
    parser=argparse.ArgumentParser(prog='studio',description='Producción de video local')
    choices=parser.add_subparsers(dest='action',required=True)
    choices.add_parser('doctor',help='comprobar dependencias')
    for cmd in ('new','demo','check','preview','render','camera','transcribe','blender','qc',
                'costs','tts','fal-submit','fal-poll','audit','clean','archive'):
        sub=choices.add_parser(cmd)
        sub.add_argument('project',nargs='?' if cmd=='demo' else None)
        if cmd in ('new','demo'):
            sub.add_argument('--workflow',choices=['story','presenter','documentary','custom'],default='story')
            sub.add_argument('--aspect',choices=['9:16','16:9','1:1'])
        if cmd=='camera':
            sub.add_argument('--source',default='fuentes/camara.mp4')
            opts=sub.add_mutually_exclusive_group()
            opts.add_argument('--trim',action='store_true')
            opts.add_argument('--cuts',help='Pares de segundos en JSON, p.ej. [[0,2],[4,8]]')
        if cmd in ('clean','archive','camera'): sub.add_argument('--apply',action='store_true')
        if cmd=='archive': sub.add_argument('--output',type=Path,required=True)
        if cmd=='render': sub.add_argument('--uhd',action='store_true')
        if cmd=='transcribe':
            sub.add_argument('--model',default=os.getenv('STUDIO_WHISPER_MODEL','tiny'))
            sub.add_argument('--language',default='es')
        if cmd in ('blender','qc'): sub.add_argument('--file',required=True)
        if cmd=='blender':
            sub.add_argument('--start',type=int,default=1)
            sub.add_argument('--end',type=int,required=True)
        if cmd=='qc': sub.add_argument('--profile',default='presentador')
        if cmd=='fal-submit': sub.add_argument('--scene',required=True)
        if cmd in ('tts','fal-submit','fal-poll'): sub.add_argument('--approve',action='store_true')
    args=parser.parse_args()
    try:
        result=run(args)
        if result is not None: print(json.dumps(result,ensure_ascii=False,indent=2))
        if args.action=='doctor' and not (result['python_ok'] and all(result['required'].values())):
            sys.exit(1)
    except (ValueError,KeyError,OSError,RuntimeError,ImportError,subprocess.CalledProcessError) as exc:
        if args.action in ('tts','fal-submit','fal-poll') and type(exc).__module__.startswith('requests'):
            parser.error('Error de red. Verifica el recibo antes de reintentar.')
        if isinstance(exc,ImportError):
            parser.error(f'Falta {exc.name}. Consulta las dependencias del README.')
        parser.error(str(exc))


if __name__=='__main__':
    main()
