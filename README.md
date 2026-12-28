# Hiko Reels Studio

MVP 1.0 · [Guía de los cuatro flujos](MVP.md) · [MIT](LICENSE) · [Montaje de cámara](MONTAJE.md) · [Perfiles, costos y verificación](ESTUDIO.md) · [Guía del agente](AGENTS.md)

Montaje local de historias ilustradas: imágenes, clips opcionales, narración,
subtítulos, cámara suave, transiciones, música y efectos. Python y FFmpeg locales o en Docker.
No requiere MoneyPrinterTurbo ni una sesión de Codex. Los recursos pueden prepararse
con cualquier herramienta y la configuración se edita como JSON.

## Pruébalo con archivos sintéticos

Instala Python 3.11 a 3.13, FFmpeg y FFprobe. Desde la raíz en PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
./studio.ps1 doctor
./studio.ps1 demo --workflow story
```

| Idea | Material | Montaje | Entrega |
| --- | --- | --- | --- |
| Historia | Voz + fotos | story | Reel |
| Presentación | Cámara + apoyos | presenter | Video con cortes |
| Documental | Voz + ilustraciones + renders | documentary | Video, capítulos y portada |
| Comercial | Imágenes y clips | custom | Formato libre |

[Guía y comandos de producción · English quick start](MVP.md). El motor recibe instrucciones de montaje. La investigación, el guion y la revisión editorial corresponden al creador o a su agente. Los proyectos antiguos con scripts propios se conservan. Para usar un montaje 3D anterior en el flujo nuevo, asigna sus clips a escenas de un proyecto nuevo.

## Flujo anterior con Docker (Windows / PowerShell)

Requisitos: Git y Docker Desktop con contenedores Linux.

```powershell
./reel.ps1 build
./reel.ps1 test
./reel.ps1 nuevo -Proyecto mi-historia
```

Completa `proyectos/mi-historia/proyecto.json`, el guion y sus recursos. Después:

```powershell
./reel.ps1 check -Proyecto mi-historia
./reel.ps1 render -Proyecto mi-historia
./reel.ps1 clean -Proyecto mi-historia
```

`render` genera `exportaciones/reel-final-limpio.mp4` y `reel-final-subtitulado.mp4`.
En la ruta anterior de reel.ps1 el render reemplaza las exportaciones del proyecto y conserva los originales. `clean` muestra una simulación de la limpieza. Estos tres comandos se ejecutan sin red y no consumen APIs.

## Archivos por historia

```text
proyectos/mi-historia/          # contenido local, excluido de Git
  proyecto.json
  guion/direccion.json
  imagenes/
  audio/
  video-ia/
  portada/
  registros/
  exportaciones/
  temporales/
biblioteca/audio/             # música y efectos compartidos, locales
```

Cada escena define `id`, `narration`, `start`, `end`, `image` y, opcionalmente, `video`,
`camera.zoom`, `dissolve_seconds` y `overlay`. Los tiempos son segundos y deben ser
contiguos. El total se redondea al fotograma más cercano. La caché usa hashes de
recursos, configuración y motor para evitar reutilizar imágenes o ajustes viejos.

Puedes usar imágenes de cualquier herramienta; no hay un conector de imágenes incluido.
Los clips cortos se rellenan con sus propios fotogramas, sin bucles ni audio de origen.
La narración conserva su velocidad natural. La música permite filtros, ganancia y una
envolvente de volumen; cada efecto permite tiempo de entrada, duración y nivel.

## Variables de entorno y generación opcional

```powershell
Copy-Item .env.example .env
# Editar .env localmente: ELEVENLABS_API_KEY y FAL_KEY.
```

También se aceptan variables del proceso con esos nombres; tienen prioridad sobre
`.env`. `HIKO_ENV_FILE` permite elegir otro archivo de entorno. Sólo los comandos
de proveedores reciben estas credenciales. `.env` y los medios no entran en Git
ni en el contexto de construcción de Docker.

```powershell
./reel.ps1 tts -Approve -Proyecto mi-historia
./reel.ps1 fal-submit -Approve -Proyecto mi-historia -Escena 01_inicio
./reel.ps1 fal-poll -Approve -Proyecto mi-historia
```

Estos comandos sí pueden generar cargos. Antes de utilizarlos:

1. Configurar los límites de generación de proyecto.json (parten de cero, incluida la tarifa tts_usd_per_1000). Completar guion, dirección, voz y modelo en `guion/direccion.json`. Verificar sus IDs
   en el proveedor. `tts` pide narración con alineación, crea el SRT y actualiza tiempos.
   Revisar después los tiempos de música y efectos.
2. Para fal, completar la acción en `generation.fal.scenes`, revisar endpoint, tarifa,
   unidad y presupuesto. El conector usa los parámetros de Kling v3 image-to-video;
   cambiar de familia de modelo requiere adaptar el payload en `providers.py`.
3. Revisar los clips descargados y seleccionarlos mediante `scene.video`.

Los precios e IDs de las plantillas son ejemplos, no garantías de disponibilidad o
precio actual. La reserva de presupuesto no equivale a una factura. No hay reintentos
automáticos de solicitudes pagadas; un recibo ambiguo bloquea la repetición hasta
revisar el proveedor. Los recursos existentes se reutilizan.

## GitHub

El repositorio contiene motor, plantillas, documentación y pruebas. Las historias,
prompts privados, recibos, licencias locales, claves y medios quedan excluidos.
Revisa `git status` y `git diff --cached` antes de cada commit. No uses `git add -f`
para subir recursos ignorados. Conserva las licencias de la música en la biblioteca local.

El código se distribuye con licencia MIT. Esta licencia no sustituye los permisos de
música, voces, imágenes o modelos externos.

## Validación

`./reel.ps1 test` ejecuta pruebas sin red: montaje de escena más corta que su clip,
fundidos, subtítulos, audio, límites de rutas/tiempos, reutilización sin cargos,
recibos ambiguos y presupuesto. GitHub Actions ejecuta las mismas pruebas en Docker.
Las APIs pagadas no se llaman en las pruebas.

También se puede ejecutar sin PowerShell:

```sh
docker build -t hiko-reels-studio:local .
docker run --rm --network none --mount "type=bind,source=$PWD,target=/reels" hiko-reels-studio:local check /reels/proyectos/mi-historia/proyecto.json
```

### Subtítulos compactos y ambientes

Para generar ASS desde la alineación guardada, sin llamadas pagadas:

```powershell
docker run --rm --network none --mount "type=bind,source=$PWD,target=/reels" --entrypoint python hiko-reels-studio:local /reels/herramientas/captions.py /reels/proyectos/mi-historia
```

Después selecciona `audio/subtitulos.ass` en `subtitles.file` y usa `FontSize=68`
en `subtitles.style`. El ASS usa resolución 1080×1920, centrado en (540,1440),
letra de 68 px, hasta 5 palabras por bloque y hasta dos líneas de 22 caracteres.
La posición es un ajuste editorial, no una garantía para toda interfaz de red social.

`audio.ambiences` admite pistas de fondo con `id`, `file`, `start`, `source_start`,
`relative_db`, `filters` y `envelope` de pares [segundo, amplitud]. Se normalizan
respecto de la narración y usan fundidos suaves, conservando la música por separado.
Los tiempos de la envolvente deben ser crecientes. El motor no genera ni descarga
el archivo ambiental: debe existir en el proyecto o la biblioteca local.

## Espacio y cierre de proyectos

Desde la raíz, con Python 3.10 o posterior. En Windows usa `./studio.ps1` en lugar de `python herramientas/studio.py`. Puedes definir `HIKO_PYTHON` con la ruta del intérprete.

```sh
python herramientas/studio.py audit mi-historia
python herramientas/studio.py clean mi-historia
python herramientas/studio.py clean mi-historia --apply
python herramientas/studio.py archive mi-historia --output ../mi-historia.zip
python herramientas/studio.py archive mi-historia --output ../mi-historia.zip --apply
```

- **audit** agrupa duplicados por SHA-256. El ahorro potencial por duplicados puede solaparse con la caché. Ningún duplicado se elimina por coincidencia de contenido.
- **clean** muestra una simulación. Con `--apply` elimina únicamente archivos de caché registrados por el motor tras un render verificado y cuyo contenido sigue intacto. No trabajes sobre el proyecto mientras se limpia. Las producciones antiguas sin registro requieren revisión manual.
- **archive** prepara un ZIP privado fuera del proyecto. Solo escribe con `--apply`, comprueba cada entrada por SHA-256 y deja intactas las fuentes. Excluye la caché verificada. No incorpora dependencias externas, herramientas ni recursos compartidos fuera del proyecto. Revisa la privacidad antes de compartir. Si falla la verificación, descarta el ZIP parcial.

La skill `cleanup` guía el cierre. El comando `auditar` de reel.ps1 sigue dedicado al control de calidad audiovisual.
