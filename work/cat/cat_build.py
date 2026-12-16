# Stage 2: eyes, materials, rig, skinning, actions (authored with IK, baked to FK), save + export.
# usage: blender -b work/cat/stage_mesh.blend -P cat_build.py [-- noexport]
import bpy, bmesh, math, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catlib import *
from mathutils import Vector, Matrix, Quaternion, Euler
from mathutils.bvhtree import BVHTree
import cat_anims

ARGS = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
scn = bpy.context.scene
scn.render.fps = 30
body = bpy.data.objects['CatBody']
body.data.name = 'CatBody'
body.data.validate(clean_customdata=False)
D = json.loads(body['design'])
K = body['design_k']; Z0 = body['design_zmin']


def P(x, y, z):
    """design coords -> final coords"""
    return Vector((x, y, (z - Z0))) * K


# ============================================================== eyes
EYE_X, EYE_Z = 0.057, 0.140
EYE_RX, EYE_RZ = 0.0320, 0.0480
dg = bpy.context.evaluated_depsgraph_get()
bvh = BVHTree.FromObject(body, dg)


def cast(o, d):
    hit, n, i, dist = bvh.ray_cast(Vector(o), Vector(d).normalized())
    return hit, n


bm = bmesh.new()
uvl = bm.loops.layers.uv.new('UVMap')
eye_info = {}
NR, NS = 8, 40
for side, sx in (('L', 1), ('R', -1)):
    c0 = P(sx * EYE_X, -0.5, EYE_Z)
    p, n = cast(c0, (0, 1, 0))
    up = (Vector((0, 0, 1)) - n * n.z).normalized()
    rt = up.cross(n).normalized()
    eye_info[side] = (p.copy(), n.copy(), up.copy(), rt.copy())
    rx, rz = EYE_RX * K, EYE_RZ * K

    def vert_at(s, t, inset=0.0):
        q = p + rt * (s * rx) + up * (t * rz)
        h, hn = cast(q + n * 0.05, -n)
        if h is None:
            h, hn = q, n
        rr = min(1.0, s * s + t * t)
        off = 0.0012 + 0.0030 * (1 - rr) - inset
        v = bm.verts.new(h + hn * off)
        return v, (0.5 + 0.5 * s, 0.5 + 0.5 * t)

    center = vert_at(0, 0)
    rings = []
    for j in range(1, NR + 1):
        rr = j / NR
        ring = []
        for i in range(NS):
            a = 2 * math.pi * i / NS
            ring.append(vert_at(rr * math.cos(a), rr * math.sin(a)))
        rings.append(ring)
    skirt = []
    for i in range(NS):
        a = 2 * math.pi * i / NS
        v, uv = vert_at(math.cos(a), math.sin(a), inset=0.004)
        skirt.append((v, (0.5 + 0.5 * math.cos(a) * 0.99, 0.5 + 0.5 * math.sin(a) * 0.99)))

    def face(vs):
        f = bm.faces.new([v for v, _ in vs])
        for loop, (_, uv) in zip(f.loops, vs):
            loop[uvl].uv = uv
        return f
    for i in range(NS):
        i2 = (i + 1) % NS
        face([center, rings[0][i], rings[0][i2]])
        for j in range(NR - 1):
            face([rings[j][i], rings[j + 1][i], rings[j + 1][i2], rings[j][i2]])
        face([rings[-1][i], skirt[i], skirt[i2], rings[-1][i2]])
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
# make sure normals point outward (away from head centre)
hc = P(*D['skull_c'])
for f in bm.faces:
    if (f.calc_center_median() - hc).dot(f.normal) < 0:
        f.normal_flip()
eme = bpy.data.meshes.new('CatEyes')
bm.to_mesh(eme); bm.free()
for poly in eme.polygons:
    poly.use_smooth = True
eyes = link(bpy.data.objects.new('CatEyes', eme))

# ============================================================== eye texture (sRGB painted with numpy)
N = 512
yy, xx = np.mgrid[0:N, 0:N]
s = (xx + 0.5) / N * 2 - 1
t = (yy + 0.5) / N * 2 - 1          # t up (pixel rows bottom-up in Blender)
r = np.sqrt(s * s + t * t)


def srgb(h):
    h = h.lstrip('#'); return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def smooth(e0, e1, x):
    k = np.clip((x - e0) / (e1 - e0), 0, 1); return k * k * (3 - 2 * k)


gold_top, gold_bot, gold_mid = srgb('c98600'), srgb('ffc414'), srgb('eba200')
tt = (t + 1) / 2
col = gold_top[None, None] * (tt[..., None]) + gold_bot[None, None] * (1 - tt[..., None])
col = col * 0.55 + gold_mid[None, None] * 0.45
# radial streaks + darker limbal ring
ang = np.arctan2(t, s)
col *= (1 + 0.06 * np.sin(ang * 23))[..., None]
col *= (1 - 0.40 * smooth(0.78, 0.97, r))[..., None]
rim = srgb('1a0c02')
col = col * (1 - smooth(0.93, 0.985, r))[..., None] + rim[None, None] * smooth(0.93, 0.985, r)[..., None]
# pupil: big round-ish vertical oval (~60% of eye width), soft warm edge
pr = np.sqrt((s / 0.54) ** 2 + ((t + 0.03) / 0.62) ** 2)
pup = srgb('0b0603')
col = col * (1 - 0.35 * smooth(0.80, 0.97, pr) * (1 - smooth(0.97, 1.15, pr)))[..., None]
col = col * smooth(0.95, 1.0, pr)[..., None] + pup[None, None] * (1 - smooth(0.95, 1.0, pr))[..., None]
# catch-lights (eye is 1.5x taller than wide, so circles are ellipses in uv)
for cx, cy, rad, a in ((-0.28, 0.36, 0.30, 1.0), (0.30, -0.42, 0.13, 0.9)):
    d = np.sqrt(((s - cx) / rad) ** 2 + ((t - cy) / (rad * 0.667)) ** 2)
    m = (1 - smooth(0.85, 1.0, d)) * a
    col = col * (1 - m)[..., None] + np.ones(3)[None, None] * m[..., None]
img = bpy.data.images.new('CatEyeTex', N, N, alpha=False)
pix = np.ones((N, N, 4), dtype=np.float32)
pix[..., :3] = np.clip(col, 0, 1)
img.pixels = pix.ravel()
img.file_format = 'PNG'
img.pack()

# ============================================================== materials
def principled(mat):
    mat.use_nodes = True
    nt = mat.node_tree
    for nd in list(nt.nodes):
        nt.nodes.remove(nd)
    out = nt.nodes.new('ShaderNodeOutputMaterial'); out.location = (400, 0)
    bs = nt.nodes.new('ShaderNodeBsdfPrincipled'); bs.location = (0, 0)
    nt.links.new(bs.outputs[0], out.inputs['Surface'])
    return nt, bs, out


jelly = bpy.data.materials.new('CatJelly')
nt, bs, out = principled(jelly)
bs.inputs['Base Color'].default_value = (0.86, 0.75, 0.63, 1)   # transmission tint (darkness comes from the volume)
bs.inputs['Roughness'].default_value = 0.08
bs.inputs['IOR'].default_value = 1.40
bs.inputs['Transmission Weight'].default_value = 1.0
bs.inputs['Coat Weight'].default_value = 1.0
bs.inputs['Coat Roughness'].default_value = 0.03
bs.inputs['Coat IOR'].default_value = 1.5
bs.inputs['Specular IOR Level'].default_value = 0.5
# subtle surface-normal wobble so highlights look like soft gummy, not CAD
va = nt.nodes.new('ShaderNodeVolumeAbsorption'); va.location = (0, -420)
va.inputs['Color'].default_value = (0.82, 0.67, 0.26, 1)       # amber-brown passes, blue dies first
va.inputs['Density'].default_value = 240.0
vs = nt.nodes.new('ShaderNodeVolumeScatter'); vs.location = (0, -580)
vs.inputs['Color'].default_value = (0.5, 0.3, 0.12, 1)
vs.inputs['Density'].default_value = 0.6
vs.inputs['Anisotropy'].default_value = 0.5
addv = nt.nodes.new('ShaderNodeAddShader'); addv.location = (220, -480)
nt.links.new(va.outputs[0], addv.inputs[0]); nt.links.new(vs.outputs[0], addv.inputs[1])
nt.links.new(addv.outputs[0], out.inputs['Volume'])
jelly.diffuse_color = (0.03, 0.02, 0.015, 1)
jelly.roughness = 0.1
# EEVEE settings (story renders may use EEVEE)
try:
    jelly.surface_render_method = 'BLENDED'
    jelly.use_transparency_overlap = True
except Exception:
    pass

eyem = bpy.data.materials.new('CatEye')
nt, bs, out = principled(eyem)
tex = nt.nodes.new('ShaderNodeTexImage'); tex.location = (-400, 0); tex.image = img
nt.links.new(tex.outputs['Color'], bs.inputs['Base Color'])
nt.links.new(tex.outputs['Color'], bs.inputs['Emission Color'])
bs.inputs['Emission Strength'].default_value = 0.15
bs.inputs['Roughness'].default_value = 0.18
bs.inputs['Coat Weight'].default_value = 1.0
bs.inputs['Coat Roughness'].default_value = 0.02
eyem.diffuse_color = (0.95, 0.72, 0.05, 1)

body.data.materials.clear(); body.data.materials.append(jelly)
eyes.data.materials.clear(); eyes.data.materials.append(eyem)

# ============================================================== armature
ad = bpy.data.armatures.new('CatRig')
rig = link(bpy.data.objects.new('CatRig', ad))
ad.display_type = 'STICK'
bpy.context.view_layer.objects.active = rig
rig.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
eb = ad.edit_bones


def bone(name, h, t, parent=None, deform=True, roll=0.0):
    b = eb.new(name)
    b.head = h; b.tail = t; b.roll = roll
    b.use_deform = deform
    if parent:
        b.parent = eb[parent]
        b.use_connect = False
    return b


bone('root', P(0, 0, Z0), P(0, 0.06, Z0), deform=False)
bone('hips', P(0, 0.055, 0.095), P(0, 0.120, 0.108), 'root')
bone('spine', P(0, 0.055, 0.095), P(0, -0.020, 0.097), 'hips')
bone('chest', P(0, -0.020, 0.097), P(0, -0.072, 0.102), 'spine')
bone('neck', P(0, -0.072, 0.102), P(0, -0.092, 0.122), 'chest')
bone('head', P(0, -0.095, 0.122), P(0, -0.100, 0.250), 'neck')
for sd, sx in (('L', 1), ('R', -1)):
    bone('ear_' + sd, P(sx * 0.068, -0.116, 0.222), P(sx * 0.089, -0.120, 0.288), 'head')
    p, n, up, rt = eye_info[sd]
    b = bone('eye_' + sd, p, p + n * 0.02, 'head')
    b.align_roll(up)
    # front leg: shoulder -> elbow (slightly back) -> wrist ; paw forward
    fx = sx * 0.059
    bone('upperarm_' + sd, P(fx, -0.082, 0.074), P(fx, -0.078, 0.044), 'chest')
    bone('forearm_' + sd, P(fx, -0.078, 0.044), P(fx, -0.088, 0.019), 'upperarm_' + sd)
    bone('fpaw_' + sd, P(fx, -0.088, 0.019), P(fx, -0.120, 0.015), 'forearm_' + sd)
    bone('ik_fpaw_' + sd, P(fx, -0.088, 0.019), P(fx, -0.120, 0.015), 'root', deform=False)
    bx = sx * 0.075
    bone('thigh_' + sd, P(bx, 0.086, 0.074), P(bx, 0.080, 0.044), 'hips')
    bone('shin_' + sd, P(bx, 0.080, 0.044), P(bx, 0.088, 0.019), 'thigh_' + sd)
    bone('bpaw_' + sd, P(bx, 0.088, 0.019), P(bx, 0.056, 0.015), 'shin_' + sd)
    bone('ik_bpaw_' + sd, P(bx, 0.088, 0.019), P(bx, 0.056, 0.015), 'root', deform=False)
# tail chain along the design spline
import cat_mesh_util as cmu
tpts = cmu.resample(D['tail_pts'] + [D['bulb_c']], 7)
prev = 'hips'
for i in range(6):
    nm = 'tail%d' % (i + 1)
    bone(nm, P(*tpts[i]), P(*tpts[i + 1]), prev)
    prev = nm
# tail tip bone covers bulb: extend last bone through the bulb
eb['tail6'].tail = P(*tpts[6]) + (P(*tpts[6]) - P(*tpts[5])).normalized() * D['bulb_r'] * K * 0.8
bpy.ops.object.mode_set(mode='OBJECT')

# ============================================================== skinning
for b in ad.bones:
    if b.name.startswith('eye_'):
        b.use_deform = False
for o in scn.objects:
    o.select_set(False)
body.select_set(True); rig.select_set(True)
bpy.context.view_layer.objects.active = rig
with bpy.context.temp_override(active_object=rig, object=rig, selected_objects=[body, rig],
                               selected_editable_objects=[body, rig]):
    bpy.ops.object.parent_set(type='ARMATURE_AUTO')
for b in ad.bones:
    if b.name.startswith('eye_'):
        b.use_deform = True


# ---- weight clean-up: rigid head, no leg/tail influence on head, max 4 influences
def smoothstep(e0, e1, x):
    k = min(1.0, max(0.0, (x - e0) / (e1 - e0))); return k * k * (3 - 2 * k)


vgs = body.vertex_groups
names = [g.name for g in vgs]
gi = {n: i for i, n in enumerate(names)}
mesh = body.data
nv = len(mesh.vertices)
W = np.zeros((nv, len(names)))
for v in mesh.vertices:
    for g in v.groups:
        W[v.index, g.group] = g.weight
co = np.array([v.co[:] for v in mesh.vertices])
E = np.array([e.vertices[:] for e in mesh.edges])
skc = np.array(P(*D['skull_c'])); skr = np.array(D['skull_r']) * K
ell = np.sqrt((((co - skc) / skr) ** 2).sum(1))


def sstep(e0, e1, x):
    k = np.clip((x - e0) / (e1 - e0), 0, 1); return k * k * (3 - 2 * k)


LEGS = ('upperarm_', 'forearm_', 'fpaw_', 'thigh_', 'shin_', 'bpaw_')
legcols = [gi[n] for n in names if n.startswith(LEGS)]
tailcols = [gi[n] for n in names if n.startswith('tail')]
z_legtop = (0.074 - Z0) * K
zc0, zc1 = (0.080 - Z0) * K, (0.118 - Z0) * K
head_a = sstep(zc0, zc1, co[:, 2]) * (1 - sstep(0.98, 1.07, ell))


def rules(W):
    W = W.copy()
    # legs only influence the lower body / legs
    W[:, legcols] *= (1 - sstep(0.040, 0.072, co[:, 2]))[:, None]
    for n in names:
        if n.startswith(LEGS):
            sd = 1 if n.endswith('_L') else -1
            ax = (sd * 0.059 * K, -0.084 * K) if n.startswith(('upperarm', 'forearm', 'fpaw')) else (sd * 0.075 * K, 0.087 * K)
            dxy = np.sqrt((co[:, 0] - ax[0]) ** 2 + (co[:, 1] - ax[1]) ** 2)
            W[:, gi[n]] *= 1 - sstep(0.028, 0.048, dxy) * sstep(0.032, 0.045, co[:, 2])
    # no tail weights in front half
    W[:, tailcols] *= sstep(0.0, 0.04, co[:, 1])[:, None]
    # rigid head
    W *= (1 - head_a)[:, None]
    W[:, gi['head']] += head_a
    s = W.sum(1, keepdims=True); s[s == 0] = 1
    return W / s


W = rules(W)
deg = np.zeros(nv); np.add.at(deg, E[:, 0], 1); np.add.at(deg, E[:, 1], 1)
for it in range(10):
    acc = np.zeros_like(W)
    np.add.at(acc, E[:, 0], W[E[:, 1]]); np.add.at(acc, E[:, 1], W[E[:, 0]])
    W = 0.5 * W + 0.5 * acc / np.maximum(deg, 1)[:, None]
    W = rules(W)
# limit to 4 influences
idx = np.argsort(-W, axis=1)[:, 4:]
np.put_along_axis(W, idx, 0.0, axis=1)
W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
for g in vgs:
    g.remove(list(range(nv)))
for j, n in enumerate(names):
    col = W[:, j]
    for vi in np.nonzero(col > 1e-4)[0]:
        vgs[n].add([int(vi)], float(col[vi]), 'REPLACE')
# eyes: rigid to eye bones
eyes.parent = rig
am = eyes.modifiers.new('Armature', 'ARMATURE'); am.object = rig
gL = eyes.vertex_groups.new(name='eye_L'); gR = eyes.vertex_groups.new(name='eye_R')
for v in eme.vertices:
    (gL if v.co.x > 0 else gR).add([v.index], 1.0, 'REPLACE')
missing = [b.name for b in ad.bones if b.use_deform and b.name not in body.vertex_groups and not b.name.startswith('eye_')]
print('bones without body weights:', missing)

# ============================================================== IK authoring rig
pbs = rig.pose.bones
for sd in ('L', 'R'):
    for low, paw, ik in (('forearm_', 'fpaw_', 'ik_fpaw_'), ('shin_', 'bpaw_', 'ik_bpaw_')):
        c = pbs[low + sd].constraints.new('IK')
        c.target = rig; c.subtarget = ik + sd; c.chain_count = 2; c.use_tail = True
        c = pbs[paw + sd].constraints.new('COPY_ROTATION')
        c.target = rig; c.subtarget = ik + sd
for nm in ('upperarm_', 'forearm_'):
    for sd in ('L', 'R'):
        pbs[nm + sd].ik_stretch = 0.12
for sd in ('L', 'R'):
    ad.bones['fpaw_' + sd].inherit_scale = 'NONE'   # authoring only: stretched legs keep round paws
for pb in pbs:
    pb.rotation_mode = 'QUATERNION'

# ============================================================== actions
deform = [pb for pb in pbs if not pb.name.startswith('ik_')]
rest = {b.name: b.matrix_local.to_3x3() for b in ad.bones}


restdir = {b.name: (b.tail_local - b.head_local).normalized() for b in ad.bones}
IKMAP = {'fL': ('forearm_L', 'fpaw_L'), 'fR': ('forearm_R', 'fpaw_R'),
         'bL': ('shin_L', 'bpaw_L'), 'bR': ('shin_R', 'bpaw_R')}


def apply_pose(pose):
    for pb in pbs:
        pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
    ikw = pose.get('_ik', {})
    st = min(1.0, max(0.0, ikw.get('st', 0.12)))     # front-leg IK stretch (Sit needs long front legs)
    for nm in ('upperarm_L', 'forearm_L', 'upperarm_R', 'forearm_R'):
        pbs[nm].ik_stretch = st
    for k, (low, paw) in IKMAP.items():
        w = min(1.0, max(0.0, ikw.get(k, 1.0)))
        for c in pbs[low].constraints:
            c.influence = w
        for c in pbs[paw].constraints:
            c.influence = w
    for name, ch in pose.items():
        if name == '_ik':
            continue
        pb = pbs[name]
        R = rest[name]; Ri = R.inverted()
        if 'r' in ch or 'sw' in ch:
            p, rl, y = [math.radians(a) for a in ch.get('r', (0, 0, 0))]
            Q = Euler((p, rl, y), 'XYZ').to_matrix()
            if ch.get('sw', 0):
                ax = restdir[name].cross(Vector((1, 0, 0)))
                if ax.length > 1e-4:
                    Q = Matrix.Rotation(math.radians(ch['sw']), 3, ax.normalized()) @ Q
            pb.rotation_quaternion = (Ri @ Q @ R).to_quaternion()
        if 'l' in ch:
            pb.location = Ri @ Vector(ch['l'])
        if 's' in ch:
            S = Matrix.Diagonal(Vector(ch['s']))
            M = Ri @ S @ R
            pb.scale = (abs(M[0][0]), abs(M[1][1]), abs(M[2][2]))


def bake(name, posefn, f0, f1):
    rig.animation_data_create()
    rig.animation_data.action = None
    frames = list(range(f0, f1 + 1))
    data = []
    for f in frames:
        apply_pose(posefn(f))
        bpy.context.view_layer.update()
        mats = {}
        for pb in deform:
            # basis assuming FULL inheritance (what glTF / the final rig use)
            b = pb.bone
            if b.parent:
                off = b.parent.matrix_local.inverted() @ b.matrix_local
                mats[pb.name] = (pb.parent.matrix @ off).inverted() @ pb.matrix
            else:
                mats[pb.name] = b.matrix_local.inverted() @ pb.matrix
        data.append(mats)
    old = bpy.data.actions.get(name)
    if old:
        bpy.data.actions.remove(old)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    rig.animation_data.action = act
    prevq = {}
    for f, mats in zip(frames, data):
        for pb in deform:
            loc, q, sc = mats[pb.name].decompose()
            if pb.name in prevq and prevq[pb.name].dot(q) < 0:
                q = -q
            prevq[pb.name] = q
            pb.location = loc; pb.rotation_quaternion = q; pb.scale = sc
            pb.keyframe_insert('location', frame=f, group=pb.name)
            pb.keyframe_insert('rotation_quaternion', frame=f, group=pb.name)
            pb.keyframe_insert('scale', frame=f, group=pb.name)
    act.use_frame_range = True
    act.frame_start = f0; act.frame_end = f1
    act.use_cyclic = name in ('Idle', 'Walk', 'Run')
    rig.animation_data.action = None
    return act


acts = []
for name, (fn, f0, f1) in cat_anims.ACTIONS.items():
    acts.append(bake(name, fn, f0, f1))
    print('baked', name, f0, f1)

# remove authoring helpers
for pb in pbs:
    for c in list(pb.constraints):
        pb.constraints.remove(c)
    pb.ik_stretch = 0.0
for b in ad.bones:
    b.inherit_scale = 'FULL'
bpy.context.view_layer.objects.active = rig
bpy.ops.object.mode_set(mode='EDIT')
for b in list(ad.edit_bones):
    if b.name.startswith('ik_'):
        ad.edit_bones.remove(b)
bpy.ops.object.mode_set(mode='OBJECT')
for pb in rig.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
# strip fcurves of removed ik bones (none were keyed, but be safe)
rig.animation_data.action = bpy.data.actions['Idle']
scn.frame_start = 0; scn.frame_end = 60; scn.frame_set(0)

print('BONES', len(ad.bones), [b.name for b in ad.bones])
tris = sum(len(p.vertices) - 2 for o in (body, eyes) for p in o.data.polygons)
print('TRIS', tris, 'body', sum(len(p.vertices) - 2 for p in body.data.polygons))

# ============================================================== save
for o in list(scn.objects):
    if o not in (body, eyes, rig):
        bpy.data.objects.remove(o)
body.parent = rig
coll = bpy.data.collections.new('Cat')
scn.collection.children.link(coll)
for o in (rig, body, eyes):
    for c in o.users_collection:
        c.objects.unlink(o)
    coll.objects.link(o)
for k in ('design', 'design_k', 'design_zmin'):
    if k in body:
        del body[k]
bpy.ops.file.pack_all()
blend_path = os.path.join(ROOT, 'assets', 'cat.blend')
os.makedirs(os.path.dirname(blend_path), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=blend_path, compress=True)
print('SAVED', blend_path)
