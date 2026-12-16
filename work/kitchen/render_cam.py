# usage: blender -b kitchen_full.blend -P render_cam.py -- mode(wb|cycles) out.png [samples] [resx] [resy] [camera]
import bpy, sys, os, time
argv = sys.argv[sys.argv.index('--') + 1:]
mode, out = argv[0], argv[1]
samples = int(argv[2]) if len(argv) > 2 else 64
rx = int(argv[3]) if len(argv) > 3 else 1280
ry = int(argv[4]) if len(argv) > 4 else 720
camname = argv[5] if len(argv) > 5 else 'CamRef'
sc = bpy.context.scene
import json, math
from mathutils import Vector
tw = json.loads(os.environ.get('KTWEAK', '{}'))
if 'sun' in tw:
    el, az, en = tw['sun']
    el, az = math.radians(el), math.radians(az)
    D = Vector((-math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), -math.sin(el)))
    s = bpy.data.objects['Sun']; s.rotation_euler = D.to_track_quat('-Z', 'Y').to_euler(); s.data.energy = en
if 'suncol' in tw: bpy.data.objects['Sun'].data.color = tw['suncol']
if 'world' in tw: sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = tw['world']
if 'fill' in tw: bpy.data.objects['FillCeiling'].data.energy = tw['fill']
if 'glow' in tw: bpy.data.objects['WindowGlow'].data.energy = tw['glow']
if 'look' in tw: sc.view_settings.look = tw['look']
if 'exposure' in tw: sc.view_settings.exposure = tw['exposure']
if 'border' in tw:
    sc.render.use_border = True; sc.render.use_crop_to_border = True
    sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = tw['border']
if 'caustics' in tw: sc.cycles.caustics_refractive = sc.cycles.caustics_reflective = bool(tw['caustics'])
if 'bounces' in tw: sc.cycles.max_bounces = sc.cycles.transmission_bounces = sc.cycles.glossy_bounces = tw['bounces']
if 'thinglass' in tw:
    import bpy as _b
    for mn in tw['thinglass']:
        m = _b.data.materials[mn]; nt = m.node_tree; nt.nodes.clear()
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); gl = nt.nodes.new('ShaderNodeBsdfGlossy'); gl.inputs['Roughness'].default_value = 0.02
        lw = nt.nodes.new('ShaderNodeLayerWeight'); lw.inputs['Blend'].default_value = 0.25
        mx = nt.nodes.new('ShaderNodeMixShader'); o = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(lw.outputs['Fresnel'], mx.inputs[0]); nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], o.inputs['Surface'])
sc.camera = bpy.data.objects[camname]
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = rx, ry, 100
if mode == 'wb':
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light = 'STUDIO'; sh.color_type = 'MATERIAL'
    sh.show_shadows = False; sh.show_cavity = False
    sc.view_settings.view_transform = 'Standard'
else:
    prefs = bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type = 'OPTIX'
    prefs.get_devices()
    for d in prefs.devices:
        d.use = (d.type == 'OPTIX')
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'GPU'
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = 'OPENIMAGEDENOISE'
    sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = 0.02
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = out
t = time.time()
bpy.ops.render.render(write_still=True)
print('RENDER DONE %.1fs -> %s' % (time.time() - t, out))
