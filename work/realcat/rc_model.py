# Stage 1: realistic black cat model, rig and skinning (in cat_build's own frame: faces +X, scale 1).
# Reuses cat_build.py (metaball body, ears, rig, skin, whiskers); no fur particles, no pour node group.
# usage: blender -b --factory-startup --python-exit-code 1 -P rc_model.py -- [body_tris]
# writes work/realcat/stage_model.blend
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import *

cb = load_cat_build()
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
BODY_TRIS = int(argv[0]) if argv else 13500

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene
scn.render.fps = 30
col = bpy.data.collections.new('RealCat')
scn.collection.children.link(col)
cb.COL_NAME = 'RealCat'


def tri_count(me):
    return sum(len(p.vertices) - 2 for p in me.polygons)


def smooth01(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ------------------------------------------------------------------ materials
def principled(m):
    m.use_nodes = True
    m.use_backface_culling = True
    return next(n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')


def make_fur():
    m = bpy.data.materials.new('RealCatFur')
    p = principled(m)
    p.inputs['Base Color'].default_value = (0.020, 0.019, 0.019, 1)
    p.inputs['Roughness'].default_value = 0.55
    p.inputs['Metallic'].default_value = 0.0
    p.inputs['Sheen Weight'].default_value = 0.12
    p.inputs['Sheen Roughness'].default_value = 0.5
    p.inputs['Sheen Tint'].default_value = (0.22, 0.22, 0.25, 1)
    m.diffuse_color = (0.03, 0.03, 0.03, 1)
    return m


def make_whisker_mat():
    m = bpy.data.materials.new('RealCatWhisker')
    p = principled(m)
    p.inputs['Base Color'].default_value = (0.34, 0.33, 0.31, 1)
    p.inputs['Roughness'].default_value = 0.38
    m.diffuse_color = (0.4, 0.4, 0.4, 1)
    return m


# eye texture -------------------------------------------------------------------------------------
IRIS = 0.80          # iris radius in eye-sphere units (seen from the front)
PUP_W, PUP_H = 0.105, 0.60    # painted vertical-oval pupil half extents (sphere units)
PATCH_W, PATCH_H = 0.12, 0.62  # pupil geometry patch (scaled by pupil.* bones to dilate)


def lin2srgb(c):
    c = np.clip(c, 0, None)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(c, 1 / 2.4) - 0.055)


def make_eye_image(n=256):
    rng = np.random.default_rng(7)
    u = (np.arange(n) + 0.5) / n
    X, Y = np.meshgrid((u - 0.5) * 2, (u - 0.5) * 2)          # X across (u), Y up (v); row 0 = v=0 (bottom)
    rho = np.sqrt(X * X + Y * Y)
    rn = rho / IRIS
    px = 2.0 / n / IRIS                                      # one pixel in rn units
    # iris colour ramp (linear) -- same stops as the round-0 procedural eye
    stops = [(0.0, (0.80, 0.36, 0.025)), (0.30, (0.95, 0.66, 0.05)), (0.62, (0.98, 0.78, 0.09)),
             (0.82, (0.80, 0.66, 0.07)), (0.93, (0.36, 0.25, 0.02)), (1.0, (0.06, 0.04, 0.012))]
    col = np.zeros((n, n, 3))
    for c in range(3):
        col[..., c] = np.interp(rn, [s[0] for s in stops], [s[1][c] for s in stops])
    # radial fibre streaks
    ang = np.arctan2(Y, X)
    st = np.zeros_like(ang)
    for k, a in ((23, 0.35), (37, 0.25), (61, 0.2), (11, 0.2)):
        ph = rng.uniform(0, 2 * np.pi, 3)
        st += a * np.sin(k * ang + ph[0] + 3.0 * np.sin(rn * 4 + ph[1]))
    st = 1.0 + 0.22 * st * smooth01(0.12, 0.3, rn)
    col *= st[..., None]
    # darker collarette ring around the pupil and soft vignette near the limbus
    col *= (0.86 + 0.14 * smooth01(0.12, 0.30, rn))[..., None]
    back = np.array([0.02, 0.015, 0.01])
    iris_a = 1.0 - smooth01(1.0 - px, 1.0 + px, rn)
    col = col * iris_a[..., None] + back * (1 - iris_a[..., None])
    # pupil (vertical oval)
    prof = np.sqrt(np.clip(1.0 - (Y / PUP_H) ** 2, 0, 1)) * PUP_W
    dpx = 2.0 / n
    pup = (1.0 - smooth01(-dpx, dpx, np.abs(X) - prof)) * (np.abs(Y) < PUP_H)
    col = col * (1 - pup[..., None])
    # catch-lights (upper, toward local +x)
    for (cx, cy, r, s) in ((0.36, 0.40, 0.075, 1.0), (-0.30, -0.34, 0.035, 0.35)):
        d = np.sqrt((X - cx) ** 2 + (Y - cy) ** 2) / r
        a = s * (1.0 - smooth01(0.55, 1.0, d))
        col = col * (1 - a[..., None]) + np.array([0.9, 0.9, 0.88]) * a[..., None]
    rgb = lin2srgb(col)
    img = bpy.data.images.new('RealCatEyeTex', n, n, alpha=False)
    px4 = np.ones((n, n, 4))
    px4[..., :3] = np.clip(rgb, 0, 1)
    img.pixels = px4.ravel()
    img.filepath_raw = os.path.join(HERE, 'realcat_eye.png')
    img.file_format = 'PNG'
    img.save()
    img.pack()
    return img


def make_eye_mat(img):
    m = bpy.data.materials.new('RealCatEye')
    p = principled(m)
    nt = m.node_tree
    tex = nt.nodes.new('ShaderNodeTexImage')
    tex.image = img
    tex.interpolation = 'Linear'
    nt.links.new(tex.outputs['Color'], p.inputs['Base Color'])
    nt.links.new(tex.outputs['Color'], p.inputs['Emission Color'])
    p.inputs['Emission Strength'].default_value = 0.35
    p.inputs['Roughness'].default_value = 0.28
    p.inputs['Coat Weight'].default_value = 1.0
    p.inputs['Coat Roughness'].default_value = 0.03
    m.diffuse_color = (0.9, 0.65, 0.05, 1)
    return m


# ------------------------------------------------------------------ body
def ear_frame(sg):
    base = Vector((0.192, 0.0255 * sg, 0.297))
    U = Vector((0.06, 0.42 * sg, 1.0)).normalized()
    Nf = Vector((1.0, 0.62 * sg, 0.0))
    Nf = (Nf - U * Nf.dot(U)).normalized()
    return base, U, Nf


def build_body(fur):
    me = cb.build_body_mesh(col)                 # metaball torso/head/legs/tail, smoothed
    print('metaball mesh: verts', len(me.vertices), 'tris', tri_count(me))
    tmp = link(bpy.data.objects.new('dec_tmp', me), col)
    t0 = tri_count(me)
    if t0 > BODY_TRIS:
        dm = tmp.modifiers.new('dec', 'DECIMATE')
        dm.ratio = BODY_TRIS / t0
        dm.use_collapse_triangulate = True
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        me2 = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    else:
        me2 = me.copy()
    bpy.data.objects.remove(tmp)
    bpy.data.meshes.remove(me)
    print('decimated body tris', tri_count(me2))
    # ears (cat_build.ear_geometry), subdivided once for a smooth silhouette
    bm = bmesh.new()
    bm.from_mesh(me2)
    n_body = len(bm.verts)
    ear_verts = []
    for sg in (1, -1):
        verts, faces, inner = cb.ear_geometry(sg)
        nv = [bm.verts.new(v) for v in verts]
        ear_verts += nv
        for f in faces:
            try:
                bm.faces.new([nv[k] for k in f])
            except ValueError:
                pass
    ear_edges = list({e for v in ear_verts for e in v.link_edges})
    bmesh.ops.subdivide_edges(bm, edges=ear_edges, cuts=1, use_grid_fill=True, smooth=0.6)
    for f in bm.faces:
        f.smooth = True
        f.material_index = 0
    bm.to_mesh(me2)
    bm.free()
    me2.name = 'RealCatBody'
    me2.materials.append(fur)
    ob = link(bpy.data.objects.new('RealCatBody', me2), col)
    ear_set = set(range(n_body, len(me2.vertices)))
    print('body+ears tris', tri_count(me2), 'verts', len(me2.vertices))
    return ob, ear_set


# ------------------------------------------------------------------ eyes (+ pupil patches)
def eye_frame(side):
    sg = 1 if side == 'L' else -1
    z = Vector((math.cos(math.radians(14)), math.sin(math.radians(14)) * sg, -0.05)).normalized()
    x = Vector((0, 0, 1)).cross(z).normalized()
    y = z.cross(x)
    return x, y, z


def build_eyes(mat):
    verts, faces, uvs, groups = [], [], [], []
    for side in ('L', 'R'):
        x, y, z = eye_frame(side)
        R = Matrix((x, y, z)).transposed()
        M = Matrix.Translation(cb.EYE_POS[side]) @ R.to_4x4() @ Matrix.Scale(cb.EYE_R, 4)
        # eyeball: UV sphere, poles on the gaze axis, planar UV along gaze
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=1.0)
        o = len(verts)
        lv = [v.co.copy() for v in bm.verts]
        for v in lv:
            verts.append(M @ v)
            uvs.append((0.5 + 0.5 * v.x, 0.5 + 0.5 * v.y))
            groups.append('eye.' + side)
        for f in bm.faces:
            faces.append([o + v.index for v in f.verts])
        bm.free()
        # pupil patch: elliptical cap 0.4% above the eyeball, mapped to the black pupil texel
        o = len(verts)
        nr, ns = 4, 16
        Rr = 1.004
        verts.append(M @ Vector((0, 0, Rr)))
        uvs.append((0.5, 0.5)); groups.append('pupil.' + side)
        for i in range(1, nr + 1):
            rr = i / nr
            for j in range(ns):
                a = 2 * math.pi * j / ns
                px, py = PATCH_W * rr * math.cos(a), PATCH_H * rr * math.sin(a)
                pz = math.sqrt(max(Rr * Rr - px * px - py * py, 0.0))
                verts.append(M @ Vector((px, py, pz)))
                uvs.append((0.5, 0.5)); groups.append('pupil.' + side)
        for j in range(ns):
            faces.append([o, o + 1 + j, o + 1 + (j + 1) % ns])
        for i in range(1, nr):
            for j in range(ns):
                a = o + 1 + (i - 1) * ns + j
                b = o + 1 + (i - 1) * ns + (j + 1) % ns
                faces.append([a, b, b + ns, a + ns])
    me = bpy.data.meshes.new('RealCatEyes')
    me.from_pydata([tuple(v) for v in verts], [], faces)
    me.update()
    uvl = me.uv_layers.new(name='UVMap')
    for poly in me.polygons:
        poly.use_smooth = True
        for li in poly.loop_indices:
            uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    me.materials.append(mat)
    ob = link(bpy.data.objects.new('RealCatEyes', me), col)
    # make sure every face points away from its eyeball centre
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    nflip = 0
    for f in bm.faces:
        c = f.calc_center_median()
        ctr = min((cb.EYE_POS['L'], cb.EYE_POS['R']), key=lambda e: (c - e).length)
        if f.normal.dot(c - ctr) < 0:
            f.normal_flip()
            nflip += 1
    bm.to_mesh(me)
    bm.free()
    print('eye faces flipped', nflip)
    for nm in ('eye.L', 'eye.R', 'pupil.L', 'pupil.R'):
        ob.vertex_groups.new(name=nm)
    for i, g in enumerate(groups):
        ob.vertex_groups[g].add([i], 1.0, 'REPLACE')
    print('eyes tris', tri_count(me))
    return ob


# ------------------------------------------------------------------ whiskers
def build_whiskers(mat):
    cu_ob = cb.build_whiskers(col)          # bezier curves rooted in the whisker pads
    cu = cu_ob.data
    cu.bevel_depth = 0.00032
    cu.bevel_resolution = 0                 # 4-sided tube
    cu.resolution_u = 5
    cu.use_fill_caps = False
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(cu_ob.evaluated_get(dg))
    old_mat = cu.materials[0]
    bpy.data.objects.remove(cu_ob)
    bpy.data.curves.remove(cu)
    bpy.data.materials.remove(old_mat)
    me.name = 'RealCatWhiskers'
    me.materials.clear()
    me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = True
    ob = link(bpy.data.objects.new('RealCatWhiskers', me), col)
    vg = ob.vertex_groups.new(name='head')
    vg.add(list(range(len(me.vertices))), 1.0, 'REPLACE')
    print('whisker tris', tri_count(me))
    return ob


# ------------------------------------------------------------------ rig (+ ear / eye / pupil / chest bones)
def build_rig():
    rig = cb.build_rig(col)                 # CatRig with IK legs, calibrated poles
    arm = rig.data
    vl = bpy.context.view_layer
    vl.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones
    for s, sg in (('L', 1), ('R', -1)):
        base, U, Nf = ear_frame(sg)
        b = eb.new('ear.' + s)
        b.head = base - U * 0.004
        b.tail = base + U * 0.040
        b.align_roll(Nf)
        b.parent = eb['head']
        b.use_deform = True
        x, y, z = eye_frame(s)
        c = cb.EYE_POS[s]
        for nm, ln, par in (('eye.' + s, 0.014, 'head'), ('pupil.' + s, 0.011, 'eye.' + s)):
            b = eb.new(nm)
            b.head = c
            b.tail = c + z * ln
            b.align_roll(y)
            b.parent = eb[par]
            b.use_deform = True
    b = eb.new('chest')
    b.head = (0.045, 0, 0.170)
    b.tail = (0.105, 0, 0.170)
    b.roll = 0
    b.parent = eb['spine2']
    b.use_deform = True
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    rig.name = 'RealCatRig'
    arm.name = 'RealCatRig'
    return rig


def reskin(body, ear_set):
    """cat_build.skin() weights + ear bones + chest (breathing) bone, max 4 influences"""
    me = body.data
    nv = len(me.vertices)
    names = [g.name for g in body.vertex_groups]
    for nm in ('ear.L', 'ear.R', 'chest'):
        if nm not in names:
            body.vertex_groups.new(name=nm)
    names = [g.name for g in body.vertex_groups]
    W = np.zeros((nv, len(names)))
    for v in me.vertices:
        for g in v.groups:
            W[v.index, g.group] = g.weight
    P = np.array([v.co for v in me.vertices])
    ih = names.index('head')
    # ears: rotate about their base
    for s, sg in (('L', 1), ('R', -1)):
        base, U, Nf = ear_frame(sg)
        ie = names.index('ear.' + s)
        idx = np.array([i for i in sorted(ear_set) if P[i, 1] * sg > 0], dtype=int)
        h = (P[idx] - np.array(base)) @ np.array(U) / 0.043
        w = smooth01(-0.05, 0.30, h)
        W[idx, :] = 0
        W[idx, ie] = w
        W[idx, ih] = 1 - w
    # chest: rib cage / flank region for breathing
    ic = names.index('chest')
    body_idx = np.array([i for i in range(nv) if i not in ear_set], dtype=int)
    Q = P[body_idx]
    d = np.sqrt(((Q[:, 0] - 0.040) / 0.115) ** 2 + (Q[:, 1] / 0.080) ** 2 + ((Q[:, 2] - 0.170) / 0.088) ** 2)
    wc = 0.55 * (1.0 - smooth01(0.55, 1.0, d)) * smooth01(0.115, 0.14, Q[:, 2])
    W[body_idx] *= (1 - wc)[:, None]
    W[body_idx, ic] += wc
    # keep the 4 strongest, renormalise
    order = np.argsort(-W, axis=1)
    keep = np.zeros_like(W, dtype=bool)
    keep[np.arange(nv)[:, None], order[:, :4]] = True
    W = np.where(keep, W, 0)
    W[W < 0.01] = 0
    W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-12)
    for j, nm in enumerate(names):
        vg = body.vertex_groups[nm]
        vg.remove(list(range(nv)))
        nz = np.nonzero(W[:, j])[0]
        for i in nz:
            vg.add([int(i)], float(W[i, j]), 'REPLACE')


def attach(ob, rig):
    ob.parent = rig
    ob.matrix_parent_inverse = Matrix.Identity(4)
    md = ob.modifiers.new('Armature', 'ARMATURE')
    md.object = rig


# ------------------------------------------------------------------ main
fur = make_fur()
eye_img = make_eye_image()
eye_mat = make_eye_mat(eye_img)
wmat = make_whisker_mat()

body, ear_set = build_body(fur)
rig = build_rig()
cb.skin(body, rig, ear_set)      # vertex groups + armature modifier + parent
reskin(body, ear_set)
eyes = build_eyes(eye_mat)
attach(eyes, rig)
whisk = build_whiskers(wmat)
attach(whisk, rig)

tot = sum(tri_count(o.data) for o in (body, eyes, whisk))
print('TOTAL TRIS', tot)
print('bones', len(rig.data.bones), [b.name for b in rig.data.bones])
bb = np.array([v.co for v in body.data.vertices])
print('body bbox min', bb.min(0).round(4), 'max', bb.max(0).round(4))
out = os.path.join(HERE, 'stage_model.blend')
bpy.ops.wm.save_as_mainfile(filepath=out, compress=False)
print('SAVED', out)
