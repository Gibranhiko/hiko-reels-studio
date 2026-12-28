# Primer video con Studio

El motor trabaja con instrucciones en JSON y archivos locales. El agente puede proponer guion, cortes y recursos con las [skills](AGENTS.md). El programa ejecuta las decisiones guardadas. Cada proyecto queda dentro de `proyectos/` y fuera del control de versiones.

## Prueba de cinco minutos

Con Python 3.11 a 3.13, FFmpeg y FFprobe en PATH, desde PowerShell en la raíz del repositorio:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
./studio.ps1 doctor
./studio.ps1 demo --workflow documentary
```

En Linux y macOS usa `python3 -m venv .venv`, activa el entorno e instala los mismos requisitos. Sustituye `./studio.ps1` por `python herramientas/cli.py`. El montaje requiere una compilación de FFmpeg con libx264 y libass. Blender y Whisper son opcionales. El comando doctor comprueba presencia, y demo prueba la exportación. Los ejemplos generan patrones, subtítulos y tonos de prueba sin conectar con proveedores.

| Flujo | Predeterminado | Qué aporta |
|---|---|---|
| story | 9:16, 24 fps | Imágenes, narración, fundidos y clips |
| presenter | 9:16, 30 fps | Selección de cortes de cámara, voz y contraste |
| documentary | 16:9, 24 fps | Capítulos, portada, guion de fuentes y movimiento discreto |
| custom | 1:1, 24 fps | Clips, imágenes, tomas 3D y encuadre fijo inicial |

`--aspect 16:9`, `9:16` o `1:1` en new o demo elige el encuadre con independencia del flujo. No hay límite editorial de duración. La mezcla se procesa en RAM. Para un documental largo prueba primero una sección.

## De la narración al video

```powershell
./studio.ps1 new viaje --workflow documentary
```

En `proyectos/viaje/`, coloca la voz en `audio/narracion.wav`, una imagen en `imagenes/01_inicio.png` y un SRT en `audio/subtitulos.srt`. Si solo necesitas el video limpio configura `"subtitles": null`. Edita `proyecto.json` para que la última escena cubra la voz. El motor acepta `image` o `video` por escena. Cuando existen ambos utiliza el video, silencia su audio y rellena con fotogramas fijos si el fragmento es corto. Un ejemplo del campo scenes:

```json
[
  {"id":"inicio","start":0,"end":4,"image":"imagenes/01_inicio.png","chapter":"El origen","camera":{"zoom":[1,1.04]}},
  {"id":"puente","start":4,"end":10,"video":"fuentes/puente.mp4","seek":1.5,"chapter":"El recorrido","dissolve_seconds":0.25,"camera":{"zoom":[1,1]}}
]
```

Los tiempos son segundos contiguos y seek indica el punto de entrada en el video fuente. El motor centra y recorta para cubrir el cuadro. Para mostrar un apoyo durante una explicación, divide la escena y sustituye la imagen o el clip del fragmento central sin cambiar la duración total de la voz. Ajusta el punto de entrada cuando vuelvas a cámara.

```powershell
./studio.ps1 check viaje
./studio.ps1 preview viaje
./studio.ps1 render viaje
./studio.ps1 render viaje --uhd
```

Las previas tienen 640 píxeles de lado largo. Cada ejecución guarda una entrega nueva por fecha en previas o exportaciones. En documental agrega chapter al inicio de cada sección y cover_seconds a la raíz para elegir el fotograma de portada. Revisa la lista de capítulos y la miniatura antes de publicarlos. UHD fija el lado largo en 3840, sin recuperar detalle ausente de la fuente. Los efectos y la música se configuran en audio como en el README. Conserva permisos y licencias.

## Presentador y transcripción opcional

```powershell
./studio.ps1 new charla --workflow presenter
# Copia tu grabación con sonido a proyectos/charla/fuentes/camara.mp4
./studio.ps1 camera charla --trim
./studio.ps1 camera charla --trim --apply
./studio.ps1 preview charla
```

La primera llamada solo informa. Revisa los cortes antes de aplicarlos. Sin --trim se usa la grabación entera. Para elegir intervalos manualmente usa `--cuts '[[0,2],[4,8]]'` en lugar de --trim. Trabaja con video de velocidad constante y audio sincronizado desde cero. La cámara original sigue intacta. Para rehacer los cortes tras generar voz o subtítulos, parte de un proyecto nuevo. El filtro de voz y el contraste inicial se pueden ajustar con voice.filters y video.contrast.

Instala Whisper únicamente si vas a transcribir. La preparación inicial descarga paquetes y un modelo multilingüe. Después la transcripción utiliza CPU y archivos locales.

```powershell
.\.venv\Scripts\python -m pip install -r requirements-whisper.txt
.\.venv\Scripts\python -c "from faster_whisper import WhisperModel; WhisperModel('tiny', device='cpu', compute_type='int8')"
./studio.ps1 transcribe charla --language es
./studio.ps1 render charla
```

También puedes pasar `--model RUTA_LOCAL`. Corrige nombres, tiempos y saltos de línea en el SRT antes de publicar. El comando protege subtítulos existentes. Una voz propia en otro flujo se puede transcribir igual.

## Blender y revisión

```powershell
./studio.ps1 blender viaje --file fuentes/escena.blend --start 1 --end 96
./studio.ps1 qc viaje --file exportaciones/FECHA/reel-final-limpio.mp4
```

Elige un archivo .blend de confianza preparado con las texturas, cámara, formato de imagen, motor y velocidad correctos. El comando desactiva autoejecución de Python, renderiza a PNG y devuelve la ruta de un clip mudo con los fps del proyecto. Selecciona el clip revisado mediante video. También puedes importar directamente MP4 generados en otra herramienta. No se ejecuta un mapa ni un guion de Blender específico del autor.

## Proveedores y gastos

Los proyectos nuevos arrancan con material local, presupuesto cero y cero caracteres autorizados. Solo se han implementado las combinaciones indicadas. El proveedor de imagen y las pistas de música y efectos son archivos locales. Puedes crearlos con herramientas externas. Nunca pegues claves en un proyecto.

- Para ElevenLabs selecciona `providers.voice = "elevenlabs"`. Completa guion/direccion.json con una voz autorizada, un modelo disponible y los mismos identificadores y orden que en scenes. Ajusta generation.tts_max_characters y generation.tts_usd_per_1000 según tu plan. Usa rutas nuevas para voz y SRT. La síntesis actualiza tiempos y subtítulos. Revisa la alineación antes de renderizar.
- Para Kling selecciona `providers.video = "fal"`. Configura una imagen PNG y el prompt en generation.fal.scenes según el identificador de escena. Comprueba el precio máximo por segundo, endpoint y duración. Revisa el clip y selecciona manualmente el archivo descargado.
- Ambos comparten generation.budget_usd. Las reservas son estimaciones según tus tarifas. No controlan la facturación del proveedor. Conserva los recibos incluso si la conexión falló. Si una interrupción deja registros/provider.lock, verifica primero el trabajo pendiente en el proveedor y que ningún proceso siga activo.

```powershell
./studio.ps1 costs viaje
# Solo tras revisar los datos, el costo y la autorización del titular
./studio.ps1 tts viaje --approve
./studio.ps1 fal-submit viaje --scene 01_inicio --approve
./studio.ps1 fal-poll viaje --approve
```

El motor lee las claves de las variables del proceso o del .env local únicamente en los comandos externos. La voz se envía como texto y la generación de video transmite la imagen y el prompt. No se suben los proyectos completos. Para el cierre consulta audit, clean y archive en el README. El ZIP no incluye bibliotecas externas ni herramientas.

## Quick start in English

Use Python 3.11–3.13 and FFmpeg with FFprobe, libass and libx264. Install requirements.txt in a virtual environment. Run `python herramientas/cli.py doctor`, then `python herramientas/cli.py demo --workflow story`. Try presenter, documentary or custom. Use new to start a private project and check, preview and render to produce dated exports. Paid providers are optional and require explicit approval. Never commit your media or credentials.
