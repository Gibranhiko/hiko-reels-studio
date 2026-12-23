# Guía del estudio · 0.4

Abre la raíz del repo con tu agente y pídele una tarea concreta. Por ejemplo, «Usa hiko-storytelling para convertir este borrador en cinco apuntadores. Mantén el giro final». El mapa está en [AGENTS.md](AGENTS.md). Si tu agente no descubre las habilidades, indícale la ruta de la Skill. Los scripts funcionan sin un agente. La interpretación narrativa y la revisión visual requieren criterio humano o un modelo adecuado.

## Perfil y ajustes

Ejecuta primero `./reel.ps1 build`. Usa los nombres de carpeta de los proyectos y rutas de medios relativas a esa carpeta.

```powershell
./reel.ps1 perfil -Perfil presentador
./reel.ps1 nuevo -Proyecto demo
./reel.ps1 costos -Proyecto demo
```

Elige presentador, negocios, ficcion, literario o memorias. Puedes guardar un perfil en `perfiles/locales/mi-estilo.json`, excluido de Git. Las propiedades locales reemplazan las de la base por clave.

```json
{
  "extends": "presentador",
  "name": "Mi estilo",
  "anchor_y": 1390,
  "target_lufs": -16,
  "caption_replacements": {"Ola": "Hola"}
}
```

Usa `-Perfil mi-estilo`. Los objetivos de audio y aspecto se usan para auditar. La tipografía, posición, sustituciones y longitud de línea se aplican al generar ASS con la acción subtitulos. La voz, el estilo, el color y la diferencia musical guían al editor. La mezcla real depende de la configuración del proyecto. Las instrucciones de la pieza prevalecen.

## Análisis local y caché

```powershell
./reel.ps1 proxy -Proyecto demo -Archivo tomas/camara.mp4
./reel.ps1 muestras -Proyecto demo -Archivo tomas/camara.mp4
./reel.ps1 transcripcion -Proyecto demo -Archivo tomas/camara.mp4 -Srt audio/fuente.srt
./reel.ps1 transcripcion -Proyecto demo -Archivo tomas/camara.mp4
./reel.ps1 subtitulos -Proyecto demo -Perfil presentador
./reel.ps1 auditar -Proyecto demo -Archivo exportaciones/reel-final-subtitulado.mp4 -Srt audio/subtitulos.srt -Perfil presentador
```

La copia ligera de 4 fps permite buscar planos. Usa el original para cortes precisos y salida final. La acción transcripcion asocia un SRT que ya tienes al hash del medio y permite consultarlo sin recalcular. No hace reconocimiento de voz. Conserva el SRT fuente fuera de temporales. La acción subtitulos usa audio/timeline.json y regenera audio/subtitulos.ass. Respalda las ediciones manuales antes de ejecutarla.

El render de escenas revisa el contenido de la imagen o clip, cámara, transición, duración, orden de zoom, parámetros del video y versión de motor. Si hay disolución incluye el plano anterior. Cambiar solo audio o subtítulos reutiliza los planos válidos y vuelve a ensamblar la entrega. El comando clean borra temporales, incluida la caché. Evita operaciones concurrentes sobre un mismo proyecto.

La acción muestras extrae hasta doce cuadros combinando intervalos regulares y cambios de imagen. La hoja JPG y su JSON con tiempos se guardan en temporales/analisis. Los tiempos corresponden al proxy y son aproximados a un cuarto de segundo.

## Leer el informe

El archivo registros/qc-NOMBRE.json incluye errores bloqueantes y observaciones. Un error de lectura, una pista ausente, audio mudo o discrepancias de duración mayores de 100 ms provocan código de salida distinto de cero. Los eventos marcan segundos de silencio, negro y congelación que merecen revisión. Una pausa dramática consciente es válida. La inspección del SRT es opcional, por tiempos y caracteres. Comprueba manualmente recorte, labios, movimiento, fuentes, legibilidad del video final y ritmo. El control automático no evalúa esas decisiones.

## Control de gasto

Las plantillas nuevas arrancan con budget_usd y tts_max_characters en cero. Usa recursos locales o define los límites por proyecto tras comprobar tarifas y autorizar el gasto. El primer límite cubre reservas de fal, el segundo limita caracteres por solicitud de voz. No son un tope global en dólares. El informe costos no consulta servicios. Revisa pending, reserved_usd y la existencia de voz antes de autorizar llamadas. Un fallo de red tras enviar puede haber generado un cargo. Conserva el recibo.

## Privacidad y alcance

Clona el código y crea un proyecto por pieza. Nunca comprimas la carpeta completa para compartirla. Comparte únicamente una revisión de Git verificada. El control de publicación usa una lista explícita de archivos y rechaza patrones de datos sensibles frecuentes. Revisa también el contenido a mano. Usa `git config --local core.hooksPath .githooks` en una instalación nueva si quieres el control de commit local y no tienes ganchos propios. El control usa el shell que incluye Git para Windows. No publiques antes de revisar la licencia.

Esta entrega cubre flujo editorial, perfiles, montaje y auditoría. No instala un grabador multicámara ni automatiza la publicación.
