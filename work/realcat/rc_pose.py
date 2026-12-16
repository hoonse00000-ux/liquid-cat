# Pose system for the realistic cat rig (cat_build frame: faces +X, Z up, scale 1).
# A pose is a dict of world-space intents (root transform, armature-aligned delta rotations per FK bone,
# world-space IK paw/joint/pole targets, eye/pupil/chest scales).  channels() turns it into pose-bone values.
import bpy, math
import numpy as np
from mathutils import Vector, Matrix, Quaternion
from rc_common import load_cat_build

cb = load_cat_build()
D = math.radians

RIG = bpy.data.objects['RealCatRig']
BODY = bpy.data.objects['RealCatBody']
PB = RIG.pose.bones
REST3 = {p.name: p.bone.matrix_local.to_3x3() for p in PB}
RESTH = {p.name: p.bone.head_local.copy() for p in PB}
RESTT = {p.name: p.bone.tail_local.copy() for p in PB}
PARENT = {p.name: (p.parent.name if p.parent else None) for p in PB}
TAILS = ['tail%d' % i for i in range(1, 7)]
ROTB = ['spine1', 'spine2', 'spine3', 'neck', 'head'] + TAILS + ['scapula.L', 'scapula.R', 'ear.L', 'ear.R']
SCALEB = ['eye.L', 'eye.R', 'pupil.L', 'pupil.R', 'chest']
LOCB = ['eye.L', 'eye.R']
FEET = ['fpaw.L', 'fpaw.R', 'hpaw.L', 'hpaw.R']
POLES = ['pole_elbow.L', 'pole_elbow.R', 'pole_knee.L', 'pole_knee.R']
L_META, L_CARP = cb.L_META, cb.L_CARP
SIDES = (('L', 1), ('R', -1))


def E(p=0.0, y=0.0, r=0.0):
    """armature-aligned rotation from pitch (about Y, + = nose down / tail up), yaw (about Z, + = toward +Y),
    roll (about X), degrees"""
    return (Matrix.Rotation(D(y), 3, 'Z') @ Matrix.Rotation(D(p), 3, 'Y') @ Matrix.Rotation(D(r), 3, 'X')).to_quaternion()


def joint_name(f):
    return ('IK_fwrist.' if f[0] == 'f' else 'IK_hock.') + f[-1]


def smooth(e0, e1, x):
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * (3 - 2 * t)


def smoother(e0, e1, x):
    t = min(max((x - e0) / (e1 - e0), 0.0), 1.0)
    return t * t * t * (t * (6 * t - 15) + 10)


def new_pose():
    return {'root_loc': Vector((0, 0, 0)), 'root_rot': Quaternion(), 'spine_off': Vector((0, 0, 0)),
            'rot': {b: Quaternion() for b in ROTB},
            'feet': {f: [RESTH['IK_' + f].copy(), Quaternion(), RESTH[joint_name(f)].copy()] for f in FEET},
            'poles': {p: RESTH[p].copy() for p in POLES},
            'scale': {b: Vector((1, 1, 1)) for b in SCALEB},
            'loc': {b: Vector((0, 0, 0)) for b in LOCB}}


def copy_pose(P):
    return {'root_loc': P['root_loc'].copy(), 'root_rot': P['root_rot'].copy(), 'spine_off': P['spine_off'].copy(),
            'rot': {k: v.copy() for k, v in P['rot'].items()},
            'feet': {k: [v[0].copy(), v[1].copy(), v[2].copy()] for k, v in P['feet'].items()},
            'poles': {k: v.copy() for k, v in P['poles'].items()},
            'scale': {k: v.copy() for k, v in P['scale'].items()},
            'loc': {k: v.copy() for k, v in P['loc'].items()}}


def slerp(a, b, t):
    if a.dot(b) < 0:
        b = -b
    return a.slerp(b, t)


def root_mat(P):
    return Matrix.Translation(P['root_loc']) @ P['root_rot'].to_matrix().to_4x4()


def blend(A, B, t, w=None, feet_local=False):
    """blend two poses.  w: optional dict of per-group weights overriding t:
    groups 'root', 'spine', 'head' (neck/head), 'tail', 'ears', 'eyes', 'scap', each foot name, 'poles'"""
    w = w or {}
    g = lambda k: w.get(k, t)
    C = copy_pose(A)
    C['root_loc'] = A['root_loc'].lerp(B['root_loc'], g('root'))
    C['root_rot'] = slerp(A['root_rot'], B['root_rot'], g('root'))
    C['spine_off'] = A['spine_off'].lerp(B['spine_off'], g('spine'))
    for b in ROTB:
        grp = ('spine' if b.startswith('spine') else 'head' if b in ('neck', 'head') else
               'tail' if b.startswith('tail') else 'ears' if b.startswith('ear') else 'scap')
        C['rot'][b] = slerp(A['rot'][b], B['rot'][b], g(grp))
    MA, MB, MC = root_mat(A), root_mat(B), root_mat(C)
    for f in FEET:
        tf = g(f)
        pa, qa, ja = A['feet'][f]
        pb, qb, jb = B['feet'][f]
        if feet_local:
            la, lb = MA.inverted() @ pa, MB.inverted() @ pb
            lja, ljb = MA.inverted() @ ja, MB.inverted() @ jb
            p = MC @ la.lerp(lb, tf)
            j = MC @ lja.lerp(ljb, tf)
            qla = A['root_rot'].inverted() @ qa
            qlb = B['root_rot'].inverted() @ qb
            q = C['root_rot'] @ slerp(qla, qlb, tf)
        else:
            p, j, q = pa.lerp(pb, tf), ja.lerp(jb, tf), slerp(qa, qb, tf)
        C['feet'][f] = [p, q, j]
    for p in POLES:
        if feet_local:
            C['poles'][p] = MC @ (MA.inverted() @ A['poles'][p]).lerp(MB.inverted() @ B['poles'][p], g('poles'))
        else:
            C['poles'][p] = A['poles'][p].lerp(B['poles'][p], g('poles'))
    for b in SCALEB:
        grp = 'chest' if b == 'chest' else 'eyes'
        C['scale'][b] = A['scale'][b].lerp(B['scale'][b], g(grp))
    for b in LOCB:
        C['loc'][b] = A['loc'][b].lerp(B['loc'][b], g('eyes'))
    return C


def translate_pose(P, d):
    d = Vector(d)
    P['root_loc'] += d
    for f in FEET:
        P['feet'][f][0] += d
        P['feet'][f][2] += d
    for p in POLES:
        P['poles'][p] += d


def world_delta(P, bone):
    if bone is None:
        return Quaternion()
    if bone == 'root':
        return P['root_rot'].copy()
    return world_delta(P, PARENT[bone]) @ P['rot'].get(bone, Quaternion())


def set_world(P, bone, Wq):
    P['rot'][bone] = world_delta(P, PARENT[bone]).inverted() @ Wq


def place_body(P, R, pivot_rest, pivot_world):
    """root rotation R about a body point: pivot_rest (rest position) ends at pivot_world"""
    P['root_rot'] = R.copy()
    P['root_loc'] = Vector(pivot_world) - R @ Vector(pivot_rest)


def bone_dir_rest(b):
    return (RESTT[b] - RESTH[b]).normalized()


def set_tail_dirs(P, dirs):
    """aim each tail bone along a world direction"""
    for b, d in zip(TAILS, dirs):
        W = bone_dir_rest(b).rotation_difference(Vector(d).normalized())
        set_world(P, b, W)


def tail_guard(P, zmin=0.012):
    """keep every tail joint at or above zmin (the tail rests on / slides over the floor, never through it)"""
    apply_pose(P)
    p = head_of('tail1')
    heading = None
    fixed = 0
    for b in TAILS:
        Lb = (RESTT[b] - RESTH[b]).length
        rd = bone_dir_rest(b)
        d = world_delta(P, b) @ rd
        hz = Vector((d.x, d.y, 0))
        if hz.length > 1e-4:
            heading = hz.normalized()
        if p.z + d.z * Lb < zmin and heading is not None:
            dz = max(-1.0, min(1.0, (zmin - p.z) / Lb))
            d = heading * math.sqrt(max(0.0, 1 - dz * dz)) + Vector((0, 0, dz))
            W = world_delta(P, b)
            set_world(P, b, (W @ rd).rotation_difference(d) @ W)
            fixed += 1
        p = p + d * Lb
    return fixed


def channels(P):
    ch = {}
    R = P['root_rot']
    Minv = root_mat(P).inverted()
    Rinv = R.inverted()
    ch[('root', 'location')] = P['root_loc'].copy()
    ch[('root', 'rotation_quaternion')] = R.copy()
    ch[('spine1', 'location')] = REST3['spine1'].inverted() @ P['spine_off']
    for b in ROTB:
        q = P['rot'][b]
        ch[(b, 'rotation_quaternion')] = (REST3[b].inverted() @ q.to_matrix() @ REST3[b]).to_quaternion()
    for f in FEET:
        paw, q, joint = P['feet'][f]
        ik = 'IK_' + f
        ch[(ik, 'location')] = Minv @ paw - RESTH[ik]
        ch[(ik, 'rotation_quaternion')] = Rinv @ q
        jn = joint_name(f)
        ch[(jn, 'location')] = Minv @ joint - RESTH[jn]
    for p in POLES:
        ch[(p, 'location')] = Minv @ P['poles'][p] - RESTH[p]
    for b in SCALEB:
        ch[(b, 'scale')] = P['scale'][b].copy()
    for b in LOCB:
        ch[(b, 'location')] = P['loc'][b].copy()
    return ch


def apply_pose(P):
    for (b, path), v in channels(P).items():
        setattr(PB[b], path, v)
    bpy.context.view_layer.update()


def reset_pose():
    for pb in PB:
        pb.location = (0, 0, 0)
        pb.rotation_quaternion = (1, 0, 0, 0)
        pb.scale = (1, 1, 1)
    bpy.context.view_layer.update()


def head_of(b):
    return PB[b].head.copy()


def tail_of(b):
    return PB[b].tail.copy()


def body_points():
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    ev = BODY.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', co)
    ev.to_mesh_clear()
    return co.reshape(-1, 3)


def _group_weights(names):
    gi = {g.index for g in BODY.vertex_groups if g.name in names}
    w = np.zeros(len(BODY.data.vertices))
    for v in BODY.data.vertices:
        for g in v.groups:
            if g.group in gi:
                w[v.index] += g.weight
    return w


REST_CO = np.array([v.co for v in BODY.data.vertices])
TAIL_W = _group_weights(set(TAILS))
LEG_W = _group_weights({n + s for n in ('upperarm.', 'forearm.', 'fmeta.', 'fpaw.', 'shin.', 'hmeta.', 'hpaw.')
                        for s in ('L', 'R')})
RUMP_MASK = (REST_CO[:, 0] < -0.09) & (REST_CO[:, 2] > 0.10) & (TAIL_W < 0.3) & (LEG_W < 0.3)
NONTAIL_MASK = TAIL_W < 0.3


def ground_pose(P, target=-0.001, center_xy=False):
    """translate the whole pose so that the lowest body vertex sits at `target`"""
    apply_pose(P)
    co = body_points()
    d = Vector((0, 0, target - float(co[:, 2].min())))
    if center_xy:
        lo, hi = co.min(0), co.max(0)
        d.x = -float(lo[0] + hi[0]) / 2
        d.y = -float(lo[1] + hi[1]) / 2
    translate_pose(P, d)
    return d
