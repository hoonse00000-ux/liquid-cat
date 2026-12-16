# Render one story shot from work/story/story.blend.
# blender -b --factory-startup work/story/story.blend -P work/story/shot.py -- <shot 1..6|top> <out.png|out.jpg> [samples] [percent] [save_blend]
import bpy, sys, os, math, time
from mathutils import Vector, Euler

argv = sys.argv[sys.argv.index('--') + 1:]
SHOT = argv[0]
OUT = argv[1]
SAMPLES = int(argv[2]) if len(argv) > 2 else 48
PCT = int(argv[3]) if len(argv) > 3 else 50
SAVE_BLEND = argv[4] if len(argv) > 4 else ''

sc = bpy.context.scene
D = bpy.data
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from shots import SHOTS, GLOBAL  # per-shot configuration lives in shots.py

# ---------------- device ----------------
prefs = bpy.context.preferences.addons['cycles'].preferences
prefs.compute_device_type = 'OPTIX'
prefs.get_devices()
for d in prefs.devices:
    d.use = (d.type == 'OPTIX')
sc.render.engine = 'CYCLES'
sc.cycles.device = 'GPU'
sc.cycles.samples = SAMPLES
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, PCT


def face_rot(dx, dy):
    """Z rotation so a character authored facing -Y faces direction (dx, dy)."""
    return math.atan2(dx, -dy)


def bake_pose(rig, action_name, frame):
    """Evaluate an action at a frame and freeze the result as a static pose (so each rig can use its own frame)."""
    act = D.actions[action_name]
    ad = rig.animation_data or rig.animation_data_create()
    ad.action = act
    if hasattr(ad, 'action_slot') and len(act.slots):
        ad.action_slot = act.slots[0]
    sc.frame_set(int(frame))
    vals = {pb.name: (pb.location.copy(), pb.rotation_quaternion.copy(), pb.rotation_euler.copy(), pb.scale.copy()) for pb in rig.pose.bones}
    ad.action = None
    for pb in rig.pose.bones:
        l, q, e, s = vals[pb.name]
        pb.location, pb.rotation_quaternion, pb.rotation_euler, pb.scale = l, q, e, s


def place(rig_name, cfg, prefix):
    rig = D.objects[rig_name]
    if cfg is None:
        rig.hide_render = True
        for c in rig.children:
            c.hide_render = True
        return
    bake_pose(rig, prefix + cfg['action'], cfg['frame'])
    x, y = cfg['pos']
    rig.location = (x, y, cfg.get('z', 0.0))
    if 'face_to' in cfg:
        tx, ty = cfg['face_to']
        rz = face_rot(tx - x, ty - y) + math.radians(cfg.get('rot_off', 0.0))
    else:
        rz = math.radians(cfg.get('rot', 0.0))
    rig.rotation_euler = (math.radians(cfg.get('tilt_x', 0.0)), 0.0, rz)
    s = cfg.get('scale', 1.0)
    rig.scale = (s, s, s)
    return rig


cfg = SHOTS[SHOT]
g = dict(GLOBAL); g.update(cfg.get('global', {}))

# ---------------- light / look overrides ----------------
vs = sc.view_settings
vs.view_transform = g['view']; vs.look = g['look']; vs.exposure = g['exposure']
if 'sun' in g:
    el, az = math.radians(g['sun'][0]), math.radians(g['sun'][1])
    Dv = Vector((-math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), -math.sin(el)))
    D.objects['Sun'].rotation_euler = Dv.to_track_quat('-Z', 'Y').to_euler()
    D.objects['Sun'].data.energy = g['sun'][2]
if 'suncol' in g: D.objects['Sun'].data.color = g['suncol']
if 'world' in g: sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = g['world']
for ln in ('FillCeiling', 'WindowGlow', 'BounceFill'):
    if ln in g: D.objects[ln].data.energy = g[ln]

# ---------------- characters ----------------
cat = place('CatRig', cfg.get('cat'), 'Cat_')
mouse = place('MouseRig', cfg.get('mouse'), 'Mouse_')
if cat is not None:
    s = cfg['cat'].get('scale', 1.0)
    # keep the jelly equally dark when scaled (volume density is in world units)
    jm = D.materials['CatJelly']
    for n in jm.node_tree.nodes:
        if n.type == 'VOLUME_ABSORPTION':
            n.inputs['Density'].default_value = 240.0 / s * cfg['cat'].get('density_mul', 1.0)
        if n.type == 'VOLUME_SCATTER':
            n.inputs['Density'].default_value = 0.6 / s

# extra lights (rim/kickers), list of dicts
for i, L in enumerate(cfg.get('lights', [])):
    ld = D.lights.new('XL%d' % i, L.get('type', 'AREA'))
    ld.energy = L['energy']; ld.color = L.get('color', (1.0, 0.6, 0.3))
    if ld.type == 'AREA':
        ld.size = L.get('size', 0.3)
    if ld.type == 'SPOT':
        ld.spot_size = math.radians(L.get('spot', 30)); ld.spot_blend = L.get('blend', 0.5)
    if ld.type in ('POINT', 'SPOT'):
        ld.shadow_soft_size = L.get('radius', 0.05)
    lo = D.objects.new('XL%d' % i, ld); sc.collection.objects.link(lo)
    lo.location = L['pos']
    tgt = Vector(L['target']) - Vector(L['pos'])
    lo.rotation_euler = tgt.to_track_quat('-Z', 'Y').to_euler()
    lo.visible_camera = False
    if L.get('no_specular'):
        lo.visible_glossy = False

# ---------------- effects (shot 5 anomaly) ----------------
if 'fx' in cfg:
    import fx
    fx.build(cfg['fx'], sc)

# ---------------- camera ----------------
cc = cfg['cam']
cd = D.cameras.new('StoryCam%s' % SHOT)
cd.lens = cc['lens']; cd.sensor_width = 36.0; cd.clip_start = cc.get('clip', 0.003); cd.clip_end = 30
co = D.objects.new('StoryCam%s' % SHOT, cd); sc.collection.objects.link(co)
co.location = cc['pos']
fwd = Vector(cc['target']) - Vector(cc['pos'])
co.rotation_euler = fwd.to_track_quat('-Z', 'Y').to_euler()
if cc.get('roll'):
    co.rotation_euler.rotate_axis('Z', math.radians(cc['roll']))
if 'shift' in cc:
    cd.shift_x, cd.shift_y = cc['shift']
if cc.get('fstop'):
    cd.dof.use_dof = True
    cd.dof.aperture_fstop = cc['fstop']
    fp = Vector(cc.get('focus', cc['target']))
    cd.dof.focus_distance = (fp - Vector(cc['pos'])).length
sc.camera = co

if SHOT == 'top':
    cd.type = 'ORTHO'; cd.ortho_scale = cc.get('ortho', 5.6); cd.dof.use_dof = False
    D.objects['Ceiling'].hide_render = True

# ---------------- compositor: gentle bloom + vignette + grade ----------------
sc.use_nodes = True
nt = sc.node_tree
nt.nodes.clear()
rl = nt.nodes.new('CompositorNodeRLayers')
comp = nt.nodes.new('CompositorNodeComposite')
last = rl.outputs['Image']
if g.get('sat', 1.0) != 1.0:
    hs = nt.nodes.new('CompositorNodeHueSat')
    hs.inputs['Saturation'].default_value = g['sat']
    nt.links.new(last, hs.inputs['Image']); last = hs.outputs['Image']
gl = nt.nodes.new('CompositorNodeGlare')
gl.glare_type = g.get('glare', 'BLOOM')
gl.quality = 'HIGH'
for nm, val in (('Threshold', g.get('glare_threshold', 1.0)), ('Strength', g.get('glare_strength', 0.25)),
                ('Size', g.get('glare_size', 0.7)), ('Saturation', 1.0)):
    if nm in gl.inputs:
        gl.inputs[nm].default_value = val
nt.links.new(last, gl.inputs['Image']); last = gl.outputs['Image']
# vignette: blurred ellipse mask multiplied over the image
W = int(1920 * PCT / 100)
em = nt.nodes.new('CompositorNodeEllipseMask')
em.mask_type = 'ADD'
em.inputs['Value'].default_value = 1.0
em.inputs['Size'].default_value = (0.95, 0.95)
bl = nt.nodes.new('CompositorNodeBlur'); bl.filter_type = 'FAST_GAUSS'
bl.inputs['Size'].default_value = (0.18 * W, 0.18 * W)
nt.links.new(em.outputs['Mask'], bl.inputs['Image'])
mr = nt.nodes.new('CompositorNodeMapRange')
mr.inputs['To Min'].default_value = 1.0 - g.get('vignette', 0.28)
mr.inputs['To Max'].default_value = 1.0
nt.links.new(bl.outputs['Image'], mr.inputs['Value'])
mul = nt.nodes.new('CompositorNodeMixRGB'); mul.blend_type = 'MULTIPLY'; mul.inputs['Fac'].default_value = 1.0
nt.links.new(last, mul.inputs[1]); nt.links.new(mr.outputs['Value'], mul.inputs[2]); last = mul.outputs['Image']
nt.links.new(last, comp.inputs['Image'])

if SAVE_BLEND:
    bpy.ops.wm.save_as_mainfile(filepath=SAVE_BLEND, compress=True)

t = time.time()
bpy.ops.render.render()
print('RENDER %s %.1fs' % (SHOT, time.time() - t))
img = D.images['Render Result']
if OUT.lower().endswith('.jpg'):
    sc.render.image_settings.file_format = 'JPEG'
    sc.render.image_settings.quality = g.get('jpeg_q', 88)
    sc.render.image_settings.color_mode = 'RGB'
else:
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
img.save_render(OUT, scene=sc)
print('SAVED', OUT)
# optional look variants from the same render: env LOOKS='[["AgX","AgX - Punchy",-0.5], ...]'
import json
for i, (vt, lk, ex) in enumerate(json.loads(os.environ.get('LOOKS', '[]'))):
    vs.view_transform = vt; vs.look = lk; vs.exposure = ex
    p = OUT[:-4] + '_v%d' % i + OUT[-4:]
    img.save_render(p, scene=sc)
    print('SAVED', p, vt, lk, ex)
