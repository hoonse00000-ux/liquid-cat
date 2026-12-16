"""Liquid Cat — integrates scene_build + cat_build.

Usage (headless):
  blender.exe -b --factory-startup --python-exit-code 1 -P main.py -- [--stills f1,f2,...] [--video] [--res-pct N]
Without flags it just builds and saves render/liquid_cat.blend.
"""
import sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bpy
import scene_build, cat_build

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []

def arg(name, default=None):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if i + 1 < len(argv) and not argv[i + 1].startswith("--") else True
    return default

scene_build.reset_and_setup()
scene_build.build_glass_and_liquid()
cat_build.build_and_animate_cat()

scene = bpy.context.scene
os.makedirs(os.path.join(HERE, "render"), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, "render", "liquid_cat.blend"))

pct = arg("--res-pct")
if pct:
    scene.render.resolution_percentage = int(pct)

stills = arg("--stills")
if stills:
    fmt = scene.render.image_settings.file_format
    scene.render.image_settings.file_format = "PNG"
    for f in [int(x) for x in stills.split(",")]:
        scene.frame_set(f)
        scene.render.filepath = os.path.join(HERE, "render", "stills", f"f{f:03d}.png")
        bpy.ops.render.render(write_still=True)
    scene.render.image_settings.file_format = fmt

if arg("--video"):
    scene.render.image_settings.file_format = "FFMPEG"
    scene.render.ffmpeg.format = "MPEG4"
    scene.render.ffmpeg.codec = "H264"
    scene.render.filepath = os.path.join(HERE, "render", "liquid_cat.mp4")
    bpy.ops.render.render(animation=True)
