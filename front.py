"""Front-view variant for the interactive artifact.

blender.exe -b --factory-startup --python-exit-code 1 -P front.py -- [--stills 1,60,...] [--frames OUTDIR] [--res-pct N]
Builds the same scene, then swaps the side camera for a near-head-on camera
(the cat walks toward the viewer, glass in the right foreground) and adds a back wall + front key light.
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
from mathutils import Vector
import scene_build, cat_build

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if i + 1 < len(argv) else True
    return None

FRONT_END = Vector((1.60, -0.30, 0.80))
scene_build.CAM_END = FRONT_END   # liquid eyes/ears are laid out facing this camera position
scene_build.reset_and_setup()
scene_build.build_glass_and_liquid()
cat_build.build_and_animate_cat()
sc = bpy.context.scene

# --- back wall behind the cat's start (camera now looks toward -X) ---
wall = bpy.data.objects["Wall"]
back = wall.copy(); back.data = wall.data.copy()
sc.collection.objects.link(back)
back.name = "BackWall"
back.location = (-1.9, 0.0, 2.0)
back.rotation_euler = (math.radians(90), 0, math.radians(90))
base = bpy.data.objects["Baseboard"]
bb = base.copy(); sc.collection.objects.link(bb)
bb.name = "BackBaseboard"; bb.location = (-1.88, 0, 0.05); bb.rotation_euler = (0, 0, math.radians(90))

# --- front key light near the camera so the cat's face/eyes are lit ---
ld = bpy.data.lights.new("FrontKey", "AREA")
ld.energy = 70; ld.size = 1.6; ld.color = (1.0, 0.86, 0.68); ld.specular_factor = 0.6
fk = bpy.data.objects.new("FrontKey", ld); sc.collection.objects.link(fk)
fk.location = (2.3, -1.4, 1.4)
d = Vector((0.2, 0, 0.2)) - fk.location
fk.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()

# --- camera: replace side move with a front move ---
cam = bpy.data.objects["Camera"]; tgt = bpy.data.objects["CamTarget"]
for ob in (cam, tgt):
    ob.animation_data_clear()
cam.data.animation_data_clear()
cam.data.lens = 42
cam.data.dof.aperture_fstop = 6.3
KEYS = [  # frame, camera loc, target loc
    (1,   (2.40, -0.70, 0.55), (0.05, 0.05, 0.20)),
    (110, (2.40, -0.70, 0.55), (0.05, 0.05, 0.20)),
    (124, (2.40, -0.70, 0.62), (0.45, 0.03, 0.34)),
    (134, (2.40, -0.70, 0.66), (0.65, 0.02, 0.40)),
    (150, (2.25, -0.60, 0.72), (0.85, 0.01, 0.26)),
    (200, (1.70, -0.33, 0.80), (0.90, 0.00, 0.16)),
    (240, tuple(FRONT_END), (0.90, 0.00, 0.16)),
]
for f, lens in ((110, 42), (124, 33), (150, 33), (200, 42)):
    cam.data.lens = lens; cam.data.keyframe_insert("lens", frame=f)
for f, c, t in KEYS:
    cam.location = c; cam.keyframe_insert("location", frame=f)
    tgt.location = t; tgt.keyframe_insert("location", frame=f)
for ob in (cam, tgt):
    ad = ob.animation_data
    if ad and ad.action:
        fcs = ad.action.fcurves if hasattr(ad.action, "fcurves") else []
        if not fcs:
            for layer in getattr(ad.action, "layers", []):
                for strip in layer.strips:
                    for cb in strip.channelbags:
                        fcs = list(fcs) + list(cb.fcurves)
        for fc in fcs:
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"; kp.easing = "AUTO"

pct = arg("--res-pct")
if pct:
    sc.render.resolution_percentage = int(pct)

stills = arg("--stills")
if stills:
    sc.render.image_settings.file_format = "PNG"
    for f in [int(x) for x in stills.split(",")]:
        sc.frame_set(f)
        sc.render.filepath = os.path.join(HERE, "render", "front_stills", f"f{f:03d}.png")
        bpy.ops.render.render(write_still=True)

out = arg("--frames")
if out:
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 82
    sc.render.filepath = os.path.join(os.path.abspath(out), "f")
    sc.render.use_file_extension = True
    bpy.ops.render.render(animation=True)
