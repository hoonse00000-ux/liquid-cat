# blender -b story.blend -P pose_strip.py -- Rig Action outprefix camdist camheight frames...
import bpy, sys, math
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]
rig_name, act, pre, dist, h = argv[0], argv[1], argv[2], float(argv[3]), float(argv[4])
frames = [int(f) for f in argv[5:]]
sc = bpy.context.scene
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'; prefs.get_devices()
for d in prefs.devices: d.use = (d.type == 'OPTIX')
sc.render.engine = 'CYCLES'; sc.cycles.device = 'GPU'; sc.cycles.samples = 12
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 480, 360, 100
sc.view_settings.exposure = -0.3
rig = bpy.data.objects[rig_name]
other = 'MouseRig' if rig_name == 'CatRig' else 'CatRig'
for o in [bpy.data.objects[other]] + list(bpy.data.objects[other].children): o.hide_render = True
rig.location = (-1.2, -0.6, 0); rig.rotation_euler = (0, 0, math.radians(-60))
ad = rig.animation_data or rig.animation_data_create()
ad.action = bpy.data.actions[act]
if len(ad.action.slots): ad.action_slot = ad.action.slots[0]
cd = bpy.data.cameras.new('PC'); cd.lens = 50; cd.clip_start = 0.005
co = bpy.data.objects.new('PC', cd); sc.collection.objects.link(co); sc.camera = co
# 3/4 front view: character faces -Y rotated by -60deg -> facing direction
fz = math.radians(-60); face = Vector((math.sin(fz), -math.cos(fz), 0))
side = Vector((face.y, -face.x, 0))
co.location = Vector(rig.location) + (face * 0.8 + side * 0.6).normalized() * dist + Vector((0, 0, h))
tgt = Vector(rig.location) + Vector((0, 0, h * 0.6))
co.rotation_euler = (tgt - co.location).to_track_quat('-Z', 'Y').to_euler()
for f in frames:
    sc.frame_set(f)
    sc.render.filepath = '%s_%02d.png' % (pre, f)
    bpy.ops.render.render(write_still=True)
    print('POSE', f)
