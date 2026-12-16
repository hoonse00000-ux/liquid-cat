# Preview renders for the mouse (EEVEE, cheap). Does not modify assets/mouse.blend.
# usage: blender -b --factory-startup -P render_previews.py -- <root> [turn,poses,strip,face]
import bpy, sys, os, math
import numpy as np
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index('--') + 1:]
ROOT = argv[0]
MODES = (argv[1] if len(argv) > 1 else 'turn,poses,strip,face').split(',')
WORK = os.path.join(ROOT, 'work', 'mouse')
TILES = os.path.join(WORK, 'tiles')
os.makedirs(TILES, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, 'assets', 'mouse.blend'))
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT'
scene.eevee.taa_render_samples = 24
try:
    scene.eevee.use_shadows = True
except Exception:
    pass
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.render.image_settings.color_mode = 'RGB'
scene.view_settings.view_transform = 'AgX'
try:
    scene.view_settings.look = 'AgX - Medium High Contrast'
except Exception:
    pass

# world
w = bpy.data.worlds.new('PreviewWorld')
scene.world = w
w.use_nodes = True
bg = w.node_tree.nodes['Background']
bg.inputs[0].default_value = (0.95, 0.74, 0.58, 1)
bg.inputs[1].default_value = 0.45

# floor
fm = bpy.data.meshes.new('PrevFloor')
s = 2.0
fm.from_pydata([(-s, -s, 0), (s, -s, 0), (s, s, 0), (-s, s, 0)], [], [(0, 1, 2, 3)])
floor = bpy.data.objects.new('PrevFloor', fm)
scene.collection.objects.link(floor)
mat = bpy.data.materials.new('PrevFloorMat')
mat.use_nodes = True
b = mat.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.50, 0.25, 0.09, 1)
b.inputs['Roughness'].default_value = 0.35
fm.materials.append(mat)


def add_sun(name, src_dir, strength, color, angle_deg):
    ld = bpy.data.lights.new(name, 'SUN')
    ld.energy = strength
    ld.color = color
    ld.angle = math.radians(angle_deg)
    ob = bpy.data.objects.new(name, ld)
    scene.collection.objects.link(ob)
    d = -Vector(src_dir).normalized()  # travel direction
    ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
    return ob


add_sun('Key', (-0.35, -0.85, 0.75), 3.2, (1.0, 0.84, 0.66), 5)
add_sun('Rim', (0.55, 0.95, 0.45), 4.0, (1.0, 0.62, 0.32), 3)
add_sun('Fill', (0.9, -0.35, 0.25), 0.7, (0.75, 0.85, 1.0), 10)

camd = bpy.data.cameras.new('PrevCam')
camd.lens = 85
camd.clip_start = 0.005
camd.clip_end = 20
cam = bpy.data.objects.new('PrevCam', camd)
scene.collection.objects.link(cam)
scene.camera = cam

# label (parented to camera)
lab_curve = bpy.data.curves.new('Label', 'FONT')
lab_curve.body = ''
lab = bpy.data.objects.new('Label', lab_curve)
scene.collection.objects.link(lab)
lm = bpy.data.materials.new('LabelMat')
lm.use_nodes = True
nt = lm.node_tree
nt.nodes.clear()
em = nt.nodes.new('ShaderNodeEmission')
em.inputs[0].default_value = (1, 1, 1, 1)
em.inputs[1].default_value = 1.2
out = nt.nodes.new('ShaderNodeOutputMaterial')
nt.links.new(em.outputs[0], out.inputs[0])
lab_curve.materials.append(lm)
lab.parent = cam

arm = bpy.data.objects['MouseRig']
meshes = [bpy.data.objects['MouseBody'], bpy.data.objects['MouseEyes']]


def world_verts():
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for ob in meshes:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ob.matrix_world
        pts += [mw @ v.co for i, v in enumerate(me.vertices) if i % 3 == 0]
        ev.to_mesh_clear()
    return pts


def place_camera(view_dir, W, H, margin=1.12, target=None, dist=None):
    bpy.context.view_layer.update()
    vd = Vector(view_dir).normalized()  # from target toward camera
    fwd = -vd
    up0 = Vector((0, 0, 1)) if abs(vd.z) < 0.95 else Vector((0, 1, 0))
    right = fwd.cross(up0).normalized()
    up = right.cross(fwd).normalized()
    if target is None:
        pts = world_verts()
        xs = [p.dot(right) for p in pts]
        ys = [p.dot(up) for p in pts]
        zs = [p.dot(fwd) for p in pts]
        cx, cy, cz = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2
        target = right * cx + up * cy + fwd * cz
        hw, hh = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
        depth = (max(zs) - min(zs)) / 2
        tanh = 18.0 / camd.lens  # horizontal half-fov tangent (sensor 36)
        aspect = W / H
        tanv = tanh / aspect
        dist = max(hw / tanh, hh / tanv) * margin + depth
    cam.location = Vector(target) + vd * dist
    cam.rotation_euler = fwd.to_track_quat('-Z', 'Y').to_euler()
    # label placement in camera space
    D = 0.02
    hwx = D * 18.0 / camd.lens
    hhy = hwx * H / W
    lab.location = (-0.94 * hwx, -0.90 * hhy, -D)
    lab.rotation_euler = (0, 0, 0)
    lab.scale = (1, 1, 1)
    lab_curve.size = 0.085 * hhy


def render(path, W, H, label):
    scene.render.resolution_x = W
    scene.render.resolution_y = H
    lab_curve.body = label
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    return path


def composite(paths, cols, out_path, W, H):
    rows = math.ceil(len(paths) / cols)
    CW, CH = cols * W, rows * H
    canvas = np.zeros((CH, CW, 4), dtype=np.float32)
    canvas[..., 3] = 1.0
    for i, p in enumerate(paths):
        img = bpy.data.images.load(p)
        px = np.empty(W * H * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(H, W, 4)
        r, c = divmod(i, cols)
        y0 = CH - (r + 1) * H
        canvas[y0:y0 + H, c * W:(c + 1) * W] = px
        bpy.data.images.remove(img)
    oi = bpy.data.images.new('comp', CW, CH, alpha=False)
    oi.pixels.foreach_set(canvas.ravel())
    oi.filepath_raw = out_path
    oi.file_format = 'PNG'
    oi.save()
    print('WROTE', out_path)


def rest_pose():
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


if 'turn' in MODES:
    rest_pose()
    W, H = 640, 480
    paths = []
    views = [('front', 0), ('3/4 front', 40), ('side', 90), ('3/4 back', 140), ('back', 180)]
    for label, ang in views:
        arm.rotation_euler = (0, 0, math.radians(ang))
        place_camera((0, -1, 0.22), W, H)
        paths.append(render(os.path.join(TILES, 'turn_%d.png' % ang), W, H, label))
    arm.rotation_euler = (0, 0, 0)
    place_camera((0.0, -0.02, 1.0), W, H)
    paths.append(render(os.path.join(TILES, 'turn_top.png'), W, H, 'top'))
    composite(paths, 3, os.path.join(WORK, 'preview_turnaround.png'), W, H)

if 'face' in MODES:
    rest_pose()
    W, H = 960, 540
    arm.rotation_euler = (0, 0, 0)
    place_camera((0.35, -1, 0.18), W, H, target=Vector((0, -0.032, 0.029)), dist=0.17)
    render(os.path.join(WORK, 'face_closeup.png'), W, H, 'face')

POSES = [('Idle', 14), ('Walk', 4), ('Run', 3), ('Sniff', 10), ('LookAround', 13), ('Lunge', 7)]
if 'poses' in MODES:
    W, H = 640, 480
    paths = []
    arm.rotation_euler = (0, 0, 0)
    for name, fr in POSES:
        rest_pose()
        arm.animation_data_create()
        arm.animation_data.action = bpy.data.actions[name]
        scene.frame_set(fr)
        place_camera((0.72, -0.66, 0.30), W, H, margin=1.15)
        paths.append(render(os.path.join(TILES, 'pose_%s.png' % name), W, H, '%s  f%d' % (name, fr)))
    composite(paths, 3, os.path.join(WORK, 'preview_poses.png'), W, H)

if 'strip' in MODES:
    W, H = 320, 240
    paths = []
    arm.rotation_euler = (0, 0, 0)
    for name, nfr in (('Walk', 18), ('Run', 10), ('Lunge', 15), ('Sniff', 45)):
        for k in range(6):
            fr = round(k * nfr / 6)
            rest_pose()
            arm.animation_data_create()
            arm.animation_data.action = bpy.data.actions[name]
            scene.frame_set(fr)
            place_camera((1, -0.05, 0.10), W, H, target=Vector((0, 0.028, 0.024)), dist=0.40)
            paths.append(render(os.path.join(TILES, 'strip_%s_%d.png' % (name, k)), W, H, '%s %d' % (name, fr)))
    composite(paths, 6, os.path.join(WORK, 'anim_strips.png'), W, H)
