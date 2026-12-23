"""Montaje vertical por lista de cortes. Tiempo fuente en segundos; salida en cuadros."""
import subprocess as sp
import wave
from pathlib import Path
import numpy as np

FPS=30
RATE=48000
STEP=RATE//FPS

def frame(t):
    return round(t*FPS)

def read(path, sr=RATE):
    with wave.open(str(path),'rb') as w:
        if w.getsampwidth()!=2:
            raise ValueError('Se requiere WAV PCM16')
        r=w.getframerate()
        a=np.frombuffer(w.readframes(w.getnframes()),'<i2').reshape(-1,w.getnchannels()).astype('f')/32768
    if r==sr: return a
    t=np.arange(round(len(a)*sr/r))*r/sr
    return np.column_stack([np.interp(t,np.arange(len(a)),y) for y in a.T]).astype('f')

def save(path,a,sr=RATE):
    with wave.open(str(path),'wb') as w:
        w.setparams((1 if a.ndim==1 else a.shape[1],2,sr,0,'NONE',''))
        w.writeframes((a.clip(-1,1)*32767).astype('<i2').tobytes())

def edge(a,seconds=.009):
    n=min(len(a)//2,round(seconds*RATE))
    if n:
        ramp=np.linspace(0,1,n).reshape((n,)+(1,)*(a.ndim-1))
        a[:n]*=ramp
        a[-n:]*=ramp[::-1]
    return a

def stamp(t):
    m,c=divmod(round(t*100),6000)
    return f'{m//60}:{m%60:02d}:{c//100:02d}.{c%100:02d}'

def ass(name,events):
    header="""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Base,DejaVu Sans,62,&H00FFFFFF,&H00FFFFFF,&H0018110E,&H80000000,-1,0,0,0,100,100,0,0,1,4,2,5,0,0,0,1
[Events]
Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text
"""
    Path(name).write_text(header+''.join(f'Dialogue: {z},{stamp(a)},{stamp(b)},Base,,0,0,0,,{s}\n' for z,a,b,s in events),encoding='utf8')

class Timeline:
    def __init__(self):
        self.clips=[]
        self.frames=0
        self.captions=[]
    @property
    def time(self):
        return self.frames/FPS
    def cut(self,start,end,lines=(),source='cam'):
        first,last=frame(start),frame(end)
        if last<=first: raise ValueError('Corte vacío')
        base=self.time
        self.clips.append((source,first,last))
        self.frames+=last-first
        for i,(at,words) in enumerate(lines):
            finish=lines[i+1][0] if i+1<len(lines) else end
            if not start<=at<finish<=end: raise ValueError(words)
            self.captions.append((base+at-start,base+finish-start,words))
        return base
    def voice(self,tracks):
        pieces=[]
        for src,a,b in self.clips:
            if src not in tracks:
                pieces.append(np.zeros((b-a)*STEP,'f'))
                continue
            x,offset=tracks[src]
            i=a*STEP-round(offset*RATE)
            if i<0 or i+(b-a)*STEP>len(x):raise ValueError('Audio fuera del intervalo')
            pieces.append(edge(x[i:i+(b-a)*STEP].copy()))
        return np.concatenate(pieces)
    def filters(self,grade='null',crop='crop=1080:1920'):
        # Una sola decodificación. Los insertos mudos reservan cuadros bajo el plano de apoyo.
        choices=[]
        gaps=[]
        pos=used=0
        for src,a,b in self.clips:
            if src!='cam':
                if not choices:
                    raise ValueError('Empieza con un corte de cámara')
                gaps.append((used,b-a))
                continue
            if a<pos:raise ValueError('Los cortes de cámara deben ser cronológicos')
            choices.append(f'between(n,{a},{b-1})')
            used+=b-a
            pos=b
        if not choices: raise ValueError('Falta la toma principal')
        expr='N'+''.join(f'+{w}*gte(N,{n})' for n,w in gaps)
        pad=1+(self.frames-used)/FPS
        return "select='"+'+'.join(choices)+f"',setpts='({expr})/({FPS}*TB)',fps=30,tpad=stop_mode=clone:stop_duration={pad},trim=end_frame={self.frames},{crop},scale=1080:1920:flags=lanczos,setsar=1,{grade}"
    def subs(self):
        out=[]
        for a,b,txt in self.captions:
            lines=txt.split('|')
            if len(lines)>2: raise ValueError(txt)
            size=min(65,int(860/(.562*max(len(l) for l in lines))))
            s=txt.replace('|',r'\N').replace('[',r'{\c&H13C5FF&}').replace(']',r'{\c&HFFFFFF&}')
            out.append((8,a,b,r'{\pos(536,1370)\fs%d\fad(32,25)}'%size+s))
        return out
    def render(self,source,overlays,base,output,grade,crop):
        cmd=['ffmpeg','-loglevel','error','-y','-filter_complex_threads','5','-threads','5','-i',source]
        graph=['[0:v]'+self.filters(grade,crop)+'[p0]']
        for j,(path,at,length,seek,vf) in enumerate(overlays,1):
            cmd+=['-threads','1']
            if path.endswith(('.png','.jpg')):cmd+=['-loop','1','-framerate','30']
            cmd+=['-ss',str(seek),'-t',str(length+.12),'-i',path]
            graph.append(f'[{j}:v]fps=30,{vf},setsar=1,settb=1/30,setpts=N+{frame(at)}[b{j}]')
            graph.append(f"[p{j-1}][b{j}]overlay=eof_action=pass:enable='gte(t,{at-.01})*lt(t,{at+length-.01})'[p{j}]")
        graph.append(f'[p{len(overlays)}]ass={base},format=yuv420p[out]')
        sp.run(cmd+['-filter_complex',';'.join(graph),'-map','[out]','-an','-c:v','libx264','-crf','15','-preset','veryfast','-threads','8','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-movflags','+faststart',output],check=True)
