# Preview renders of assets/cat.blend
# usage: blender -b assets/cat.blend -P render_cat.py -- <turn|poses|mat> <clay|jelly> out.png [samples]
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catlib import *
from mathutils import Vector
import cat_anims

a = sys.argv[sys.argv.index('--') + 1:]
mode, style, out = a[0], a[1], os.path.join(HERE, a[2])
samples = int(a[3]) if len(a) > 3 else 32
scn = bpy.context.scene
rig = bpy.data.objects['CatRig']
rig.animation_data_create()

if style == 'clay':
    scn.render.engine = 'BLENDER_WORKBENCH'
    sh = scn.display.shading
    sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (1.0, 0.45, 0.08)
    scn.display.shading.show_specular_highlight = True
    scn.render.film_transparent = False
    sh.color_type = 'MATERIAL'
    bpy.data.materials['CatJelly'].diffuse_color = (1.0, 0.45, 0.08, 1)
    bpy.data.materials['CatEye'].diffuse_color = (0.05, 0.05, 0.3, 1)
else:
    scn.render.engine = 'CYCLES'
    cy = scn.cycles
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        prefs.compute_device_type = 'CUDA'
        prefs.get_devices()
        ok = False
        for d in prefs.devices:
            d.use = (d.type == 'CUDA')
            ok = ok or d.use
        cy.device = 'GPU' if ok else 'CPU'
    except Exception as e:
        print('GPU setup failed', e); cy.device = 'CPU'
    print('cycles device', cy.device)
    cy.samples = samples
    cy.use_denoising = True
    cy.max_bounces = 16; cy.transmission_bounces = 16; cy.glossy_bounces = 6
    cy.diffuse_bounces = 3; cy.volume_bounces = 1; cy.transparent_max_bounces = 8
    cy.caustics_reflective = False; cy.caustics_refractive = False
    cy.blur_glossy = 1.0
    cy.volume_step_rate = 4.0
    cy.sample_clamp_indirect = 8.0
    # world
    w = bpy.data.worlds.new('W'); scn.world = w; w.use_nodes = True
    nt = w.node_tree; bg = nt.nodes['Background']
    tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    nt.links.new(tc.outputs['Generated'], sep.inputs[0])
    nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    ramp.color_ramp.elements[0].position = 0.45; ramp.color_ramp.elements[0].color = (0.18, 0.17, 0.17, 1)
    ramp.color_ramp.elements[1].position = 0.75; ramp.color_ramp.elements[1].color = (0.75, 0.72, 0.70, 1)
    nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
    bg.inputs['Strength'].default_value = 0.7
    # floor + backdrop
    bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
    fl = bpy.context.active_object
    fm = bpy.data.materials.new('floor'); fm.use_nodes = True
    b = fm.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (0.42, 0.40, 0.42, 1); b.inputs['Roughness'].default_value = 0.35
    fl.data.materials.append(fm)
    # lights: soft key front-left, cool fill, strong warm back light
    add_area('key', (0.9, -1.0, 1.0), (0, 0, 0.12), 60, 0.8, (1.0, 0.95, 0.9))
    add_area('fill', (-1.0, -0.6, 0.4), (0, 0, 0.12), 12, 1.0, (0.8, 0.88, 1.0))
    add_area('back', (-0.25, 1.1, 0.55), (0, 0, 0.15), 140, 0.6, (1.0, 0.72, 0.42))
    add_area('top', (0.0, 0.2, 1.4), (0, 0, 0.1), 25, 1.2, (1.0, 1.0, 1.0))
scn.render.image_settings.file_format = 'PNG'
scn.view_settings.view_transform = 'AgX'
scn.view_settings.look = 'AgX - Medium High Contrast' if style == 'jelly' else 'None'


def set_action(name, frame):
    act = bpy.data.actions[name]
    rig.animation_data.action = act
    if rig.animation_data.action_slot is None and len(act.slots):
        rig.animation_data.action_slot = act.slots[0]
    scn.frame_set(frame)


def shot(cam, path, rx, ry):
    scn.camera = cam
    scn.render.resolution_x = rx; scn.render.resolution_y = ry
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


paths = []
if mode == 'turn':
    set_action('Idle', 0)
    c = Vector((0, 0.0, 0.15))
    views = [('front', Vector((0, -2, 0)), Vector((0, 0, 1))), ('side', Vector((2, 0, 0)), Vector((0, 0, 1))),
             ('back', Vector((0, 2, 0)), Vector((0, 0, 1))), ('top', Vector((0, 0, 2)), Vector((0, 1, 0)))]
    for name, d, up in views:
        cam = add_camera('cam_' + name, c + d, c + Vector((0, 0, 0)), ortho=0.60, up=up)
        if name == 'top':
            cam.location = Vector((0, 0.0, 2)); cam.rotation_quaternion = look_at_rot(cam.location, Vector((0, 0.0, 0)), up)
        paths.append(shot(cam, os.path.join(HERE, '_r_%s.png' % name), 480, 540))
    compose(paths, 4, out)
elif mode == 'poses':
    names = list(cat_anims.ACTIONS.keys())
    tgt = Vector((0, 0.0, 0.16))
    cam = add_camera('cam34', tgt + Vector((0.95, -0.78, 0.28)), tgt, lens=58)
    for nm in names:
        set_action(nm, cat_anims.PREVIEW[nm])
        paths.append(shot(cam, os.path.join(HERE, '_p_%s.png' % nm), 480, 360))
    compose(paths, 4, out)
elif mode == 'mat':
    set_action(a[4] if len(a) > 4 else 'Idle', 0)
    tgt = Vector((0, 0.0, 0.15))
    cam = add_camera('camm', tgt + Vector((0.75, -0.75, 0.18)), tgt, lens=55)
    shot(cam, out, 960, 540)
elif mode == 'one':   # one action frame, 4 directions:  one clay out.png 32 Action frame
    nm, fr = a[4], int(a[5])
    set_action(nm, fr)
    tgt = Vector((0, 0.0, 0.14))
    for i, d in enumerate((Vector((0.95, -0.78, 0.28)), Vector((-0.9, -0.5, 0.5)), Vector((0.7, 0.9, 0.5)), Vector((0.2, -0.3, 1.2)))):
        cam = add_camera('c1', tgt + d, tgt, lens=62)
        paths.append(shot(cam, os.path.join(HERE, '_o_%d.png' % i), 640, 480))
    compose(paths, 2, out)
elif mode == 'frames':   # strip of one action
    nm = a[4]
    act = bpy.data.actions[nm]
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    n = int(a[5]) if len(a) > 5 else 8
    tgt = Vector((0, 0.0, 0.16))
    side = len(a) > 6 and a[6] == 'side'
    cam = add_camera('camf', tgt + (Vector((2, 0, 0)) if side else Vector((1.05, -0.62, 0.30))), tgt,
                     lens=58 if not side else 50)
    if side:
        cam.data.type = 'ORTHO'; cam.data.ortho_scale = 0.62
    for i in range(n):
        f = round(f0 + (f1 - f0) * i / (n - 1))
        set_action(nm, f)
        paths.append(shot(cam, os.path.join(HERE, '_f_%d.png' % i), 480, 360))
    compose(paths, 4, out)
for p in paths:
    if os.path.exists(p):
        os.remove(p)
print('WROTE', out)
