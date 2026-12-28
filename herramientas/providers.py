"""Explicit paid operations. Saved results are reused; ambiguous submissions never retry."""
import base64
import difflib
import json
import math
import os
import re
import unicodedata
from urllib.parse import urlparse

import requests
from reel import read, write, ff, probe


from spending import limit, amount
from pathlib import Path


def generate(project, command, scene_id, approve=False):
    if not approve:
        raise ValueError('Operación externa bloqueada. Revisa costs y confirma con --approve.')
    cfg=project.c.get('providers',{})
    kind, provider, keyname = (('voice','elevenlabs','ELEVENLABS_API_KEY') if command=='tts'
                               else ('video','fal','FAL_KEY'))
    if cfg.get(kind,provider)!=provider:
        raise ValueError('Activa providers.'+kind+' = '+provider+' en proyecto.json')
    env=Path(os.getenv('HIKO_ENV_FILE') or Path(__file__).resolve().parents[1]/'.env')
    if not os.getenv(keyname) and env.is_file():
        for line in env.read_text(encoding='utf-8-sig').splitlines():
            name,sep,value=line.partition('=')
            if sep and name.strip()==keyname:
                os.environ[keyname]=value.strip().strip(chr(34)+chr(39))
    lock=project.root/'registros/provider.lock'
    lock.parent.mkdir(exist_ok=True)
    with lock.open('x'):
        pass
    try:
        if command=='tts': return tts(project)
        if command=='fal-submit': return submit(project,scene_id)
        return poll(project)
    finally:
        lock.unlink()


def tts(p):
    plan=read(p.asset(p.c['voice']['direction']))
    folder=p.root/'audio'; folder.mkdir(exist_ok=True)
    raw=folder/'tts-original.mp3'; aligned=folder/'tts-alineacion.json'; receipt=folder/'tts-solicitud.json'
    # Migrated projects already have approved audio: never spend to replace it.
    if p.asset(p.c['voice']['file']).exists():
        print('Existing narration retained; no paid request. Use a new project for a new voice take.')
        return
    text='\n\n'.join(s.get('directed_text',s['narration']) for s in plan['scenes'])
    if not raw.exists() and len(text)>p.c.get('generation',{}).get('tts_max_characters',0):
        raise ValueError('Narration exceeds configured character cap')
    if not raw.exists():
        if receipt.exists(): raise RuntimeError('Submission already recorded. Review provider; not resubmitting.')
        if not plan.get('voice_id') or plan['voice_id'].startswith('REPLACE_') or not text.strip():
            raise ValueError('Configura la voz y el guion')
        if [s['id'] for s in plan['scenes']]!=[s['id'] for s in p.c['scenes']]:
            raise ValueError('Los identificadores de guion y montaje deben coincidir')
        if not p.c.get('subtitles') or p.asset(p.c['subtitles']['file']).exists():
            raise ValueError('Configura una ruta nueva para los subtítulos antes de generar voz')
        cfg=p.c['generation']
        cost=math.ceil(amount(cfg.get('tts_usd_per_1000',0))*len(text)*1000)/1000000
        limit(p.root,cfg,cost)
        key=os.environ.get('ELEVENLABS_API_KEY','').strip()
        if not key: raise ValueError('ELEVENLABS_API_KEY missing')
        record={'reserved_usd':cost,'provider':'elevenlabs','status':'SUBMISSION_INTENT','characters':len(text),
            'model':plan['model_id'],'voice_id':plan['voice_id'],'automatic_retries':False}
        write(receipt,record)
        try:
            response=requests.post('https://api.elevenlabs.io/v1/text-to-speech/'+plan['voice_id']+'/with-timestamps',
                headers={'xi-api-key':key},params={'output_format':'mp3_44100_128'},
                json={'text':text,'model_id':plan['model_id'],'voice_settings':plan['voice_settings']},timeout=p.c.get('generation',{}).get('tts_timeout_seconds',180))
            record.update(http_status=response.status_code,reported_character_cost=response.headers.get('character-cost'))
            if response.status_code!=200:
                record['status']='REJECTED'; write(receipt,record)
                raise RuntimeError('ElevenLabs rejected request, HTTP '+str(response.status_code))
            result=response.json(); data=base64.b64decode(result.pop('audio_base64'),validate=True)
            partial=raw.with_suffix('.part'); partial.write_bytes(data); partial.replace(raw)
            write(aligned,result); record['status']='SAVED'; write(receipt,record)
        except Exception:
            if record['status']=='SUBMISSION_INTENT':
                record['status']='SUBMISSION_UNKNOWN'; write(receipt,record)
            raise
    if not aligned.exists(): raise RuntimeError('Audio saved without alignment; do not regenerate automatically')
    result=read(aligned); alignment=result.get('alignment') or result.get('normalized_alignment')
    if not alignment: raise RuntimeError('Missing alignment; paid audio preserved')
    original=''.join(alignment['characters']); keep=[True]*len(original)
    for tag in re.finditer(r'\[[^\]]*\]',original):
        for i in range(tag.start(),tag.end()): keep[i]=False
    text=''.join(c for c,k in zip(original,keep) if k)
    starts=[t for t,k in zip(alignment['character_start_times_seconds'],keep) if k]
    ends=[t for t,k in zip(alignment['character_end_times_seconds'],keep) if k]
    pattern=r'\b[\wáéíóúüñ]+\b'
    actual=[{'text':m.group(),'start':starts[m.start()],'end':ends[m.end()-1]} for m in re.finditer(pattern,text)]
    expected=[]
    for s in plan['scenes']:
        matches=list(re.finditer(pattern,s['narration'])); captions=s['narration'].split()
        for i,m in enumerate(matches): expected.append({'text':m.group(),'caption':captions[i] if len(captions)==len(matches) else m.group(),'scene':s['id']})
    def norm(w): return ''.join(c for c in unicodedata.normalize('NFKD',w.lower()) if not unicodedata.combining(c))
    matcher=difflib.SequenceMatcher(a=[norm(w['text']) for w in expected],b=[norm(w['text']) for w in actual],autojunk=False)
    pairs={}
    for block in matcher.get_matching_blocks():
        for i in range(block.size): pairs[block.a+i]=actual[block.b+i]
    if len(pairs)!=len(expected): raise RuntimeError('Alignment needs review; original audio saved, no resubmission')
    words=[dict(w,start=pairs[i]['start'],end=pairs[i]['end']) for i,w in enumerate(expected)]
    duration=math.ceil((max(float(probe(raw)['format']['duration']),max(w['end'] for w in words))+1)*p.fps)/p.fps
    for i,s in enumerate(p.c['scenes']):
        s['start']=0 if i==0 else next(w['start'] for w in words if w['scene']==s['id'])
        s['end']=duration if i==len(p.c['scenes'])-1 else next(w['start'] for w in words if w['scene']==p.c['scenes'][i+1]['id'])
    target=p.asset(p.c['voice']['file']); target.parent.mkdir(parents=True,exist_ok=True)
    ff(['-i',raw,'-af','apad','-t',duration,'-ac','1','-ar','44100','-c:a','pcm_s16le',target])
    def stamp(t):
        ms=round(t*1000); return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
    subtitles=[]
    for s in p.c['scenes']:
        sw=[w for w in words if w['scene']==s['id']]
        for i in range(0,len(sw),6):
            chunk=sw[i:i+6]
            subtitles.append(f"{len(subtitles)+1}\n{stamp(chunk[0]['start'])} --> {stamp(chunk[-1]['end'])}\n"+' '.join(w['caption'] for w in chunk))
    p.asset(p.c['subtitles']['file']).write_text('\n\n'.join(subtitles)+'\n',encoding='utf-8')
    write(folder/'timeline.json',{'scenes':p.c['scenes'],'word_events':words,'duration':duration,'time_stretch':False})
    from workflows import save_config
    save_config(p)
    print('Narration and timing saved. Review music/effect cues for the new duration.')


def auth():
    key=os.environ.get('FAL_KEY','').strip()
    if not key: raise ValueError('FAL_KEY missing')
    return {'Authorization':'Key '+key}


def queue_url(url):
    parsed=urlparse(url)
    if parsed.scheme!='https' or parsed.hostname!='queue.fal.run': raise ValueError('Unexpected queue URL')
    return url


def submit(p, scene_id):
    scene=next((s for s in p.c['scenes'] if s['id']==scene_id),None)
    if scene is None or not re.fullmatch(r'[A-Za-z0-9_-]+',scene_id or ''): raise ValueError('Select a valid scene')
    if scene.get('video') and p.asset(scene['video']).exists():
        print('Approved video exists; no paid request'); return
    cfg=p.c['generation']; f=cfg['fal']; action=f.get('scenes',{}).get(scene_id)
    if not action: raise ValueError('Set generation.fal.scenes[scene_id] prompt before submitting')
    jobs=p.root/'registros/generacion'; jobs.mkdir(parents=True,exist_ok=True)
    target=jobs/(scene_id+'.json')
    if target.exists(): raise RuntimeError('Submission recorded already; refusing duplicate charge')
    headers=auth(); rate=f['reserved_usd_per_second']; cost=f['seconds']*rate
    if not all(math.isfinite(x) and x>0 for x in (rate,f['seconds'],cost)):
        raise ValueError('Invalid reservation')
    limit(p.root,cfg,cost)
    if not scene.get('image') or not p.asset(scene['image']).is_file():
        raise ValueError('Se necesita la imagen de la escena')
    if (p.root/'video-ia'/(scene_id+'.mp4')).exists():
        raise ValueError('Ya existe un clip local para la escena')
    price=requests.get('https://api.fal.ai/v1/models/pricing',params={'endpoint_id':f['endpoint']},headers=headers,timeout=30)
    price.raise_for_status(); entries=price.json().get('prices',[])
    if not entries or any(x.get('unit') not in ('second','seconds') or x.get('currency')!='USD' or float(x['unit_price'])>rate+1e-6 for x in entries):
        raise ValueError('Price or billing unit differs from configuration; update after reviewing provider pricing')
    payload={'start_image_url':'data:image/png;base64,'+base64.b64encode(p.asset(scene['image']).read_bytes()).decode(),
        'prompt':f['common_prompt']+' '+action,'duration':str(f['seconds']),'generate_audio':False,
        'negative_prompt':f['negative_prompt'],'shot_type':'customize'}
    receipt={'scene':scene_id,'status':'SUBMISSION_INTENT','endpoint':f['endpoint'],'reserved_usd':cost,
        'prompt':payload['prompt'],'seconds':f['seconds'],'automatic_retries':False}
    write(target,receipt)
    try:
        response=requests.post('https://queue.fal.run/'+f['endpoint'],headers={**headers,'X-Fal-No-Retry':'1'},json=payload,timeout=90)
        receipt['http_status']=response.status_code
        if response.status_code not in (200,201,202):
            receipt['status']='REJECTED'; write(target,receipt)
            raise RuntimeError('fal rejected request, HTTP '+str(response.status_code))
        data=response.json()
        for k in ('request_id','status_url','response_url','cancel_url'):
            if k in data: receipt[k]=data[k]
        receipt['status']='SUBMITTED'; write(target,receipt)
    except Exception:
        if receipt['status']=='SUBMISSION_INTENT': receipt['status']='SUBMISSION_UNKNOWN'; write(target,receipt)
        raise
    print('Submitted',scene_id,'reserved USD',cost)


def poll(p):
    jobs=p.root/'registros/generacion'
    if not jobs.exists(): print('No pending jobs'); return
    headers=auth()
    for path in jobs.glob('*.json'):
        receipt=read(path)
        if receipt.get('status')!='SUBMITTED': continue
        response=requests.get(queue_url(receipt['status_url']),headers=headers,timeout=30); response.raise_for_status()
        if response.json().get('status')!='COMPLETED': print(receipt['scene'],'pending'); continue
        response=requests.get(queue_url(receipt['response_url']),headers=headers,timeout=60); response.raise_for_status()
        url=response.json().get('video',{}).get('url','')
        if urlparse(url).scheme!='https': raise ValueError('Expected HTTPS media URL')
        out=p.root/'video-ia'; out.mkdir(exist_ok=True)
        if not re.fullmatch(r'[A-Za-z0-9_-]+',receipt['scene']):
            raise ValueError('Identificador de escena inválido')
        raw=out/(receipt['scene']+'-original.mp4'); partial=raw.with_suffix('.part')
        if raw.exists() or (out/(receipt['scene']+'.mp4')).exists():
            raise ValueError('Conserva el clip guardado antes de repetir la descarga')
        # No API authorization header is sent to the media host.
        with requests.get(url,stream=True,timeout=120) as media:
            media.raise_for_status()
            with partial.open('wb') as dest:
                for chunk in media.iter_content(1024*1024): dest.write(chunk)
        partial.replace(raw); target=out/(receipt['scene']+'.mp4')
        ff(['-i',raw,'-map','0:v:0','-c:v','copy','-an',target])
        receipt['status']='DOWNLOADED'; receipt['file']=str(target.relative_to(p.root)); write(path,receipt)
        # New clips are candidates: select in proyecto.json after visual review.
        print('Downloaded silent candidate:',receipt['file'],'; review before adding scene.video')
