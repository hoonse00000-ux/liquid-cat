# blender -b kitchen_full.blend -P look_test.py -- outprefix samples width json_tweaks
import bpy, sys, json, math, time
from mathutils import Vector
argv = sys.argv[sys.argv.index('--') + 1:]
pre = argv[0]; samples = int(argv[1]); W = int(argv[2])
import os
tw = json.loads(os.environ.get('KTW', '{}'))
sc = bpy.context.scene
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'; prefs.get_devices()
for d in prefs.devices: d.use = (d.type == 'OPTIX')
sc.render.engine = 'CYCLES'; sc.cycles.device = 'GPU'
sc.cycles.samples = samples; sc.cycles.use_denoising = True; sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.use_adaptive_sampling = True; sc.cycles.adaptive_threshold = 0.03
sc.render.resolution_x = W; sc.render.resolution_y = W * 9 // 16; sc.render.resolution_percentage = 100
if 'sun' in tw:
    el, az, en = tw['sun']; el, az = math.radians(el), math.radians(az)
    D = Vector((-math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), -math.sin(el)))
    s = bpy.data.objects['Sun']; s.rotation_euler = D.to_track_quat('-Z', 'Y').to_euler(); s.data.energy = en
if 'suncol' in tw: bpy.data.objects['Sun'].data.color = tw['suncol']
if 'world' in tw: sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = tw['world']
if 'worldcol' in tw: sc.world.node_tree.nodes['Background'].inputs['Color'].default_value = tw['worldcol'] + [1.0]
for ln in ('FillCeiling', 'WindowGlow', 'BounceFill'):
    if ln in tw: bpy.data.objects[ln].data.energy = tw[ln]
    if ln + 'Col' in tw: bpy.data.objects[ln].data.color = tw[ln + 'Col']
if 'cam' in tw:
    c = bpy.data.objects[tw['cam']]; sc.camera = c
if 'topdown' in tw:
    cd = bpy.data.cameras.new('Top'); cd.type = 'ORTHO'; cd.ortho_scale = 5.6
    co = bpy.data.objects.new('Top', cd); sc.collection.objects.link(co)
    co.location = (0, 0, 2.5); co.rotation_euler = (0, 0, 0); sc.camera = co
    bpy.data.objects['Ceiling'].hide_render = True
    sc.render.resolution_x = W; sc.render.resolution_y = int(W * 5.5 / 4.5)
t = time.time()
bpy.ops.render.render()
print('RENDER %.1fs' % (time.time() - t))
img = bpy.data.images['Render Result']
looks = tw.get('looks', [['AgX', 'AgX - Punchy', 0.0]])
sc.render.image_settings.file_format = 'PNG'
for i, (vt, lk, ex) in enumerate(looks):
    sc.view_settings.view_transform = vt; sc.view_settings.look = lk; sc.view_settings.exposure = ex
    p = '%s_%d.png' % (pre, i)
    img.save_render(p, scene=sc)
    print('SAVED', p, vt, lk, ex)
