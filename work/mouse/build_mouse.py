# Build the mouse character: mesh, rig, weights, actions; save .blend and export .glb
# usage: blender -b --factory-startup --python-exit-code 1 -P build_mouse.py -- <project_root>
import bpy, bmesh, math, json, os, sys, time
from mathutils import Vector, Matrix, Quaternion, Euler
from mathutils.bvhtree import BVHTree

T0 = time.time()
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
ROOT = argv[0]
WORK = os.path.join(ROOT, 'work', 'mouse')
BLEND = os.path.join(ROOT, 'assets', 'mouse.blend')
GLB = os.path.join(ROOT, 'game', 'mouse.glb')
os.makedirs(WORK, exist_ok=True)
os.makedirs(os.path.dirname(BLEND), exist_ok=True)
os.makedirs(os.path.dirname(GLB), exist_ok=True)
FPS = 30

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.fps = FPS
scene.render.fps_base = 1.0
COLL = bpy.data.collections.new('Mouse')
scene.collection.children.link(COLL)

TAU = 2 * math.pi


def clamp(x, a, b):
    return a if x < a else (b if x > b else x)


def ss(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def sn(x):
    return math.sin(TAU * x)


def cs(x):
    return math.cos(TAU * x)


def bump(t, a, b):
    if t <= a or t >= b:
        return 0.0
    return math.sin(math.pi * (t - a) / (b - a)) ** 2


def dist_seg(p, a, b):
    ab = b - a
    L2 = ab.length_squared
    u = 0.0 if L2 == 0 else clamp((p - a).dot(ab) / L2, 0.0, 1.0)
    return (p - (a + ab * u)).length


def pchip(keys, x):
    """monotone cubic interpolation through (x, y) keys"""
    xs = [k[0] for k in keys]
    ys = [k[1] for k in keys]
    n = len(xs)
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    h = [xs[i + 1] - xs[i] for i in range(n - 1)]
    d = [(ys[i + 1] - ys[i]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    m[0] = d[0] if n > 1 else 0.0
    m[-1] = d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1 = 2 * h[i] + h[i - 1]
            w2 = h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    # flat ends for nicer holds
    m[0] = 0.0
    m[-1] = 0.0
    for i in range(n - 1):
        if xs[i] <= x <= xs[i + 1]:
            t = (x - xs[i]) / h[i]
            t2, t3 = t * t, t * t * t
            return ((2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h[i] * m[i]
                    + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h[i] * m[i + 1])
    return ys[-1]


# ------------------------------------------------------------------ materials
def hex_lin(h):
    h = h.lstrip('#')
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


def make_mat(name, hexcol, rough, sss=0.0, sss_rad=(1.0, 0.45, 0.3), sss_scale=0.002,
             emit=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    col = hex_lin(hexcol)
    b.inputs['Base Color'].default_value = (*col, 1.0)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Specular IOR Level'].default_value = spec
    b.inputs['Subsurface Weight'].default_value = sss
    b.inputs['Subsurface Radius'].default_value = sss_rad
    b.inputs['Subsurface Scale'].default_value = sss_scale
    if emit > 0:
        b.inputs['Emission Color'].default_value = (*col, 1.0)
        b.inputs['Emission Strength'].default_value = emit
    m.diffuse_color = (*col, 1.0)
    m.roughness = rough
    return m


MAT_SKIN = make_mat('MouseSkin', '#7a6a62', 0.40, sss=0.10, sss_rad=(1.0, 0.55, 0.4))
MAT_PINK = make_mat('MousePink', '#e98f9b', 0.36, sss=0.30, sss_rad=(1.0, 0.3, 0.25))
MAT_EYE = make_mat('MouseEye', '#060505', 0.06)
MAT_WHITE = make_mat('MouseWhite', '#f7f2e8', 0.28, emit=0.12)

# ------------------------------------------------------------------ geometry helpers
PARTS = []


def bm_to_part(name, bm, mat, obj, wrule, sparam=None):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.verts.index_update()
    bm.verts.ensure_lookup_table()
    verts = [v.co.copy() for v in bm.verts]
    faces = [tuple(v.index for v in f.verts) for f in bm.faces]
    PARTS.append(dict(name=name, verts=verts, faces=faces, mat=mat, obj=obj, wrule=wrule,
                      sparam=sparam))
    bm.free()


def frame(fwd, up_hint=(0, 0, 1)):
    f = Vector(fwd).normalized()
    r = f.cross(Vector(up_hint)).normalized()
    u = r.cross(f).normalized()
    return Matrix((r, f, u)).transposed()  # columns: right, forward, up


def ellipsoid(center, radii, M=None, u=16, v=8, power=None, pole='Z'):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
    M = M if M is not None else Matrix.Identity(3)
    for vert in bm.verts:
        c = vert.co.copy()
        if pole == 'Y':
            c = Vector((c.x, c.z, c.y))
        if power is not None:
            c = Vector([math.copysign(abs(a) ** power, a) for a in c])
        vert.co = Vector(center) + M @ Vector((c.x * radii[0], c.y * radii[1], c.z * radii[2]))
    return bm


def tube(pts, radii, sides=8, cap0=True, cap1=True):
    """tube along polyline with rounded caps; returns bm and per-vertex param (0..1 along)"""
    bm = bmesh.new()
    n = len(pts)
    params = []
    tang = []
    for i in range(n):
        if i == 0:
            t = pts[1] - pts[0]
        elif i == n - 1:
            t = pts[-1] - pts[-2]
        else:
            t = pts[i + 1] - pts[i - 1]
        tang.append(t.normalized())
    ref = Vector((0, 0, 1)) if abs(tang[0].z) < 0.9 else Vector((1, 0, 0))
    nrm = (ref - tang[0] * ref.dot(tang[0])).normalized()
    rings = []
    for i in range(n):
        t = tang[i]
        nrm = (nrm - t * nrm.dot(t)).normalized()
        b = t.cross(nrm)
        ring = []
        for k in range(sides):
            a = TAU * k / sides
            ring.append(bm.verts.new(pts[i] + (nrm * math.cos(a) + b * math.sin(a)) * radii[i]))
            params.append(i / (n - 1))
        rings.append((ring, nrm.copy(), b.copy()))
    for i in range(n - 1):
        r0, r1 = rings[i][0], rings[i + 1][0]
        for k in range(sides):
            k2 = (k + 1) % sides
            bm.faces.new((r0[k], r0[k2], r1[k2], r1[k]))

    def mkring(c, nr, bb, rad):
        out = []
        for k in range(sides):
            a = TAU * k / sides
            out.append(bm.verts.new(c + (nr * math.cos(a) + bb * math.sin(a)) * rad))
        return out

    if cap1:
        ring, nr, bb = rings[-1]
        t = tang[-1]
        r = radii[-1]
        mid = mkring(pts[-1] + t * r * 0.55, nr, bb, r * 0.82)
        params += [1.0] * sides
        pole = bm.verts.new(pts[-1] + t * r * 0.95)
        params.append(1.0)
        for k in range(sides):
            k2 = (k + 1) % sides
            bm.faces.new((ring[k], ring[k2], mid[k2], mid[k]))
            bm.faces.new((mid[k], mid[k2], pole))
    if cap0:
        ring, nr, bb = rings[0]
        t = tang[0]
        r = radii[0]
        mid = mkring(pts[0] - t * r * 0.55, nr, bb, r * 0.82)
        params += [0.0] * sides
        pole = bm.verts.new(pts[0] - t * r * 0.95)
        params.append(0.0)
        for k in range(sides):
            k2 = (k + 1) % sides
            bm.faces.new((mid[k], mid[k2], ring[k2], ring[k]))
            bm.faces.new((pole, mid[k2], mid[k]))
    return bm, params


# ------------------------------------------------------------------ design (coords: faces -Y, Z up)
K_MB = 0.57478
BLOB = [
    # center, surface radii (x, y, z)
    ((0.0, 0.0180, 0.0238), (0.0208, 0.0232, 0.0200)),     # rump
    ((0.0, -0.0005, 0.0215), (0.0172, 0.0188, 0.0170)),    # chest / belly
    ((0.0, -0.0225, 0.0322), (0.0195, 0.0178, 0.0178)),    # head (big, chibi)
    ((0.0, -0.0395, 0.0255), (0.0088, 0.0115, 0.0080)),    # snout
    ((0.0098, -0.0335, 0.0235), (0.0074, 0.0072, 0.0068)),   # cheek L
    ((-0.0098, -0.0335, 0.0235), (0.0074, 0.0072, 0.0068)),  # cheek R
    ((0.0105, -0.0165, 0.0095), (0.0043, 0.0046, 0.0068)),   # front leg L
    ((-0.0105, -0.0165, 0.0095), (0.0043, 0.0046, 0.0068)),  # front leg R
    ((0.0128, 0.0200, 0.0105), (0.0068, 0.0088, 0.0070)),    # haunch L
    ((-0.0128, 0.0200, 0.0105), (0.0068, 0.0088, 0.0070)),   # haunch R
]


def tail_curve(s):
    y = 0.0355 + 0.0880 * s
    z = 0.0125 - 0.0075 * math.sin(math.pi * s) + 0.0200 * s ** 3.5
    return Vector((0.0, y, z))


# arc-length table for the tail
_TS = [i / 400 for i in range(401)]
_TP = [tail_curve(s) for s in _TS]
_TL = [0.0]
for i in range(1, len(_TP)):
    _TL.append(_TL[-1] + (_TP[i] - _TP[i - 1]).length)
TAIL_LEN = _TL[-1]


def tail_at_frac(f):
    target = f * TAIL_LEN
    for i in range(1, len(_TL)):
        if _TL[i] >= target:
            a = (target - _TL[i - 1]) / max(1e-9, _TL[i] - _TL[i - 1])
            return _TP[i - 1].lerp(_TP[i], a)
    return _TP[-1].copy()


TAIL_JOINTS = [0.05, 0.24, 0.43, 0.61, 0.79, 1.0]

BONES = {}  # name: (head, tail, parent)


def bone(name, h, t, parent):
    BONES[name] = (Vector(h), Vector(t), parent)


def bone_lr(name, h, t, parent):
    bone(name + '.L', h, t, parent + '.L' if parent and parent.endswith('_') else parent)
    hr = (-h[0], h[1], h[2])
    tr = (-t[0], t[1], t[2])
    BONES[name + '.R'] = (Vector(hr), Vector(tr), parent)


bone('root', (0, 0, 0), (0, -0.02, 0), None)
bone('body', (0, 0.002, 0.024), (0, 0.002, 0.036), 'root')
bone('hips', (0, 0.002, 0.024), (0, 0.034, 0.020), 'body')
bone('spine', (0, 0.002, 0.024), (0, -0.013, 0.027), 'body')
bone('head', (0, -0.013, 0.027), (0, -0.040, 0.028), 'spine')
bone('nose', (0, -0.040, 0.026), (0, -0.053, 0.026), 'head')
for s, sfx in ((1, '.L'), (-1, '.R')):
    bone('whisker' + sfx, (s * 0.0055, -0.0455, 0.0230), (s * 0.016, -0.043, 0.0230), 'nose')
    bone('ear' + sfx, (s * 0.0110, -0.0180, 0.0410), (s * 0.0168, -0.0170, 0.0585), 'head')
for s, sfx in ((1, '.L'), (-1, '.R')):
    bone('leg_f' + sfx, (s * 0.0105, -0.0150, 0.0145), (s * 0.0112, -0.0205, 0.0035), 'spine')
    bone('paw_f' + sfx, (s * 0.0112, -0.0205, 0.0035), (s * 0.0115, -0.0285, 0.0028), 'leg_f' + sfx)
for s, sfx in ((1, '.L'), (-1, '.R')):
    bone('leg_h' + sfx, (s * 0.0150, 0.0205, 0.0165), (s * 0.0162, 0.0165, 0.0035), 'hips')
    bone('foot_h' + sfx, (s * 0.0162, 0.0165, 0.0035), (s * 0.0165, 0.0040, 0.0028), 'leg_h' + sfx)
for i in range(5):
    bone('tail_%d' % (i + 1), tail_at_frac(TAIL_JOINTS[i]), tail_at_frac(TAIL_JOINTS[i + 1]),
         'hips' if i == 0 else 'tail_%d' % i)


def bseg(name):
    h, t, _ = BONES[name]
    return h, t


# ------------------------------------------------------------------ body blob (metaball -> mesh)
MBS = 10.0  # metaball resolution is clamped (>=0.005), so build at 10x and scale back
mb = bpy.data.metaballs.new('MouseBlobMB')
mb.resolution = 0.0011 * MBS
mb.render_resolution = 0.0011 * MBS
mb.threshold = 0.6
for co, rad in BLOB:
    el = mb.elements.new()
    el.type = 'ELLIPSOID'
    R = max(rad)
    el.co = Vector(co) * MBS
    el.radius = R * MBS / K_MB
    el.size_x, el.size_y, el.size_z = rad[0] / R, rad[1] / R, rad[2] / R
    el.stiffness = 2.0
mbo = bpy.data.objects.new('MouseBlobMB', mb)
scene.collection.objects.link(mbo)
dg = bpy.context.evaluated_depsgraph_get()
me_hi = bpy.data.meshes.new_from_object(mbo.evaluated_get(dg))
hi_tris = sum(len(p.vertices) - 2 for p in me_hi.polygons)
tmp = bpy.data.objects.new('BlobTmp', me_hi)
scene.collection.objects.link(tmp)
BLOB_TARGET = 3500
sm = tmp.modifiers.new('sm', 'SMOOTH')
sm.factor = 0.5
sm.iterations = 4
dec = tmp.modifiers.new('dec', 'DECIMATE')
dec.ratio = min(1.0, BLOB_TARGET / hi_tris)
dg = bpy.context.evaluated_depsgraph_get()
me_lo = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
bm_blob = bmesh.new()
bm_blob.from_mesh(me_lo)
for v in bm_blob.verts:
    v.co = v.co / MBS
for _ in range(2):
    bmesh.ops.smooth_vert(bm_blob, verts=bm_blob.verts[:], factor=0.35, use_axis_x=True, use_axis_y=True,
                          use_axis_z=True)
for v in bm_blob.verts:  # keep the belly off the floor
    if v.co.z < 0.0012:
        v.co.z = 0.0012
bpy.data.objects.remove(tmp)
bpy.data.objects.remove(mbo)
bpy.data.meshes.remove(me_hi)
bpy.data.meshes.remove(me_lo)
bpy.data.metaballs.remove(mb)
bm_blob.verts.ensure_lookup_table()
bm_blob.faces.ensure_lookup_table()
bvh = BVHTree.FromBMesh(bm_blob)
blob_verts = [v.co.copy() for v in bm_blob.verts]
blob_faces = [tuple(v.index for v in f.verts) for f in bm_blob.faces]
print('BLOB hi tris', hi_tris, 'lo faces', len(blob_faces))


def ray(origin, d):
    loc, nor, idx, dist = bvh.ray_cast(Vector(origin), Vector(d).normalized())
    if loc is None:
        raise RuntimeError('ray miss %s %s' % (origin, d))
    return loc, nor


# ------------------------------------------------------------------ weights
def w_blob(p):
    x, y, z = p
    sneck = y - 0.32 * (z - 0.02)
    head = ss(-0.008, -0.0165, sneck)
    nose = ss(-0.0415, -0.0475, y)
    hipsf = ss(-0.007, 0.012, y)
    w = {'hips': (1 - head) * hipsf, 'spine': (1 - head) * (1 - hipsf),
         'head': head * (1 - nose), 'nose': head * nose}
    legw = {}
    for sfx in ('.L', '.R'):
        for leg, paw, R1, R2, zmax in (('leg_f', 'paw_f', 0.0055, 0.0050, 0.020),
                                       ('leg_h', 'foot_h', 0.0085, 0.0060, 0.024)):
            a = math.exp(-(dist_seg(p, *bseg(leg + sfx)) / R1) ** 2)
            b = math.exp(-(dist_seg(p, *bseg(paw + sfx)) / R2) ** 2)
            zm = ss(zmax, zmax * 0.55, z)
            tot = min(1.0, a + b) * zm
            if tot > 1e-4:
                legw[leg + sfx] = tot * a / (a + b)
                legw[paw + sfx] = tot * b / (a + b)
    L = sum(legw.values())
    if L > 0.95:
        f = 0.95 / L
        legw = {k: v * f for k, v in legw.items()}
        L = 0.95
    w = {k: v * (1 - L) for k, v in w.items()}
    w.update(legw)
    tw = 0.6 * math.exp(-(dist_seg(p, *bseg('tail_1')) / 0.0045) ** 2)
    w = {k: v * (1 - tw) for k, v in w.items()}
    w['tail_1'] = w.get('tail_1', 0) + tw
    return w


def prune(w, n=4):
    items = sorted([(v, k) for k, v in w.items() if v > 0.01], reverse=True)[:n]
    s = sum(v for v, k in items)
    if s <= 0:
        return {'head': 1.0}
    return {k: v / s for v, k in items}


BLOB_W = [prune(w_blob(p)) for p in blob_verts]


def w_transfer(p):
    loc, nor, idx, dist = bvh.find_nearest(p)
    f = blob_faces[idx]
    acc = {}
    tot = 0
    for vi in f:
        d = (blob_verts[vi] - loc).length + 1e-5
        wt = 1.0 / d
        tot += wt
        for k, v in BLOB_W[vi].items():
            acc[k] = acc.get(k, 0) + v * wt
    return prune({k: v / tot for k, v in acc.items()})


def w_tail(s):
    # s = arc fraction along tail
    centers = [(TAIL_JOINTS[i] + TAIL_JOINTS[i + 1]) / 2 for i in range(5)]
    w = {}
    if s <= centers[0]:
        h = ss(TAIL_JOINTS[0] + 0.02, TAIL_JOINTS[0] - 0.05, s)
        w = {'tail_1': 1 - h, 'hips': h}
    elif s >= centers[-1]:
        w = {'tail_5': 1.0}
    else:
        for i in range(4):
            if centers[i] <= s <= centers[i + 1]:
                a = (s - centers[i]) / (centers[i + 1] - centers[i])
                a = a * a * (3 - 2 * a)
                w = {'tail_%d' % (i + 1): 1 - a, 'tail_%d' % (i + 2): a}
                break
    return prune(w)


# ------------------------------------------------------------------ parts
PARTS.append(dict(name='blob', verts=blob_verts, faces=blob_faces, mat='MouseSkin', obj='body',
                  wrule='blob', sparam=None))

HEADC = Vector((0, -0.0225, 0.0322))
EYE_R = 0.0050
eye_info = {}
for s, sfx in ((1, '.L'), (-1, '.R')):
    d = Vector((s * 0.50, -0.80, 0.30)).normalized()
    hit, nor = ray(HEADC, d)
    n = (nor + d).normalized()
    c = hit - n * 0.42 * EYE_R
    M = frame(n)
    eye_info[sfx] = (c, M, n)
    bm_to_part('eye' + sfx, ellipsoid(c, (EYE_R, 0.72 * EYE_R, 1.15 * EYE_R), M, u=20, v=8, pole='Y'),
               'MouseEye', 'eyes', 'head')
    # catch-light (outer-upper part of the eye, below the lid)
    outer = -s  # local +x points to -X world for both eyes -> outer is -x for L, +x for R
    sd = Vector((outer * 0.42, 0.86, 0.16)).normalized()
    a, b, cc = EYE_R, 0.72 * EYE_R, 1.15 * EYE_R
    pl = Vector((a * sd.x, b * sd.y, cc * sd.z))
    nl = Vector((pl.x / a ** 2, pl.y / b ** 2, pl.z / cc ** 2)).normalized()
    pw = c + M @ pl
    nw = (M @ nl).normalized()
    Mc = frame(nw, Vector(M.col[2]))
    bm_to_part('shine' + sfx, ellipsoid(pw + nw * 0.00005, (0.30 * EYE_R, 0.10 * EYE_R, 0.30 * EYE_R), Mc,
                                        u=10, v=6), 'MouseWhite', 'eyes', 'head')
    # eyelid: skin cap over the top of the eye, slanted (inner corner lower) -> narrowed, mean look
    gam = math.radians(17.0) * (1 if s > 0 else -1)
    Ml = Matrix.Rotation(gam, 3, n) @ M
    up = Ml.col[2]
    lc = c + up * (1.00 * EYE_R) + n * (0.03 * EYE_R)
    bm_to_part('lid' + sfx, ellipsoid(lc, (1.30 * EYE_R, 0.88 * EYE_R, 0.78 * EYE_R), Ml, u=16, v=8),
               'MouseSkin', 'body', 'head')

# nose
hit, nor = ray((0, -0.030, 0.0262), (0, -1, 0))
NOSE_C = hit + Vector((0, -0.0011, 0.0007))
bm_to_part('nose', ellipsoid(NOSE_C, (0.0047, 0.0040, 0.0039), u=14, v=8), 'MousePink', 'body', 'nose')

# ears: big round discs, skin back + pink inner
for s, sfx in ((1, '.L'), (-1, '.R')):
    f = Vector((s * 0.42, -0.86, 0.22)).normalized()
    M = frame(f, (s * 0.30, 0.05, 1.0))
    c = Vector((s * 0.0146, -0.0166, 0.0500))
    bm_to_part('ear' + sfx, ellipsoid(c, (0.0130, 0.0024, 0.0124), M, u=28, v=6, pole='Y'), 'MouseSkin', 'body',
               'ear' + sfx)
    ci = c + M.col[1] * 0.0016 - M.col[2] * 0.0008
    bm_to_part('earin' + sfx, ellipsoid(ci, (0.0098, 0.0013, 0.0092), M, u=24, v=4, pole='Y'), 'MousePink', 'body',
               'ear' + sfx)

# paws
for s, sfx in ((1, '.L'), (-1, '.R')):
    bm_to_part('pawf' + sfx, ellipsoid((s * 0.0115, -0.0235, 0.0030), (0.0046, 0.0058, 0.0030), u=12, v=6),
               'MousePink', 'body', 'paw_f' + sfx)
    bm_to_part('pawh' + sfx, ellipsoid((s * 0.0165, 0.0115, 0.0031), (0.0050, 0.0090, 0.0031), u=12, v=6),
               'MousePink', 'body', 'foot_h' + sfx)

# tail
NT = 34
tpts = [tail_at_frac(i / (NT - 1)) for i in range(NT)]
trad = [0.0007 + 0.0016 * (1 - i / (NT - 1)) ** 1.2 for i in range(NT)]
bm_t, tparams = tube(tpts, trad, sides=7)
bm_to_part('tail', bm_t, 'MousePink', 'body', 'tail', sparam=tparams)

# mouth: grin line + philtrum (dark), buck teeth (white)
mpts = []
for i in range(13):
    u = -1 + 2 * i / 12
    x = 0.0090 * u
    z = 0.0188 + 0.0050 * u * u + 0.0012 * u ** 4
    hit, nor = ray((x, -0.09, z), (0, 1, 0))
    mpts.append(hit + nor * 0.00025)
mrad = [0.00048 * (0.6 + 0.4 * math.sin(math.pi * i / 12)) for i in range(13)]
bm_m, _ = tube(mpts, mrad, sides=6)
bm_to_part('mouth', bm_m, 'MouseEye', 'body', 'transfer')
ppts = []
for i in range(4):
    z = NOSE_C.z - 0.0033 - (NOSE_C.z - 0.0033 - 0.0192) * i / 3
    hit, nor = ray((0, -0.09, z), (0, 1, 0))
    ppts.append(hit + nor * 0.00025)
bm_p, _ = tube(ppts, [0.00036] * 4, sides=6)
bm_to_part('philtrum', bm_p, 'MouseEye', 'body', 'transfer')
MOUTH_C = mpts[6]
for s in (1, -1):
    x = s * 0.00138
    # long axis vertical (top leaning back 15 deg) so the buck teeth hang over the chin
    hit, nor = ray((x, -0.09, MOUTH_C.z - 0.0008), (0, 1, 0))
    M = frame((0, -0.966, 0.259), (0, 0, 1))
    c = Vector((x, hit.y + 0.0001, MOUTH_C.z - 0.0024))
    bm_to_part('tooth', ellipsoid(c, (0.00128, 0.00068, 0.00255), M, u=8, v=6, power=0.55), 'MouseWhite',
               'body', 'transfer')

# whiskers (thin dark tubes)
for s, sfx in ((1, '.L'), (-1, '.R')):
    for j, (yy, zz, el, ln) in enumerate(((-0.0462, 0.0238, 15, 0.026), (-0.0452, 0.0224, 1, 0.029),
                                          (-0.0442, 0.0209, -13, 0.025))):
        hit, nor = ray((s * 0.03, yy, zz), (-s, 0, 0))
        e = math.radians(el)
        b = math.radians(16)
        dvec = Vector((s * math.cos(e) * math.cos(b), math.sin(b) * math.cos(e), math.sin(e)))
        pts = []
        for k in range(7):
            t = k / 6
            pts.append(hit - nor * 0.0004 + dvec * ln * t + Vector((0, 0.0025 * t * t, -0.0030 * t * t)))
        rad = [0.00034 * (1 - t / 7.5) for t in range(7)]
        rad[-1] = 0.00009
        bm_w, _ = tube(pts, rad, sides=4, cap0=False)
        bm_to_part('whisker' + sfx, bm_w, 'MouseEye', 'body', 'whisker' + sfx)

# ------------------------------------------------------------------ assemble
for p in PARTS:
    r = p['wrule']
    if r == 'blob':
        p['w'] = BLOB_W
    elif r == 'transfer':
        p['w'] = [w_transfer(v) for v in p['verts']]
    elif r == 'tail':
        p['w'] = [w_tail(sv) for sv in p['sparam']]
    else:
        p['w'] = [{r: 1.0}] * len(p['verts'])

# center the body (nose tip to rump) over the origin in Y
ys = [v.y for v in blob_verts] + [v.y for p in PARTS if p['name'] == 'nose' for v in p['verts']]
OFF = Vector((0, -(min(ys) + max(ys)) / 2, 0))
print('OFFSET', OFF)

arm_data = bpy.data.armatures.new('MouseRig')
arm = bpy.data.objects.new('MouseRig', arm_data)
COLL.objects.link(arm)
arm_data.display_type = 'STICK'
arm.show_in_front = True
bpy.context.view_layer.objects.active = arm
arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
ebs = {}
for name, (h, t, parent) in BONES.items():
    eb = arm_data.edit_bones.new(name)
    eb.head = h + OFF
    eb.tail = t + OFF
    eb.roll = 0.0
    ebs[name] = eb
for name, (h, t, parent) in BONES.items():
    if parent:
        ebs[name].parent = ebs[parent]
        ebs[name].use_connect = False
    ebs[name].use_deform = name not in ('root', 'body')
bpy.ops.object.mode_set(mode='OBJECT')


def build_obj(name, parts, mats):
    verts, faces, fmat, weights = [], [], [], []
    for p in parts:
        o = len(verts)
        verts += [v + OFF for v in p['verts']]
        faces += [tuple(i + o for i in f) for f in p['faces']]
        fmat += [mats.index(p['mat'])] * len(p['faces'])
        weights += p['w']
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    for m in mats:
        me.materials.append(bpy.data.materials[m])
    me.polygons.foreach_set('material_index', fmat)
    me.shade_smooth()
    me.validate()
    ob = bpy.data.objects.new(name, me)
    COLL.objects.link(ob)
    ob.parent = arm
    mod = ob.modifiers.new('Armature', 'ARMATURE')
    mod.object = arm
    groups = {}
    for i, wd in enumerate(weights):
        for b, wv in wd.items():
            if b not in groups:
                groups[b] = ob.vertex_groups.new(name=b)
            groups[b].add([i], wv, 'REPLACE')
    return ob


body = build_obj('MouseBody', [p for p in PARTS if p['obj'] == 'body'],
                 ['MouseSkin', 'MousePink', 'MouseWhite', 'MouseEye'])
eyes = build_obj('MouseEyes', [p for p in PARTS if p['obj'] == 'eyes'], ['MouseEye', 'MouseWhite'])


def tri_count(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


# ------------------------------------------------------------------ animation
pbs = arm.pose.bones
for pb in pbs:
    pb.rotation_mode = 'QUATERNION'
BONE_NAMES = [b.name for b in arm_data.bones]
LEGS = [('leg_f.L', 'paw_f.L'), ('leg_f.R', 'paw_f.R'), ('leg_h.L', 'foot_h.L'), ('leg_h.R', 'foot_h.R')]
PAW_REST = {paw: arm_data.bones[paw].head_local.copy() for _, paw in LEGS}
LEG_LEN = {leg: (arm_data.bones[leg].tail_local - arm_data.bones[leg].head_local).length for leg, _ in LEGS}


def rest_pitch(name):
    b = arm_data.bones[name]
    v = b.tail_local - b.head_local
    return math.degrees(math.atan2(v.z, v.y))


TAIL_REST = [rest_pitch('tail_%d' % (i + 1)) for i in range(5)]


def tail_abs(betas):
    """absolute target pitches (deg, angle above +Y) -> relative pitch per tail bone"""
    out = []
    prev = 0.0
    for i in range(5):
        cur = betas[i] - TAIL_REST[i]
        out.append(cur - prev)
        prev = cur
    return out


def apply_pose(P):
    for pb in pbs:
        d = P.get(pb.name, {})
        R3 = pb.bone.matrix_local.to_3x3()
        Ri = R3.inverted()
        r = d.get('rot', (0, 0, 0))
        q = Euler([math.radians(a) for a in r], 'XYZ').to_matrix()
        pb.rotation_quaternion = (Ri @ q @ R3).to_quaternion()
        pb.location = Ri @ Vector(d.get('loc', (0, 0, 0)))
        pb.scale = d.get('scl', (1, 1, 1))


def solve_frame(P, plants):
    apply_pose(P)
    bpy.context.view_layer.update()
    if plants:
        for leg, paw in LEGS:
            if paw not in plants or plants[paw] is None:
                continue
            off = plants[paw][0]
            target = PAW_REST[paw] + Vector(off)
            pt = plants[paw][1]
            if pt > 0:  # toes-down pivots on the toes: lift the heel
                target.z += (0.014 if 'foot' in paw else 0.0085) * math.sin(math.radians(pt))
            cur = pbs[paw].head.copy()
            pl = pbs[leg]
            A = pl.matrix @ pl.matrix_basis.inverted()
            pl.location = pl.location + A.to_3x3().inverted() @ (target - cur)
        bpy.context.view_layer.update()
        for leg, paw in LEGS:
            if paw not in plants or plants[paw] is None:
                continue
            pitch = plants[paw][1]
            yaw = plants[paw][2] if len(plants[paw]) > 2 else 0.0
            pp = pbs[paw]
            Rr = pp.bone.matrix_local.to_3x3()
            Rd = Matrix.Rotation(math.radians(yaw), 3, 'Z') @ Matrix.Rotation(math.radians(pitch), 3, 'X') @ Rr
            M = Matrix.Translation(pp.head) @ Rd.to_4x4()
            pp.matrix = M
        bpy.context.view_layer.update()
    rec = {}
    for pb in pbs:
        rec[pb.name] = (pb.location.copy(), pb.rotation_quaternion.copy(), pb.scale.copy())
    return rec


def stride(p, duty, S, H, toe=22.0):
    p = p % 1.0
    if p < duty:
        u = p / duty
        y = -S + 2 * S * u
        z = 0.0
        pitch = toe * ss(0.7, 1.0, u)
    else:
        u = (p - duty) / (1 - duty)
        e = ss(0.0, 1.0, u)
        y = S - 2 * S * e
        z = H * math.sin(math.pi * u)
        pitch = toe * (1 - ss(0.0, 0.85, u)) + 10 * math.sin(math.pi * u)
    return y, z, pitch


def leg_swing_angle(leg, yoff):
    return 0.85 * math.degrees(math.atan2(yoff, LEG_LEN[leg]))


SIDE = {'.L': 1, '.R': -1}


# ---- clips: each returns (P, plants) for normalized time t in [0,1]
def clip_idle(t):
    P = {}
    br = sn(2 * t)
    P['body'] = dict(loc=(0, 0, 0.00035 * br), rot=(0, 1.3 * sn(t), 1.5 * sn(t + 0.2)))
    P['spine'] = dict(rot=(-1.2 * br, 0, 1.5 * sn(t)), scl=(1 + 0.03 * br, 1, 1 + 0.03 * br))
    P['hips'] = dict(rot=(0.6 * br, 0, -1.5 * sn(t)), scl=(1 + 0.018 * br, 1, 1 + 0.018 * br))
    P['head'] = dict(rot=(-3 + 2.5 * sn(t + 0.3), -4 * sn(t + 0.1), 7 * sn(t)))
    env = bump(t, 0.12, 0.40) + bump(t, 0.60, 0.84)
    tw = sn(10 * t)
    P['nose'] = dict(rot=(7 * env * tw, 0, 2.5 * env * sn(10 * t + 0.25)))
    for sfx, s in SIDE.items():
        P['whisker' + sfx] = dict(rot=(2 * env * tw, 0, s * 9 * env * sn(10 * t + 0.12)))
    fl = bump(t, 0.46, 0.58)
    P['ear.L'] = dict(rot=(-4 - 3 * br - 16 * fl, 6 * fl, 0))
    fr = bump(t, 0.86, 0.97)
    P['ear.R'] = dict(rot=(-4 - 3 * br - 14 * fr, -5 * fr, 0))
    for i in range(5):
        k = i + 1
        yaw = (4 + 3.2 * k) * sn(t - 0.09 * k)
        if k >= 4:
            yaw += 14 * bump(t, 0.28, 0.52) * sn(4 * t) * (k - 3)
        P['tail_%d' % k] = dict(rot=(2 * sn(2 * t - 0.1 * k), 0, yaw))
    plants = {paw: ((0, 0, 0), 0.0) for _, paw in LEGS}
    return P, plants


def clip_walk(t):
    P = {}
    bob = -0.0008 * cs(2 * t)
    P['body'] = dict(loc=(0, 0, 0.0006 + bob), rot=(0, 4.5 * sn(t), 3 * sn(t)))
    P['spine'] = dict(rot=(2 * sn(2 * t + 0.1), 0, -4.5 * sn(t)))
    P['hips'] = dict(rot=(-2 * sn(2 * t + 0.1), 0, 6 * sn(t)))
    P['head'] = dict(rot=(-3 + 3.5 * sn(2 * t - 0.15), -3.5 * sn(t), 2.5 * sn(t)))
    P['nose'] = dict(rot=(4 * sn(4 * t), 0, 0))
    for sfx, s in SIDE.items():
        P['ear' + sfx] = dict(rot=(-8 - 7 * sn(2 * t - 0.25), 0, 0))
        P['whisker' + sfx] = dict(rot=(0, 0, s * (5 + 4 * sn(2 * t))))
    base = [10, 4, 0, -2, -3]
    for i in range(5):
        k = i + 1
        P['tail_%d' % k] = dict(rot=(base[i] + 3 * sn(2 * t - 0.12 * k), 0, (6 + 4 * k) * sn(t - 0.11 * k)))
    S, H, duty = 0.0100, 0.0030, 0.55
    phases = {'paw_f.L': 0.0, 'foot_h.R': 0.0, 'paw_f.R': 0.5, 'foot_h.L': 0.5}
    plants = {}
    for leg, paw in LEGS:
        y, z, pitch = stride(t + phases[paw], duty, S, H * (1.1 if 'foot' in paw else 1.0))
        plants[paw] = ((0, y, z), pitch)
        P[leg] = dict(rot=(leg_swing_angle(leg, y), 0, 0))
    return P, plants


def clip_run(t):
    P = {}
    P['body'] = dict(loc=(0, 0, -0.0010 + 0.0016 * sn(t + 0.1)), rot=(5 + 4 * sn(t + 0.35), 0, 0))
    P['spine'] = dict(rot=(8 * sn(t + 0.25), 0, 0), scl=(1, 1 + 0.08 * sn(t + 0.5), 1))
    P['hips'] = dict(rot=(-8 * sn(t + 0.25), 0, 0), scl=(1, 1 + 0.06 * sn(t), 1))
    P['head'] = dict(rot=(-10 - 8 * sn(t + 0.25) - 4 * sn(t + 0.35), 0, 0))
    P['nose'] = dict(rot=(4 * sn(2 * t), 0, 0))
    for sfx, s in SIDE.items():
        P['ear' + sfx] = dict(rot=(-40 + 6 * sn(2 * t + 0.2 * s), s * 8, 0))
        P['whisker' + sfx] = dict(rot=(-4, 0, s * 24))
    rel = tail_abs([4, 6, 8, 9, 10])
    for i in range(5):
        k = i + 1
        P['tail_%d' % k] = dict(rot=(rel[i] + 4 * sn(t - 0.15 * k), 0, (2 + 2.2 * k) * sn(t - 0.13 * k)))
    S, H, duty = 0.0120, 0.0042, 0.38
    phases = {'paw_f.L': 0.0, 'paw_f.R': 0.1, 'foot_h.L': 0.5, 'foot_h.R': 0.6}
    plants = {}
    for leg, paw in LEGS:
        y, z, pitch = stride(t + phases[paw], duty, S, H, toe=30)
        plants[paw] = ((0, y, z), pitch)
        P[leg] = dict(rot=(leg_swing_angle(leg, y), 0, 0))
    return P, plants


def clip_sniff(t):
    P = {}
    br = sn(3 * t)
    P['body'] = dict(loc=(0, 0.0045, 0.0042 + 0.0005 * br), rot=(-14 + 1.2 * br, 0, 0))
    P['hips'] = dict(rot=(13, 0, -2 * sn(t)))
    P['spine'] = dict(rot=(-12 + 1.5 * br, 0, 3 * sn(t)), scl=(1 + 0.03 * br, 1, 1 + 0.03 * br))
    P['head'] = dict(rot=(-20 + 5 * sn(2 * t), 5 * sn(t + 0.25), 12 * sn(t)))
    tw = sn(9 * t)
    P['nose'] = dict(rot=(8 * tw, 0, 2.5 * sn(9 * t + 0.25)))
    for sfx, s in SIDE.items():
        P['whisker' + sfx] = dict(rot=(3 * tw, 0, s * 10 * sn(9 * t + 0.1)))
        P['ear' + sfx] = dict(rot=(8 + 4 * sn(2 * t + 0.3 * s), 0, 0))
        rub = sn(3 * t + (0 if s > 0 else 0.5))
        P['leg_f' + sfx] = dict(rot=(-32 + 7 * rub, s * 14, 0))
        P['paw_f' + sfx] = dict(rot=(48 + 6 * rub, 0, 0))
    for i in range(5):
        k = i + 1
        P['tail_%d' % k] = dict(rot=(1.5 * sn(2 * t - 0.1 * k), 0, (3 + 2.5 * k) * sn(t - 0.1 * k)))
    plants = {'foot_h.L': ((0, 0, 0), 0.0), 'foot_h.R': ((0, 0, 0), 0.0)}
    return P, plants


def clip_look(t):
    P = {}
    yaw = pchip([(0, 0), (0.08, 0), (0.24, 50), (0.40, 44), (0.58, -50), (0.78, -45), (0.93, 0), (1.0, 0)], t)
    pitch = pchip([(0, 0), (0.08, 2), (0.24, -7), (0.40, -4), (0.49, 2), (0.58, -7), (0.78, -4), (0.93, 0),
                   (1.0, 0)], t)
    P['body'] = dict(loc=(0, 0, 0.0008 * abs(yaw) / 50), rot=(0, 0.04 * yaw, 0.12 * yaw))
    P['spine'] = dict(rot=(0.3 * pitch, 0, 0.30 * yaw))
    P['hips'] = dict(rot=(0, 0, -0.05 * yaw))
    P['head'] = dict(rot=(pitch, -0.16 * yaw, 0.55 * yaw))
    hold = bump(t, 0.22, 0.44) + bump(t, 0.58, 0.82)
    P['nose'] = dict(rot=(7 * hold * sn(12 * t), 0, 2 * hold * sn(12 * t + 0.25)))
    for sfx, s in SIDE.items():
        P['whisker' + sfx] = dict(rot=(0, 0, s * 8 * hold * sn(12 * t + 0.1)))
        perk = 6 * (abs(yaw) / 50)
        P['ear' + sfx] = dict(rot=(perk, 0, 0.25 * yaw))
    for i in range(5):
        k = i + 1
        P['tail_%d' % k] = dict(rot=(1.5 * sn(2 * t - 0.1 * k), 0, -0.06 * yaw * k / 2 + (3 + 2 * k) * sn(t - 0.1 * k)))
    plants = {paw: ((0, 0, 0), 0.0) for _, paw in LEGS}
    return P, plants


def clip_lunge(t):
    f = t * 15.0

    def K(pairs):
        return pchip(pairs, f)

    P = {}
    by = K([(0, 0), (4, 0.006), (7, -0.024), (9, -0.022), (11, -0.013), (15, 0)])
    bz = K([(0, 0), (4, -0.0016), (6, 0.0045), (7, 0.0065), (9, 0.0012), (11, 0.0004), (15, 0)])
    bp = K([(0, 0), (4, 3), (7, -11), (9, 6), (11, 2), (15, 0)])
    P['body'] = dict(loc=(0, by, bz), rot=(bp, 0, 0))
    sp = K([(0, 0), (4, 3), (7, -6), (9, 5), (11, 1), (15, 0)])
    sy = K([(0, 1), (4, 0.90), (7, 1.26), (9, 0.92), (11, 1.02), (15, 1)])
    sxz = K([(0, 1), (4, 1.05), (7, 0.92), (9, 1.06), (11, 1.0), (15, 1)])
    P['spine'] = dict(rot=(sp, 0, 0), scl=(sxz, sy, sxz))
    hp = K([(0, 0), (4, -6), (7, 9), (9, -3), (11, 0), (15, 0)])
    P['hips'] = dict(rot=(hp, 0, 0), scl=(sxz, 1 + (sy - 1) * 0.6, sxz))
    P['head'] = dict(rot=(K([(0, 0), (4, -14), (7, -10), (9, 9), (11, 2), (15, 0)]), 0, 0))
    P['nose'] = dict(rot=(K([(0, 0), (4, -8), (7, -12), (9, 6), (15, 0)]), 0, 0))
    ear = K([(0, 0), (4, -32), (7, -58), (9, -38), (11, -12), (15, 0)])
    wh = K([(0, 0), (4, 10), (7, 30), (9, 16), (12, 2), (15, 0)])
    for sfx, s in SIDE.items():
        P['ear' + sfx] = dict(rot=(ear, s * 0.2 * abs(ear), 0))
        P['whisker' + sfx] = dict(rot=(0, 0, s * wh))
    t1 = K([(0, 0), (4, 28), (7, -10), (9, 10), (12, 1), (15, 0)])
    tw = K([(0, 0), (4, -8), (7, 10), (9, -6), (12, 3), (15, 0)])
    for i in range(5):
        k = i + 1
        P['tail_%d' % k] = dict(rot=(t1 if k == 1 else tw * (0.6 + 0.2 * k), 0,
                                     5 * math.sin(math.pi * f / 15 * 2) * k / 5))
    py = K([(0, 0), (4, 0.004), (7, -0.034), (9, -0.035), (11, -0.024), (15, 0)])
    pz = K([(0, 0), (4, 0), (5.5, 0.010), (7, 0.016), (8.5, 0.005), (9, 0), (11, 0), (13, 0.0022), (15, 0)])
    pp = K([(0, 0), (4, 12), (7, -42), (9, 0), (11, 0), (15, 0)])
    legr = K([(0, 0), (4, 10), (7, -62), (9, -30), (11, -15), (15, 0)])
    hpitch = K([(0, 0), (5, 0), (7, 38), (9, 8), (11, 0), (15, 0)])
    hy = K([(0, 0), (5, 0), (7, -0.002), (9, -0.004), (11, -0.002), (15, 0)])
    hz = K([(0, 0), (5.5, 0), (7, 0.003), (8.5, 0.001), (9.5, 0), (15, 0)])
    plants = {}
    for leg, paw in LEGS:
        if 'paw_f' in paw:
            plants[paw] = ((0, py, pz), pp)
            P[leg] = dict(rot=(legr, 0, 0))
        else:
            plants[paw] = ((0, hy, hz), hpitch)
    return P, plants


CLIPS = [
    ('Idle', clip_idle, 60, True),
    ('Walk', clip_walk, 18, True),
    ('Run', clip_run, 10, True),
    ('Sniff', clip_sniff, 45, True),
    ('LookAround', clip_look, 60, True),
    ('Lunge', clip_lunge, 15, False),
]


def action_fcurves(act):
    out = []
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for slot in act.slots:
                    cb = strip.channelbag(slot)
                    if cb:
                        out.extend(cb.fcurves)
    except Exception:
        pass
    if not out:
        try:
            out = list(act.fcurves)
        except Exception:
            pass
    return out


arm.animation_data_create()
clip_info = {}
for name, fn, N, loop in CLIPS:
    arm.animation_data.action = None
    recs = []
    for fr in range(N + 1):
        t = fr / N
        if loop and fr == N:
            t = 0.0  # exact loop
        P, plants = fn(t)
        recs.append(solve_frame(P, plants))
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    arm.animation_data.action = act
    prevq = {}
    for fr, rec in enumerate(recs):
        for pb in pbs:
            loc, q, scl = rec[pb.name]
            if pb.name in prevq and prevq[pb.name].dot(q) < 0:
                q = -q
            prevq[pb.name] = q
            pb.location = loc
            pb.rotation_quaternion = q
            pb.scale = scl
            pb.keyframe_insert('location', frame=fr, group=pb.name)
            pb.keyframe_insert('rotation_quaternion', frame=fr, group=pb.name)
            pb.keyframe_insert('scale', frame=fr, group=pb.name)
    for fc in action_fcurves(act):
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    act.use_frame_range = True
    act.frame_start = 0
    act.frame_end = N
    act.use_cyclic = loop
    clip_info[name] = dict(frames=N, seconds=round(N / FPS, 3), loop=loop)
    print('ACTION', name, N, 'fcurves', len(action_fcurves(act)))

arm.animation_data.action = None
for pb in pbs:
    pb.location = (0, 0, 0)
    pb.rotation_quaternion = (1, 0, 0, 0)
    pb.scale = (1, 1, 1)
scene.frame_start = 0
scene.frame_end = 60
scene.frame_set(0)
bpy.context.view_layer.update()

# ------------------------------------------------------------------ stats
bv = [body.matrix_world @ v.co for v in body.data.vertices]
blob_y = [v.y + OFF.y for v in blob_verts]
nose_y = [v.y + OFF.y for p in PARTS if p['name'] == 'nose' for v in p['verts']]
stats = dict(
    tris_body=tri_count(body), tris_eyes=tri_count(eyes), tris_total=tri_count(body) + tri_count(eyes),
    body_len=round(max(blob_y) - min(nose_y), 4),
    body_top=round(max(v.z for v in blob_verts), 4),
    total_top=round(max(v.z for v in bv), 4),
    min_z=round(min(v.z for v in bv), 5),
    tail_len_total=round(TAIL_LEN, 4),
    bbox_y=(round(min(v.y for v in bv), 4), round(max(v.y for v in bv), 4)),
    bbox_x=(round(min(v.x for v in bv), 4), round(max(v.x for v in bv), 4)),
    bones=len(arm_data.bones), clips=clip_info, offset_y=round(OFF.y, 5),
)

# ------------------------------------------------------------------ save + export
for o in list(scene.collection.objects):
    if o.name not in COLL.objects:
        bpy.data.objects.remove(o)
bpy.ops.wm.save_as_mainfile(filepath=BLEND, compress=True)

bpy.ops.export_scene.gltf(
    filepath=GLB, export_format='GLB', use_selection=False, export_apply=True,
    export_skins=True, export_animations=True, export_animation_mode='ACTIONS',
    export_force_sampling=True, export_optimize_animation_size=True, export_anim_slide_to_zero=True,
    export_cameras=False, export_lights=False, export_draco_mesh_compression_enable=False,
    export_yup=True, export_texcoords=False, export_normals=True, export_morph=False,
    export_def_bones=False, export_materials='EXPORT', export_extras=False,
)
stats['glb_bytes'] = os.path.getsize(GLB)
stats['blend_bytes'] = os.path.getsize(BLEND)
stats['seconds'] = round(time.time() - T0, 1)
with open(os.path.join(WORK, 'build_stats.json'), 'w') as fh:
    json.dump(stats, fh, indent=1)
print('STATS', json.dumps(stats))
