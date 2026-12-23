# Reels con voz a cámara

El módulo `herramientas/montaje.py` trabaja con una toma a 30 fps, una pista WAV mono PCM16 a 48 kHz y planos de apoyo. El recorte, los tiempos y la mezcla se deciden por proyecto.

## Demo sin cuentas ni claves

Desde la raíz, con Docker Desktop activo y la imagen de `./reel.ps1 build` preparada, ejecuta en PowerShell

```powershell
$dir = New-Item -ItemType Directory -Path "proyectos/demo-vertical"
docker run --rm --network none -v "${PWD}/herramientas:/src:ro" -v "$($dir.FullName):/demo" -w /demo --entrypoint python hiko-reels-studio:local /src/demo_montaje.py
```

Abre `proyectos/demo-vertical/demo.mp4`. En cinco segundos verás dos cortes, barras de prueba en el segundo intermedio y texto resaltado. El tono debe callarse durante las barras. Para repetir usa otra carpeta vacía.

## Adaptación

1. Prepara la cámara a velocidad constante con `ffmpeg -i toma.mp4 -an -vf fps=30 -c:v libx264 -crf 16 camara.mp4`. Extrae voz con `ffmpeg -i toma.mp4 -vn -ac 1 -ar 48000 voz.wav`. Revisa la diferencia de inicio de ambas pistas con ffprobe.
2. Copia el ejemplo a una carpeta privada. Sustituye las fuentes sintéticas y usa `read("voz.wav")[:,0]`. El segundo valor de la tupla de audio indica el retraso en segundos frente al video.
3. En `cut` los tiempos se refieren al original. Usa cortes cronológicos y guarda el valor devuelto para colocar apoyos en el tiempo de salida. Una pausa congela el último cuadro y permite cubrirlo con otro plano. Los apoyos entran sin audio.
4. En los subtítulos usa `|` para el salto de línea y corchetes para destacar palabras. Revisa el ancho en teléfono. Para una variante limpia usa `ass("grafica.ass",[])`.
5. Ajusta el recorte a tu fuente y usa solo filtros, rutas y guiones propios o revisados. Las expresiones de FFmpeg y las etiquetas ASS son instrucciones de render. No expongas estos argumentos a entradas web sin validación.

Mantén las tomas, voces, archivos de proyecto y credenciales fuera de Git. El demo utiliza únicamente señales de prueba.
