"""Generate compact, explicitly positioned ASS subtitles from aligned narration."""
import argparse,json,pathlib,re

def lines_for(words,width=22):
    text=' '.join(words)
    if len(text)<=width:return [text]
    options=[]
    for i in range(1,len(words)):
        a,b=' '.join(words[:i]),' '.join(words[i:])
        if max(len(a),len(b))<=width:options.append((abs(len(a)-len(b)),[a,b]))
    return min(options,key=lambda x:x[0])[1] if options else None

def build_cues(events,max_words=5,width=22):
    cues=[];i=0
    while i<len(events):
        group=[]
        while i<len(events) and len(group)<max_words:
            w=events[i]
            caption=w.get('caption',w['text'])
            if group and (w['scene']!=group[0]['scene'] or w['start']-group[-1]['end']>.5):break
            proposed=[x['caption'] for x in group]+[caption]
            if lines_for(proposed,width) is None:break
            group.append(dict(w,caption=caption));i+=1
            if re.search(r'[.!?]$',caption):break
        if not group:raise ValueError('Single word exceeds configured subtitle width')
        cues.append({'start':group[0]['start'],'end':group[-1]['end'],
            'lines':lines_for([x['caption'] for x in group],width),
            'words':[x['text'] for x in group]})
    return cues

def stamp(t):
    cs=round(t*100)
    return f'{cs//360000}:{cs//6000%60:02}:{cs//100%60:02}.{cs%100:02}'

def generate(root,profile=None):
    profile=profile or {}
    size=profile.get('font_px',68)
    y=profile.get('anchor_y',1440)
    (root/'registros').mkdir(exist_ok=True)
    timeline=json.loads((root/'audio/timeline.json').read_text(encoding='utf-8-sig'))
    substitutions=profile.get('caption_replacements',{})
    events=[]
    for w in timeline['word_events']:
        label=w.get('caption',w['text'])
        events.append(dict(w,caption=re.sub(r'\b\w+\b',lambda m:substitutions.get(m.group(),m.group()),label)))
    cues=build_cues(events,width=profile.get('caption_width',22),max_words=1 if profile.get('caption_lines')==1 else 5)
    header='''[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,68,&H00FFFFFF,&H00FFFFFF,&H00202020,&H80000000,0,0,0,0,100,100,0,0,1,2,1,2,160,160,480,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    output=header.replace('Sans,68,',f'Sans,{size},')
    for c in cues:
        text=r'\N'.join(c['lines'])
        text=text.replace('{','').replace('}','')
        output+=f"Dialogue: 0,{stamp(c['start'])},{stamp(c['end'])},Default,,0,0,0,,"
        output+=r'{\an2\pos(540,%d)\q2\fs%d}'%(y,size)+text+'\n'
    (root/'audio/subtitulos.ass').write_text(output,encoding='utf-8')
    report={'font_pixels':size,'play_resolution':[1080,1920],'anchor':[540,y],
        'max_lines':max(len(c['lines']) for c in cues),'max_line_characters':max(len(l) for c in cues for l in c['lines']),
        'word_count':sum(len(c['words']) for c in cues),'cues':cues}
    assert report['word_count']==len(timeline['word_events'])
    assert report['max_lines']<=2
    (root/'registros/subtitulos.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='cues'}))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('project',type=pathlib.Path)
    generate(p.parse_args().project)
