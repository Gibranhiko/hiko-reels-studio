---
name: hiko-cleanup
description: Audita espacio, protege fuentes y entregables, archiva proyectos y limpia cachés locales de Hiko Reels Studio.
---

# Cierre de una producción

1. Identifica el proyecto solicitado en proyectos/. No publiques archivos ni envíes material a servicios externos.
2. Ejecuta ./studio.ps1 audit NOMBRE o python herramientas/studio.py audit NOMBRE. Informa por separado bytes totales, duplicados y caché verificable. Las cantidades se pueden solapar.
3. Conserva originales, material generado de pago, subtítulos, licencias, narraciones, proyectos 3D, scripts y versiones finales. Un duplicado puede estar referenciado por su ruta. Las carpetas temporales antiguas también pueden contener insumos únicos.
4. Si se pidió archivar, usa archive NOMBRE --output DESTINO.zip. Revisa dependencias externas, datos privados y espacio libre. Con --apply exige verified=true antes de considerar la copia válida. El ZIP cubre solo la carpeta del proyecto. Guarda aparte los recursos externos y verifica sus hashes si el usuario pidió una migración.
5. Ejecuta clean NOMBRE sin opciones. Si hay autorización de limpieza y la lista coincide con la revisión, repite con --apply. Nunca elimines una carpeta completa para suplir un registro de caché ausente. Detente ante cambios inesperados.
6. Repite audit, coteja las entregas con sus hashes previos y comunica el ahorro efectivo, las exclusiones y cualquier fallo. Evita tocar la aplicación, el historial del agente y otras producciones.
