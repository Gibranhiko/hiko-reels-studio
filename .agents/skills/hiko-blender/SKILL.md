---
name: hiko-blender
description: Diseña y verifica escenas originales con Blender, bpy, cámaras, fotogramas clave, pruebas GPU y render local.
---

## Preparación
Identifica versión, motor disponible y presupuesto de render. Para una entrega vertical configura resolución y fps antes de animar. Calcula cuadro como inicio + redondeo(segundos × fps). Para intervalos contiguos usa fin exclusivo y resta uno al exportar el último cuadro inclusivo. Evita cambiar preferencias globales para una prueba.

Separa raíz, torso, cuello, cabeza y extremidades. Coloca pivotes en articulaciones y conserva escala. Para un objeto que cambia de mano fija trayectoria, cuadro de contacto y restricción parental sin salto de transformación. Valida silueta y oclusiones con cámara activa. Una vista de trabajo y el render final deben mostrar el mismo cuadro si se comparan.

## Pruebas
Usa motores/blender/blender.ps1 para probar OptiX si hay NVIDIA compatible. Si falla, considera CPU o EEVEE según la escena. El script de prueba es específico de OptiX. Renderiza una muestra del inicio, contacto y salida antes de lanzar la secuencia. Revisa frecuencia y numeración antes de ensamblar. En escenas largas guarda por segmentos con nombres estables, reutiliza materiales y vuelve a renderizar los afectados.

Abre únicamente archivos de confianza y trabaja sobre copias. Si el guion pide una regla con tres señales, ancla tres eventos diferentes en la línea de tiempo. Entrega proyecto editable privado y parámetros de reconstrucción sin incluir activos privados en el motor.
