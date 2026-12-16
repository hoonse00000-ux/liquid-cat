# Stage 1: build the cat body mesh (metaballs + ear cones -> voxel remesh -> smooth -> decimate)
# Output: work/cat/stage_mesh.blend  (object CatBody, plus design data in custom props)
import bpy, bmesh, math, sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catlib import *
from mathutils import Vector, Matrix, Quaternion

FACT = 0.575          # lone metaball visible radius / element radius (thresh .6, stiff 2)
TUBE = 0.664          # tube of balls spaced 0.4R: visible radius / R
RES = 0.0028
VOXEL = 0.0024
TARGET_TRIS = 12800
HEIGHT = 0.30

bpy.ops.wm.read_factory_settings(use_empty=True)
scn = bpy.context.scene

# ---------------------------------------------------------------- design (metres, pre-scale)
D = dict(
    skull_c=(0, -0.112, 0.160), skull_r=(0.132, 0.100, 0.087),
    cheeks=[],   # list of (centre, radii) for the +X side
    torso_c=(0, 0.035, 0.093), torso_r=(0.098, 0.112, 0.066),
    chest_c=(0, -0.055, 0.085), chest_r=(0.080, 0.065, 0.058),
    haunch_c=(0.064, 0.085, 0.072), haunch_r=(0.050, 0.056, 0.052),
    fleg_top=(0.058, -0.084, 0.070), fleg_bot=(0.060, -0.088, 0.022), fleg_r=0.021,
    bleg_top=(0.074, 0.088, 0.070), bleg_bot=(0.077, 0.086, 0.022), bleg_r=0.023,
    paw_r=(0.030, 0.035, 0.018), paw_fwd=0.009,
    tail_pts=[(0, 0.100, 0.120), (0.002, 0.128, 0.145), (0.008, 0.142, 0.175), (0.014, 0.150, 0.205),
              (0.018, 0.151, 0.232), (0.020, 0.163, 0.258), (0.021, 0.181, 0.266)],
    tail_rad=[0.021, 0.0175, 0.016, 0.0155, 0.015, 0.015, 0.0155],
    bulb_c=(0.021, 0.188, 0.256), bulb_r=0.035,
    ear_base=(0.062, -0.115, 0.190), ear_tip=(0.092, -0.120, 0.293), ear_r=0.070, ear_flat=0.82, ear_p=0.85,
)


def mb_obj(name):
    mb = bpy.data.metaballs.new(name)
    mb.resolution = RES
    mb.render_resolution = RES
    mb.threshold = 0.6
    ob = link(bpy.data.objects.new(name, mb))
    return ob, mb


def ell(mb, c, r, rot=None):
    e = mb.elements.new(type='ELLIPSOID')
    m = max(r)
    e.co = c
    e.radius = m / FACT
    e.size_x, e.size_y, e.size_z = r[0] / m, r[1] / m, r[2] / m
    e.stiffness = 2.0
    if rot is not None:
        e.rotation = rot
    return e


def ball(mb, c, v, fact=FACT):
    e = mb.elements.new(type='BALL')
    e.co = c
    e.radius = v / fact
    e.stiffness = 2.0
    return e


def capsule(mb, a, b, v):
    a, b = Vector(a), Vector(b)
    e = mb.elements.new(type='CAPSULE')
    e.co = (a + b) / 2
    e.radius = v / FACT
    e.size_x = (b - a).length / 2
    e.rotation = Vector((1, 0, 0)).rotation_difference((b - a).normalized())
    e.stiffness = 2.0
    return e


def mirror(p):
    return (-p[0], p[1], p[2])


def catmull(pts, n):
    P = [Vector(p) for p in pts]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2])
    return out


# ---------------------------------------------------------------- head family
hob, hmb = mb_obj('CatHeadMB')
ell(hmb, D['skull_c'], D['skull_r'])
for cc, cr in D['cheeks']:
    ell(hmb, cc, cr)
    ell(hmb, mirror(cc), cr)

# ---------------------------------------------------------------- body family
bob, bmb = mb_obj('CatBodyMB')
ell(bmb, D['torso_c'], D['torso_r'])
ell(bmb, D['chest_c'], D['chest_r'])
for s in (1, -1):
    hc = D['haunch_c']; ell(bmb, (s * hc[0], hc[1], hc[2]), D['haunch_r'])
    for top, bot, r in ((D['fleg_top'], D['fleg_bot'], D['fleg_r']), (D['bleg_top'], D['bleg_bot'], D['bleg_r'])):
        t = (s * top[0], top[1], top[2]); b = (s * bot[0], bot[1], bot[2])
        capsule(bmb, t, b, r)
        pr = D['paw_r']
        ell(bmb, (b[0], b[1] - D['paw_fwd'], pr[2] + 0.001), pr)

# tail: dense balls along a spline, radius interpolated
tp = D['tail_pts']; tr = D['tail_rad']
samples = catmull(tp, 24)
nseg = len(tp) - 1
for i, p in enumerate(samples):
    u = i / (len(samples) - 1) * nseg
    k = min(int(u), nseg - 1); f = u - k
    v = tr[k] * (1 - f) + tr[k + 1] * f
    ball(bmb, p, v, fact=TUBE * 1.25)   # dense spacing -> a bit more overlap than TUBE theory
ball(bmb, D['bulb_c'], D['bulb_r'])

# ---------------------------------------------------------------- convert metaballs
dg = bpy.context.evaluated_depsgraph_get()
parts = []
for ob in (hob, bob):
    me = bpy.data.meshes.new_from_object(ob.evaluated_get(dg))
    mo = link(bpy.data.objects.new(ob.name + '_mesh', me))
    parts.append(mo)
for ob in (hob, bob):
    bpy.data.objects.remove(ob)

# ---------------------------------------------------------------- ears (cones)
for s in (1, -1):
    base = Vector((s * D['ear_base'][0], D['ear_base'][1], D['ear_base'][2]))
    tip = Vector((s * D['ear_tip'][0], D['ear_tip'][1], D['ear_tip'][2]))
    h = (tip - base).length
    bm = bmesh.new()
    # lathe with a slightly convex profile, rounded tip
    NS, NR = 40, 24
    rings = []
    for j in range(NR + 1):
        t = j / NR
        rr = D['ear_r'] * (1 - t) ** D['ear_p'] + 0.006 * t
        if j == NR:
            rr = 0.0
        ring = []
        for i in range(NS):
            a = 2 * math.pi * i / NS
            if j == NR:
                ring.append(None)
                break
            ring.append(bm.verts.new((rr * math.cos(a), rr * math.sin(a) * D['ear_flat'], t * h)))
        rings.append(ring)
    tipv = bm.verts.new((0, 0, h + 0.004))
    basev = bm.verts.new((0, 0, 0))
    for j in range(NR - 1):
        for i in range(NS):
            bm.faces.new((rings[j][i], rings[j][(i + 1) % NS], rings[j + 1][(i + 1) % NS], rings[j + 1][i]))
    for i in range(NS):
        bm.faces.new((rings[NR - 1][i], rings[NR - 1][(i + 1) % NS], tipv))
        bm.faces.new((rings[0][(i + 1) % NS], rings[0][i], basev))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    q = Vector((0, 0, 1)).rotation_difference((tip - base).normalized())
    bmesh.ops.rotate(bm, verts=bm.verts, cent=(0, 0, 0), matrix=q.to_matrix())
    bmesh.ops.translate(bm, verts=bm.verts, vec=base)
    me = bpy.data.meshes.new('ear')
    bm.to_mesh(me); bm.free()
    parts.append(link(bpy.data.objects.new('ear', me)))

# join
for o in bpy.context.scene.objects:
    o.select_set(False)
for o in parts:
    o.select_set(True)
bpy.context.view_layer.objects.active = parts[0]
with bpy.context.temp_override(active_object=parts[0], selected_editable_objects=parts):
    bpy.ops.object.join()
body = parts[0]
body.name = 'CatBody'
body.data.name = 'CatBody'

# ---------------------------------------------------------------- remesh / smooth / decimate
m = body.modifiers.new('remesh', 'REMESH')
m.mode = 'VOXEL'; m.voxel_size = VOXEL; m.adaptivity = 0.0
apply_modifiers(body)
m = body.modifiers.new('smooth', 'LAPLACIANSMOOTH')
m.iterations = 6; m.lambda_factor = 0.6; m.lambda_border = 0.0
m.use_volume_preserve = True; m.use_normalized = True
apply_modifiers(body)
ntri = sum(len(p.vertices) - 2 for p in body.data.polygons)
print('tris before decimate', ntri)
m = body.modifiers.new('decimate', 'DECIMATE')
m.decimate_type = 'COLLAPSE'; m.ratio = TARGET_TRIS / ntri; m.use_symmetry = True; m.symmetry_axis = 'X'
apply_modifiers(body)

# ---------------------------------------------------------------- normalise height / floor
me = body.data
zs = [v.co.z for v in me.vertices]
zmin, zmax = min(zs), max(zs)
k = HEIGHT / (zmax - zmin)
for v in me.vertices:
    v.co.z -= zmin
    v.co *= k
me.update()
for p in me.polygons:
    p.use_smooth = True
ntri = sum(len(p.vertices) - 2 for p in me.polygons)
xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]
print('CatBody tris', ntri, 'scale k', k, 'dims', max(xs) - min(xs), max(ys) - min(ys), HEIGHT, 'ymin', min(ys), 'ymax', max(ys))

body['design'] = json.dumps(D)
body['design_k'] = k
body['design_zmin'] = zmin
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'stage_mesh.blend'))
print('SAVED stage_mesh')
