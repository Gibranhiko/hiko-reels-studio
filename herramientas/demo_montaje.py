"""Prueba autónoma. Ejecutar dentro de un directorio vacío con Python, NumPy y FFmpeg."""
from pathlib import Path
import subprocess
import numpy as np
from montaje import Timeline, RATE, save, ass

def ff(*args):
    subprocess.run(['ffmpeg','-loglevel','error','-n',*args],check=True)

def main():
    for name in ['camara.mp4','apoyo.mp4','voz.wav','grafica.ass','vertical.mp4','demo.mp4']:
        if Path(name).exists():
            raise FileExistsError(name)
    ff('-f','lavfi','-i','testsrc2=size=640x480:rate=30:duration=5','camara.mp4')
    ff('-f','lavfi','-i','smptebars=size=360x640:rate=30:duration=2','apoyo.mp4')
    t=Timeline()
    t.cut(0,2,[(0,'Cámara |[01]')])
    t.cut(0,1,source='pausa')
    t.cut(3,5,[(3,'Cámara |[02]')])
    x=np.arange(5*RATE)/RATE
    save('voz.wav',t.voice({'cam':(.04*np.sin(2*np.pi*330*x),0)}))
    ass('grafica.ass',t.subs())
    t.render('camara.mp4',[('apoyo.mp4',2,1,0,'scale=1080:1920')],
             'grafica.ass','vertical.mp4','null','crop=270:480')
    ff('-i','vertical.mp4','-i','voz.wav','-c:v','copy','-c:a','aac','demo.mp4')

if __name__=='__main__':
    main()
