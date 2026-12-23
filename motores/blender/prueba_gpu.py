"""Prueba local en una sesión nueva de Blender. --guardar activa OptiX."""
import bpy
import pathlib
import sys

out = pathlib.Path(sys.argv[sys.argv.index("--") + 1]).resolve()
out.mkdir(parents=True, exist_ok=True)
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.refresh_devices()
cards = [d for d in prefs.devices if d.type == "OPTIX" and "NVIDIA" in d.name]
if not cards:
    raise RuntimeError("No se encontró una GPU NVIDIA con OptiX")
for d in prefs.devices:
    d.use = d in cards
print("HIKO OptiX:", [d.name for d in cards], flush=True)
s = bpy.context.scene
s.render.resolution_x, s.render.resolution_y = 360, 640
s.render.resolution_percentage = 100
s.render.image_settings.file_format = "PNG"
s.render.fps = 24
s.render.engine = "CYCLES"
s.cycles.device = "GPU"
s.cycles.samples = 4
s.cycles.use_denoising = False
for engine in ("CYCLES","BLENDER_EEVEE"):
    s.render.engine = engine
    s.render.filepath = str(out / (engine + ".png"))
    bpy.ops.render.render(write_still=True)
    if engine == 'BLENDER_EEVEE':
        import gpu
        print('HIKO EEVEE', gpu.platform.renderer_get(), flush=True)
    print("HIKO render OK",engine,flush=True)
    if engine == "CYCLES" and "--guardar" in sys.argv:
        bpy.ops.wm.save_userpref()
