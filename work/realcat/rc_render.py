# Preview renders of the realistic cat.
# usage: blender -b <file.blend> -P rc_render.py -- <mode> <out.png> [args]
#   modes: turn | poses | strip <Action> [n] [side|front|top] | one <Action> <frame> | head
#   add "rotx" when rendering stage_model.blend (faces +X) so it is shown facing -Y like the final asset.
import bpy, sys, os, math
from mathutils import Vector, Matrix
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import *

a = sys.argv[sys.argv.index('--') + 1:]
mode, out = a[0], os.path.join(HERE, a[1])
rest = a[2:]
scn = bpy.context.scene
rig = bpy.data.objects['RealCatRig']
if 'rotx' in rest:
    rig.rotation_euler = (0, 0, -math.pi / 2)
    rest = [r for r in rest if r != 'rotx']
SAMPLES = 24
for r in list(rest):
    if r.startswith('s='):
        SAMPLES = int(r[2:]); rest.remove(r)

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
    print('GPU setup failed', e)
    cy.device = 'CPU'
cy.samples = SAMPLES
cy.use_denoising = True
cy.max_bounces = 6
cy.diffuse_bounces = 2
cy.glossy_bounces = 3
cy.caustics_reflective = cy.caustics_refractive = False
scn.render.film_transparent = False
scn.view_settings.view_transform = 'AgX'
scn.view_settings.look = 'AgX - Medium High Contrast'
scn.render.image_settings.file_format = 'PNG'

# world: soft grey-blue sky gradient
w = bpy.data.worlds.new('W'); scn.world = w; w.use_nodes = True
nt = w.node_tree; bg = nt.nodes['Background']
tc = nt.nodes.new('ShaderNodeTexCoord'); sep = nt.nodes.new('ShaderNodeSeparateXYZ')
ramp = nt.nodes.new('ShaderNodeValToRGB')
nt.links.new(tc.outputs['Generated'], sep.inputs[0])
nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
ramp.color_ramp.elements[0].position = 0.45; ramp.color_ramp.elements[0].color = (0.20, 0.19, 0.18, 1)
ramp.color_ramp.elements[1].position = 0.80; ramp.color_ramp.elements[1].color = (0.62, 0.64, 0.70, 1)
nt.links.new(ramp.outputs['Color'], bg.inputs['Color'])
bg.inputs['Strength'].default_value = 0.45
# floor
me = bpy.data.meshes.new('floor')
me.from_pydata([(-4, -4, 0), (4, -4, 0), (4, 4, 0), (-4, 4, 0)], [], [(0, 1, 2, 3)])
fl = link(bpy.data.objects.new('floor', me))
fm = bpy.data.materials.new('floor'); fm.use_nodes = True
b = fm.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.42, 0.31, 0.21, 1); b.inputs['Roughness'].default_value = 0.45
me.materials.append(fm)
# lights: warm low key from front-left, cool fill, strong rim from behind
add_area('key', (-1.0, -1.2, 1.1), (0, 0, 0.15), 70, 0.9, (1.0, 0.88, 0.72))
add_area('fill', (1.3, -0.6, 0.5), (0, 0, 0.15), 14, 1.2, (0.75, 0.85, 1.0))
add_area('rim', (0.5, 1.3, 0.7), (0, 0, 0.18), 110, 0.7, (1.0, 0.9, 0.8))
add_area('top', (0.0, 0.0, 1.6), (0, 0, 0.1), 20, 1.5)

rig.animation_data_create()


def set_action(name, frame):
    act = bpy.data.actions[name]
    rig.animation_data.action = act
    if rig.animation_data.action_slot is None and len(act.slots):
        rig.animation_data.action_slot = act.slots[0]
    scn.frame_set(int(frame))


def shot(cam, path, rx, ry):
    scn.camera = cam
    scn.render.resolution_x, scn.render.resolution_y = rx, ry
    scn.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def rest_pose():
    rig.animation_data.action = None
    for pb in rig.pose.bones:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


PREVIEW = {'Idle': 0, 'Walk': 8, 'SleepCurl': 0, 'WakeStretch': 46, 'Sit': 30, 'SitIdle': 40,
           'Alert': 24, 'Startle': 18, 'HopUp': 13}
paths = []
if mode == 'turn':
    if 'Idle' in bpy.data.actions and 'rest' not in rest:
        set_action('Idle', 0)
    else:
        rest_pose()
    c = Vector((0, 0.03, 0.17))
    views = [('front', Vector((0, -1.6, 0.12)), 0.55), ('q34', Vector((1.05, -1.1, 0.35)), 0.65),
             ('side', Vector((1.6, 0, 0.05)), 0.80), ('back', Vector((-0.9, 1.25, 0.45)), 0.75),
             ('top', Vector((0.0, 0.001, 1.8)), 0.85)]
    for name, d, osz in views:
        cam = add_camera('cam_' + name, c + d, c, ortho=osz)
        if name == 'top':
            cam.rotation_quaternion = look_at_rot(cam.location, c, Vector((0, 1, 0)))
        paths.append(shot(cam, os.path.join(HERE, '_r_%s.png' % name), 480, 360))
    # head close-up (eyes)
    hb = rig.pose.bones['head']
    hc = rig.matrix_world @ (hb.head + (hb.tail - hb.head) * 0.4) + Vector((0, 0, 0.012))
    cam = add_camera('cam_head', hc + Vector((0.10, -0.28, 0.05)), hc, lens=85)
    paths.append(shot(cam, os.path.join(HERE, '_r_head.png'), 480, 360))
    compose(paths, 3, out)
elif mode == 'poses':
    names = [n for n in PREVIEW if n in bpy.data.actions]
    for nm in names:
        set_action(nm, PREVIEW[nm])
        # frame the pose
        dg = bpy.context.evaluated_depsgraph_get()
        body = bpy.data.objects['RealCatBody']
        ev = body.evaluated_get(dg); m = ev.to_mesh()
        import numpy as np
        co = np.empty(len(m.vertices) * 3); m.vertices.foreach_get('co', co); ev.to_mesh_clear()
        co = co.reshape(-1, 3) @ np.array(body.matrix_world.to_3x3()).T + np.array(body.matrix_world.translation)
        lo, hi = co.min(0), co.max(0)
        tgt = Vector(((lo + hi) / 2).tolist()); tgt.z = (lo[2] + hi[2]) / 2
        size = float(max(hi - lo))
        dv = Vector((-0.55, -0.75, 1.05)) if nm == 'SleepCurl' else Vector((1.0, -0.95, 0.42))
        cam = add_camera('cam34', tgt + dv.normalized() * (size * 2.1 + 0.25), tgt, lens=50)
        paths.append(shot(cam, os.path.join(HERE, '_p_%s.png' % nm), 480, 360))
    compose(paths, 3, out)
elif mode == 'strip':
    nm = rest[0]
    n = int(rest[1]) if len(rest) > 1 else 8
    view = rest[2] if len(rest) > 2 else 'q34'
    act = bpy.data.actions[nm]
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    tgt = Vector((0, 0.0, 0.15))
    d = {'side': Vector((1.7, 0, 0.0)), 'front': Vector((0, -1.7, 0.1)), 'top': Vector((0, 0.001, 1.8)),
         'q34': Vector((1.15, -1.05, 0.45)), 'back': Vector((-1.0, 1.2, 0.5))}[view]
    cam = add_camera('camf', tgt + d, tgt, ortho=0.85 if view != 'q34' else None, lens=50)
    if view == 'top':
        cam.rotation_quaternion = look_at_rot(cam.location, tgt, Vector((0, 1, 0)))
    for i in range(n):
        f = round(f0 + (f1 - f0) * i / (n - 1))
        set_action(nm, f)
        paths.append(shot(cam, os.path.join(HERE, '_f_%d.png' % i), 400, 300))
    compose(paths, 4, out)
elif mode == 'one':
    nm, fr = rest[0], int(rest[1])
    set_action(nm, fr)
    tgt = Vector((0, 0.0, 0.13))
    for i, d in enumerate((Vector((1.0, -0.95, 0.40)), Vector((1.6, 0, 0.05)), Vector((-0.9, -1.2, 0.6)),
                           Vector((0.0, 0.001, 1.5)))):
        cam = add_camera('c1', tgt + d, tgt, lens=50 if i == 0 else None, ortho=None if i == 0 else 0.75)
        if i == 3:
            cam.rotation_quaternion = look_at_rot(cam.location, tgt, Vector((0, 1, 0)))
        paths.append(shot(cam, os.path.join(HERE, '_o_%d.png' % i), 480, 360))
    compose(paths, 2, out)
for p in paths:
    if os.path.exists(p):
        os.remove(p)
print('WROTE', out)
