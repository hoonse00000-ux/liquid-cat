# Render the baked game version unlit (emission = baked texture, no lights) from a camera.
# usage: blender -b assets/kitchen_bake.blend -P render_baked.py -- out.png [resx] [resy] [camera] [samples]
import bpy, sys, os
argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]
rx = int(argv[1]) if len(argv) > 1 else 1280
ry = int(argv[2]) if len(argv) > 2 else 720
camname = argv[3] if len(argv) > 3 else 'CamRef'
samples = int(argv[4]) if len(argv) > 4 else 24
sc = bpy.context.scene
for m in bpy.data.materials:
    if m.name.startswith('K_') and m.use_nodes:
        nt = m.node_tree
        tex = [n for n in nt.nodes if n.type == 'TEX_IMAGE'][0]
        o = [n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'][0]
        em = nt.nodes.new('ShaderNodeEmission')
        nt.links.new(tex.outputs['Color'], em.inputs['Color'])
        nt.links.new(em.outputs[0], o.inputs['Surface'])
    elif m.name.startswith('GlassPlaceholder'):
        nt = m.node_tree; nt.nodes.clear()
        tr = nt.nodes.new('ShaderNodeBsdfTransparent'); gl = nt.nodes.new('ShaderNodeBsdfGlossy')
        gl.inputs['Roughness'].default_value = 0.05
        mx = nt.nodes.new('ShaderNodeMixShader'); mx.inputs[0].default_value = 0.12
        o = nt.nodes.new('ShaderNodeOutputMaterial')
        nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(gl.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], o.inputs['Surface'])
for ob in sc.objects:
    if ob.type == 'LIGHT':
        ob.hide_render = True
if sc.world and sc.world.use_nodes:
    sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
vs = sc.view_settings
vs.view_transform = 'Standard'
vs.look = 'None'
vs.exposure = 0.0
vs.gamma = 1.0
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type == 'OPTIX')
sc.render.engine = 'CYCLES'
sc.cycles.device = 'GPU'
sc.cycles.samples = samples
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 6
sc.camera = bpy.data.objects[camname]
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = rx, ry, 100
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = out
sc.use_nodes = False
if os.environ.get('KBORDER'):
    b = [float(v) for v in os.environ['KBORDER'].split(',')]
    sc.render.use_border = True; sc.render.use_crop_to_border = True
    sc.render.border_min_x, sc.render.border_max_x, sc.render.border_min_y, sc.render.border_max_y = b
bpy.ops.render.render(write_still=True)
print('BAKED RENDER DONE', out)
