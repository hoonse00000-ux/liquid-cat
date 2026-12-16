"""cat_build.py -- realistic black cat with yellow eyes, rig and full animation.

Public API:  build_and_animate_cat() -> dict(rig=..., body=..., eyes=[...], objects=[...])
See SPEC.md for the binding contract (coordinates, names, timeline).
"""
import bpy, bmesh, math, os
import numpy as np
from mathutils import Vector, Matrix, Quaternion

# ---------------------------------------------------------------- constants
GLASS_X, GLASS_Y = 0.90, 0.0
RIM_Z = 0.28
INNER_R = 0.115
X_START, X_STOP = -0.90, 0.45
STRIDE = 0.24
DUTY = 0.58
WALK_END = 100          # root reaches X_STOP
HIDE_FRAME = 168
LAST_FRAME = 168
POOL_S = 0.2            # vertical compression of cat material once it pools in the glass

COL_NAME = "Cat"
D = math.radians


def clamp(x, a, b):
    return a if x < a else b if x > b else x


def smooth(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def env(f, keys):
    """smoothstep-interpolated piecewise curve through (frame, value) keys"""
    if f <= keys[0][0]:
        return keys[0][1]
    for (f0, v0), (f1, v1) in zip(keys, keys[1:]):
        if f <= f1:
            return v0 + (v1 - v0) * smooth(f0, f1, f)
    return keys[-1][1]


def lerp(a, b, t):
    return a + (b - a) * t


# ---------------------------------------------------------------- skeleton (rest, root frame, faces +X)
YF, YH = 0.034, 0.036
BONES = [  # name, head, tail, parent, connected, deform
    ("root", (0, 0, 0), (0, 0.12, 0), None, False, False),
    ("spine1", (-0.165, 0, 0.188), (-0.06, 0, 0.185), "root", False, True),
    ("spine2", (-0.06, 0, 0.185), (0.03, 0, 0.19), "spine1", True, True),
    ("spine3", (0.03, 0, 0.19), (0.12, 0, 0.198), "spine2", True, True),
    ("neck", (0.12, 0, 0.198), (0.183, 0, 0.255), "spine3", True, True),
    ("head", (0.183, 0, 0.255), (0.258, 0, 0.262), "neck", True, True),
]
TAIL_N = 6
_t0, _t1 = Vector((-0.185, 0, 0.192)), Vector((-0.46, 0, 0.17))
for i in range(TAIL_N):
    a = _t0.lerp(_t1, i / TAIL_N)
    b = _t0.lerp(_t1, (i + 1) / TAIL_N)
    BONES.append(("tail%d" % (i + 1), tuple(a), tuple(b),
                  "spine1" if i == 0 else "tail%d" % i, i > 0, True))
for s, sg in (("L", 1), ("R", -1)):
    yf, yh = YF * sg, YH * sg
    BONES += [
        ("scapula." + s, (0.095, 0.028 * sg, 0.228), (0.12, yf, 0.175), "spine3", False, True),
        ("upperarm." + s, (0.12, yf, 0.175), (0.085, yf, 0.115), "scapula." + s, True, True),
        ("forearm." + s, (0.085, yf, 0.115), (0.09, yf, 0.035), "upperarm." + s, True, True),
        ("fmeta." + s, (0.09, yf, 0.035), (0.10, yf, 0.012), "forearm." + s, True, True),
        ("IK_fpaw." + s, (0.10, yf, 0.012), (0.10, yf + 0.03, 0.012), "root", False, False),
        ("IK_fwrist." + s, (0.09, yf, 0.035), (0.09, yf + 0.03, 0.035), "root", False, False),
        ("pole_elbow." + s, (-0.02, yf, 0.12), (-0.02, yf + 0.03, 0.12), "root", False, False),
        ("fpaw." + s, (0.10, yf, 0.012), (0.128, yf, 0.006), "IK_fpaw." + s, False, True),
        ("thigh." + s, (-0.155, yh, 0.178), (-0.118, yh, 0.11), "spine1", False, True),
        ("shin." + s, (-0.118, yh, 0.11), (-0.186, yh, 0.066), "thigh." + s, True, True),
        ("hmeta." + s, (-0.186, yh, 0.066), (-0.170, yh, 0.012), "shin." + s, True, True),
        ("IK_hpaw." + s, (-0.170, yh, 0.012), (-0.170, yh + 0.03, 0.012), "root", False, False),
        ("IK_hock." + s, (-0.186, yh, 0.066), (-0.186, yh + 0.03, 0.066), "root", False, False),
        ("pole_knee." + s, (0.02, yh, 0.11), (0.02, yh + 0.03, 0.11), "root", False, False),
        ("hpaw." + s, (-0.170, yh, 0.012), (-0.143, yh, 0.006), "IK_hpaw." + s, False, True),
    ]
BONE = {b[0]: b for b in BONES}


def bvec(name, which):
    return Vector(BONE[name][1 if which == "head" else 2])


L_META = (bvec("hmeta.L", "tail") - bvec("hmeta.L", "head")).length
L_CARP = (bvec("fmeta.L", "tail") - bvec("fmeta.L", "head")).length

# bone "thickness" for weighting (distance normalisation)
BONE_RADIUS = {"spine1": 0.055, "spine2": 0.052, "spine3": 0.055, "neck": 0.035, "head": 0.04,
               "scapula": 0.03, "upperarm": 0.022, "forearm": 0.016, "fmeta": 0.012, "fpaw": 0.014,
               "thigh": 0.03, "shin": 0.02, "hmeta": 0.012, "hpaw": 0.014}
for i in range(TAIL_N):
    BONE_RADIUS["tail%d" % (i + 1)] = 0.014 - 0.0008 * i

EYE_R = 0.0105
EYE_POS = {"L": Vector((0.2318, 0.0200, 0.2830)), "R": Vector((0.2318, -0.0200, 0.2830))}


# ---------------------------------------------------------------- helpers
def _link(obj, col):
    col.objects.link(obj)
    return obj


def _get_collection():
    col = bpy.data.collections.get(COL_NAME)
    if col is None:
        col = bpy.data.collections.new(COL_NAME)
        bpy.context.scene.collection.children.link(col)
    return col


# ---------------------------------------------------------------- materials
def _principled(nt):
    for n in nt.nodes:
        if n.type == 'BSDF_PRINCIPLED':
            return n
    return nt.nodes.new("ShaderNodeBsdfPrincipled")


USE_FUR = True     # particle hair (realistic look)
SOFT = False       # soft, clean, less-realistic coat: no hair-strand bump, gentle sheen
POUR_V2 = False    # funnel into the glass + floppy tail/hind legs during the pour


def make_fur_material():
    m = bpy.data.materials.new("CatFur")
    m.use_nodes = True
    nt = m.node_tree
    p = _principled(nt)
    p.inputs["Base Color"].default_value = (0.014, 0.013, 0.013, 1)
    p.inputs["Roughness"].default_value = 0.5
    p.inputs["Specular IOR Level"].default_value = 0.35
    p.inputs["Sheen Weight"].default_value = 0.25
    p.inputs["Sheen Roughness"].default_value = 0.3
    p.inputs["Sheen Tint"].default_value = (0.16, 0.15, 0.145, 1)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    # stretch noise along body to imitate hair strands
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 4.0, 4.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nz = nt.nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 220.0
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.7
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.0008
    nt.links.new(nz.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    # very subtle colour variation
    nz2 = nt.nodes.new("ShaderNodeTexNoise")
    nz2.inputs["Scale"].default_value = 25.0
    nt.links.new(tc.outputs["Object"], nz2.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.010, 0.0095, 0.0095, 1)
    ramp.color_ramp.elements[1].color = (0.022, 0.020, 0.019, 1)
    nt.links.new(nz2.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], p.inputs["Base Color"])
    # "LiquidFactor" (0 = fur, 1 = glossy black ink) -- animated during the pour
    lf = nt.nodes.new("ShaderNodeValue")
    lf.name = lf.label = "LiquidFactor"
    lf.outputs[0].default_value = 0.0
    L = nt.links

    def mth(op, a, b):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]
    F = lf.outputs[0]
    inv = mth('SUBTRACT', 1.0, F)
    L.new(mth('ADD', 0.5, mth('MULTIPLY', F, -0.44)), p.inputs["Roughness"])
    L.new(mth('MULTIPLY', inv, 0.25), p.inputs["Sheen Weight"])
    L.new(F, p.inputs["Coat Weight"])
    p.inputs["Coat Roughness"].default_value = 0.03
    L.new(mth('MULTIPLY', inv, 0.35), bump.inputs["Strength"])
    L.new(mth('ADD', 0.35, mth('MULTIPLY', F, 0.25)), p.inputs["Specular IOR Level"])
    if SOFT:
        # smooth velvety black: no strand bump, soft cool sheen that reads the form, slight satin
        for lk in list(bump.inputs["Strength"].links):
            L.remove(lk)
        bump.inputs["Strength"].default_value = 0.0
        ramp.color_ramp.elements[0].color = (0.010, 0.0095, 0.0105, 1)
        ramp.color_ramp.elements[1].color = (0.014, 0.013, 0.014, 1)
        p.inputs["Sheen Tint"].default_value = (0.30, 0.31, 0.36, 1)
        p.inputs["Sheen Roughness"].default_value = 0.4
        L.new(mth('MULTIPLY', inv, 0.32), p.inputs["Sheen Weight"])
        L.new(mth('ADD', 0.40, mth('MULTIPLY', F, -0.34)), p.inputs["Roughness"])
        L.new(mth('ADD', 0.12, mth('MULTIPLY', F, 0.88)), p.inputs["Coat Weight"])
        p.inputs["Coat Roughness"].default_value = 0.05
    return m


def make_simple_material(name, color, rough, sheen=0.0, spec=0.5):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = _principled(m.node_tree)
    p.inputs["Base Color"].default_value = color
    p.inputs["Roughness"].default_value = rough
    p.inputs["Sheen Weight"].default_value = sheen
    p.inputs["Specular IOR Level"].default_value = spec
    return m


def make_eye_material():
    """Unit sphere, local +Z = gaze, +Y = up.  Amber-yellow iris, vertical slit pupil, glossy cornea."""
    m = bpy.data.materials.new("CatEye")
    m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    p = _principled(nt)
    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])

    def math(op, a, b=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                L.new(v, n.inputs[i])
        return n.outputs[0]

    x, y, z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    rho = math('SQRT', math('ADD', math('MULTIPLY', x, x), math('MULTIPLY', y, y)))
    IRIS = 0.80   # radius (in sphere units) of the iris disc seen from the front
    rn = math('DIVIDE', rho, IRIS)                     # 0 centre .. 1 limbus
    front = math('GREATER_THAN', z, 0.0)
    iris_mask = math('MULTIPLY', front, math('LESS_THAN', rn, 1.0))
    # pupil: vertical slit  |x| < w * sqrt(1 - (y/h)^2)
    W, H = 0.085, 0.66
    yy = math('DIVIDE', y, H)
    prof = math('SQRT', math('MAXIMUM', math('SUBTRACT', 1.0, math('MULTIPLY', yy, yy)), 0.0))
    halfw = math('MULTIPLY', prof, W)
    pupil = math('MULTIPLY', front, math('LESS_THAN', math('ABSOLUTE', x), halfw))
    # iris colour ramp from centre to limbus
    ramp = N.new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.0
    cr.elements[0].color = (0.85, 0.42, 0.03, 1)     # warm amber near pupil
    e = cr.elements.new(0.35); e.color = (0.95, 0.70, 0.06, 1)
    e = cr.elements.new(0.78); e.color = (0.80, 0.72, 0.08, 1)  # yellow / slight green
    e = cr.elements.new(0.93); e.color = (0.35, 0.25, 0.02, 1)
    cr.elements[1].position = 1.0
    cr.elements[1].color = (0.05, 0.035, 0.01, 1)     # dark limbal ring
    L.new(rn, ramp.inputs["Fac"])
    # radial fibre streaks
    ang = math('ARCTAN2', y, x)
    cmb = N.new("ShaderNodeCombineXYZ")
    L.new(math('MULTIPLY', ang, 6.0), cmb.inputs[0])
    L.new(math('MULTIPLY', rn, 1.5), cmb.inputs[1])
    nz = N.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 4.0
    L.new(cmb.outputs[0], nz.inputs["Vector"])
    streak = math('ADD', 0.7, math('MULTIPLY', nz.outputs["Fac"], 0.6))
    mix_s = N.new("ShaderNodeMix"); mix_s.data_type = 'RGBA'; mix_s.blend_type = 'MULTIPLY'
    mix_s.inputs[0].default_value = 1.0
    L.new(ramp.outputs["Color"], mix_s.inputs[6])
    gray = N.new("ShaderNodeCombineColor")
    L.new(streak, gray.inputs[0]); L.new(streak, gray.inputs[1]); L.new(streak, gray.inputs[2])
    L.new(gray.outputs[0], mix_s.inputs[7])
    # compose: back of eye dark -> iris -> pupil black
    mix_i = N.new("ShaderNodeMix"); mix_i.data_type = 'RGBA'
    L.new(iris_mask, mix_i.inputs[0])
    mix_i.inputs[6].default_value = (0.02, 0.015, 0.01, 1)
    L.new(mix_s.outputs[2], mix_i.inputs[7])
    mix_p = N.new("ShaderNodeMix"); mix_p.data_type = 'RGBA'
    L.new(pupil, mix_p.inputs[0])
    L.new(mix_i.outputs[2], mix_p.inputs[6])
    mix_p.inputs[7].default_value = (0.0, 0.0, 0.0, 1)
    L.new(mix_p.outputs[2], p.inputs["Base Color"])
    p.inputs["Roughness"].default_value = 0.35
    p.inputs["Coat Weight"].default_value = 1.0
    p.inputs["Coat Roughness"].default_value = 0.02
    p.inputs["Coat IOR"].default_value = 1.376
    p.inputs["Specular IOR Level"].default_value = 0.6
    # faint emission so the yellow reads in a dark scene
    L.new(mix_p.outputs[2], p.inputs["Emission Color"])
    em = math('MULTIPLY', math('SUBTRACT', iris_mask, pupil), 0.6)
    L.new(em, p.inputs["Emission Strength"])
    return m


# ---------------------------------------------------------------- body (metaballs)
def _blob(mb, co, half, rot=None, s=2.0, neg=False, thr=0.6):
    k = math.sqrt(1.0 - (thr / s) ** (1.0 / 3.0))
    m = max(half)
    el = mb.elements.new()
    el.type = 'ELLIPSOID'
    el.co = co
    el.radius = m / k
    el.size_x, el.size_y, el.size_z = half[0] / m, half[1] / m, half[2] / m
    el.stiffness = s
    el.use_negative = neg
    if rot is not None:
        el.rotation = rot
    return el


def _limb(mb, a, b, ra, rb, n=4, flat=1.0, s=2.0, shrink=0.78):
    """chain of ellipsoids from a to b with radius tapering ra->rb (flat scales the y radius)"""
    a, b = Vector(a), Vector(b)
    d = b - a
    q = Vector((1, 0, 0)).rotation_difference(d.normalized())
    step = d.length / n
    for i in range(n + 1):
        t = i / n
        r = lerp(ra, rb, t) * shrink
        c = a + d * t
        _blob(mb, c, (max(step * 0.9, r), r * flat, r), rot=q, s=s)


def build_body_mesh(col):
    mb = bpy.data.metaballs.new("CatMetaData")
    mb.resolution = 0.0032
    mb.render_resolution = 0.0032
    mb.threshold = 0.6
    obj = _link(bpy.data.objects.new("CatMetaTmp", mb), col)

    # --- torso
    _blob(mb, (0.050, 0, 0.172), (0.082, 0.056, 0.060))          # rib cage
    _blob(mb, (0.088, 0, 0.148), (0.042, 0.034, 0.030), s=1.5)    # sternum / chest keel
    for sg in (1, -1):
        _blob(mb, (0.098, 0.029 * sg, 0.203), (0.040, 0.022, 0.030), s=1.5)   # scapula / shoulder
    _blob(mb, (-0.045, 0, 0.176), (0.066, 0.046, 0.042))          # waist
    _blob(mb, (-0.072, 0, 0.148), (0.042, 0.032, 0.022), s=1.3)   # belly pouch
    _blob(mb, (-0.122, 0, 0.180), (0.066, 0.056, 0.056))          # pelvis / haunch
    _blob(mb, (-0.160, 0, 0.190), (0.040, 0.046, 0.040), s=1.6)   # rump
    # --- neck (cats have a thick, furry neck)
    _limb(mb, (0.120, 0, 0.192), (0.180, 0, 0.250), 0.050, 0.040, n=3, s=1.6, shrink=0.8)
    _blob(mb, (0.152, 0, 0.182), (0.040, 0.034, 0.034), s=1.3)    # throat / ruff
    # --- head
    _blob(mb, (0.200, 0, 0.278), (0.043, 0.042, 0.037))           # cranium
    for sg in (1, -1):
        _blob(mb, (0.216, 0.024 * sg, 0.262), (0.024, 0.018, 0.019), s=1.6)  # cheeks / zygomatic
        _blob(mb, (0.249, 0.0105 * sg, 0.2545), (0.0105, 0.0105, 0.0095), s=1.6)  # whisker pads
        _blob(mb, (0.229, 0.019 * sg, 0.2915), (0.012, 0.012, 0.008), s=1.4)  # brow ridge
    _blob(mb, (0.240, 0, 0.258), (0.020, 0.020, 0.015), s=1.6)    # muzzle
    _blob(mb, (0.237, 0, 0.2435), (0.013, 0.011, 0.008), s=1.5)   # chin
    _blob(mb, (0.240, 0, 0.276), (0.020, 0.012, 0.010), s=1.5)    # nose bridge
    _blob(mb, (0.2545, 0, 0.2655), (0.0065, 0.0075, 0.0055), s=1.8)  # nose leather
    for s, sg in (("L", 1), ("R", -1)):
        e = EYE_POS[s]
        _blob(mb, tuple(e + Vector((0.003, 0.0012 * (1 if s == "L" else -1), 0.0))), (0.0105, 0.0108, 0.0098), s=2.0, neg=True)
    # --- legs
    for sg in (1, -1):
        yf, yh = YF * sg, YH * sg
        # front
        _limb(mb, (0.118, yf * 0.9, 0.182), (0.086, yf, 0.116), 0.033, 0.025, n=3, flat=0.68)   # upper arm
        _blob(mb, (0.088, yf, 0.100), (0.018, 0.0135, 0.024), s=1.6)                           # forearm muscle
        _limb(mb, (0.086, yf, 0.112), (0.090, yf, 0.036), 0.0195, 0.0125, n=5, flat=0.85)        # forearm
        _limb(mb, (0.090, yf, 0.036), (0.100, yf, 0.014), 0.0115, 0.011, n=2)                  # metacarpus
        _blob(mb, (0.111, yf, 0.011), (0.020, 0.0145, 0.0105), s=1.8)                         # paw
        # hind
        _limb(mb, (-0.152, yh * 0.85, 0.184), (-0.119, yh, 0.112), 0.054, 0.034, n=4, flat=0.5)  # thigh
        _blob(mb, (-0.110, yh * 0.80, 0.140), (0.040, 0.026, 0.030), s=1.4)                       # quadriceps
        _blob(mb, (-0.098, yh * 0.75, 0.142), (0.035, 0.024, 0.026), s=1.2)                       # flank / stifle fold
        _limb(mb, (-0.119, yh, 0.110), (-0.182, yh, 0.069), 0.029, 0.013, n=4, flat=0.68)         # shin
        _blob(mb, (-0.150, yh, 0.098), (0.022, 0.014, 0.017), s=1.5)                             # calf
        _blob(mb, (-0.192, yh, 0.071), (0.008, 0.008, 0.010), s=1.8)                             # heel point
        _limb(mb, (-0.186, yh, 0.067), (-0.170, yh, 0.014), 0.0110, 0.0105, n=3)                  # metatarsus
        _blob(mb, (-0.158, yh, 0.011), (0.021, 0.0145, 0.0105), s=1.8)                         # paw
    # --- tail
    n = 30
    tq = Vector((1, 0, 0)).rotation_difference((_t1 - _t0).normalized())
    step = (_t1 - _t0).length / n
    for i in range(n + 1):
        t = i / n
        c = _t0.lerp(_t1, t) + Vector((0.01 * (1 - t), 0, 0))
        r = lerp(0.0140, 0.0072, t ** 0.9) * (1.0 - 0.25 * smooth(0.93, 1.0, t))
        _blob(mb, tuple(c), (step * 1.5, r * 0.70, r * 0.70), rot=tq, s=2.0)

    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(obj.evaluated_get(dg))
    bpy.data.objects.remove(obj)
    bpy.data.metaballs.remove(mb)

    # smooth the marching-cubes result a little
    tmp = _link(bpy.data.objects.new("CatSmoothTmp", me), col)
    sm = tmp.modifiers.new("smooth", 'SMOOTH')
    sm.factor = 0.6
    sm.iterations = 4
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    me2 = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    bpy.data.meshes.remove(me)
    return me2


def ear_geometry(sg):
    """thin, slightly cupped triangular ear. returns verts, faces, inner-face flags"""
    base = Vector((0.192, 0.0255 * sg, 0.297))
    U = Vector((0.06, 0.42 * sg, 1.0)).normalized()          # up, tilted outward
    Nf = Vector((1.0, 0.62 * sg, 0.0))                          # opening direction
    Nf = (Nf - U * Nf.dot(U)).normalized()
    S = U.cross(Nf).normalized()                               # across the ear
    Hh, W = 0.043, 0.038
    nu, nv = 9, 10
    verts, faces, inner = [], [], []
    grid = {}
    for side in (0, 1):      # 0 = front (inner), 1 = back
        for j in range(nv + 1):
            v = -0.18 + 1.18 * j / nv
            vv = max(v, 0.0)
            w = W * (1.0 - vv) ** 0.85 * (1 + 0.18 * math.sin(math.pi * min(vv, 1)))
            th = lerp(0.0028, 0.0010, vv)
            for i in range(nu + 1):
                t = -1 + 2 * i / nu
                cup = 0.013 * (1 - t * t) * (1 - 0.6 * vv)     # middle recessed
                rim_roll = 0.002 * t * t                        # edges curl forward
                p = base + U * (Hh * v) + S * (t * w * 0.5) - Nf * cup + Nf * rim_roll
                p = p - Nf * (th if side else 0.0)
                grid[(side, j, i)] = len(verts)
                verts.append(tuple(p))
    for j in range(nv):
        for i in range(nu):
            a, b, c, d = (grid[(0, j, i)], grid[(0, j, i + 1)], grid[(0, j + 1, i + 1)], grid[(0, j + 1, i)])
            f = (a, b, c, d) if sg > 0 else (d, c, b, a)
            faces.append(f); inner.append(True)
            a, b, c, d = (grid[(1, j, i)], grid[(1, j, i + 1)], grid[(1, j + 1, i + 1)], grid[(1, j + 1, i)])
            f = (d, c, b, a) if sg > 0 else (a, b, c, d)
            faces.append(f); inner.append(False)
    # rims (left/right edges + top)
    for j in range(nv):
        for i in (0, nu):
            a, b = grid[(0, j, i)], grid[(0, j + 1, i)]
            c, d = grid[(1, j + 1, i)], grid[(1, j, i)]
            f = (a, b, c, d) if (i == 0) == (sg > 0) else (d, c, b, a)
            faces.append(f); inner.append(False)
    for i in range(nu):
        a, b = grid[(0, nv, i)], grid[(0, nv, i + 1)]
        c, d = grid[(1, nv, i + 1)], grid[(1, nv, i)]
        f = (d, c, b, a) if sg > 0 else (a, b, c, d)
        faces.append(f); inner.append(False)
    return verts, faces, inner


def build_cat_mesh(col):
    me = build_body_mesh(col)
    bm = bmesh.new()
    bm.from_mesh(me)
    n_body = len(bm.verts)
    ear_verts = []
    inner_faces = []
    for sg in (1, -1):
        verts, faces, inner = ear_geometry(sg)
        nv = [bm.verts.new(v) for v in verts]
        ear_verts += nv
        for f, inn in zip(faces, inner):
            try:
                face = bm.faces.new([nv[k] for k in f])
            except ValueError:
                continue
            if inn:
                inner_faces.append(face)
    # subdivide ears for smooth silhouette
    ear_edges = list({e for v in ear_verts for e in v.link_edges})
    res = bmesh.ops.subdivide_edges(bm, edges=ear_edges, cuts=1, use_grid_fill=True, smooth=0.6)
    bm.verts.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    # material indices: 0 fur, 1 inner ear, 2 nose leather
    ear_set = set(range(n_body, len(bm.verts)))
    nose = Vector((0.2585, 0, 0.2665))
    inner_dir = {}
    for f in bm.faces:
        c = f.calc_center_median()
        if f.verts[0].index >= n_body:
            # inner ear face: normal points to the opening direction (+x-ish)
            if f.normal.x > 0.35 and c.z > 0.30:
                f.material_index = 1
        elif (c - nose).length < 0.0085 and c.x > 0.2535 and c.z > 0.2595:
            f.material_index = 2
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.name = "CatBody"
    return me, ear_set


# ---------------------------------------------------------------- eyes
def build_eye(col, side, mat):
    me = bpy.data.meshes.new("CatEye." + side)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=20, radius=1.0)
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    ob = _link(bpy.data.objects.new("CatEye." + side, me), col)
    sg = 1 if side == "L" else -1
    z = Vector((math.cos(D(14)), math.sin(D(14)) * sg, -0.05)).normalized()
    up = Vector((0, 0, 1))
    x = up.cross(z).normalized()
    y = z.cross(x)
    R = Matrix((x, y, z)).transposed()
    ob.matrix_world = Matrix.Translation(EYE_POS[side]) @ R.to_4x4() @ Matrix.Scale(EYE_R, 4)
    return ob


def build_whiskers(col):
    cu = bpy.data.curves.new("CatWhiskers", 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = 0.0002
    cu.bevel_resolution = 1
    cu.resolution_u = 6
    for sg in (1, -1):
        for k in range(5):
            root = Vector((0.250, (0.012 + 0.0015 * (k % 2)) * sg, 0.2575 - 0.0028 * k))
            out = Vector((0.25 - 0.5 * k / 4, 1.0 * sg, -0.08 - 0.12 * k)).normalized()
            Ln = 0.065 - 0.004 * k
            sp = cu.splines.new('BEZIER')
            sp.bezier_points.add(1)
            p0, p1 = sp.bezier_points
            p0.co = root
            p1.co = root + out * Ln + Vector((0, 0, -0.012))
            p0.handle_left_type = p0.handle_right_type = 'AUTO'
            p1.handle_left_type = p1.handle_right_type = 'AUTO'
            p0.radius, p1.radius = 1.0, 0.3
    ob = _link(bpy.data.objects.new("CatWhiskers", cu), col)
    m = make_simple_material("CatWhisker", (0.22, 0.21, 0.20, 1), 0.35)
    cu.materials.append(m)
    return ob


# ---------------------------------------------------------------- rig
def build_rig(col):
    arm = bpy.data.armatures.new("CatRig")
    arm.display_type = 'STICK'
    rig = _link(bpy.data.objects.new("CatRig", arm), col)
    rig.show_in_front = True
    vl = bpy.context.view_layer
    vl.update()
    for o in list(vl.objects):
        if o is not None:
            o.select_set(False)
    vl.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    eb = arm.edit_bones
    for name, h, t, parent, conn, deform in BONES:
        b = eb.new(name)
        b.head, b.tail = h, t
        b.roll = 0.0
        b.use_deform = deform
    for name, h, t, parent, conn, deform in BONES:
        if parent:
            eb[name].parent = eb[parent]
            eb[name].use_connect = conn
    bpy.ops.object.mode_set(mode='OBJECT')
    for pb in rig.pose.bones:
        pb.rotation_mode = 'QUATERNION'
    # constraints
    for s in ("L", "R"):
        c = rig.pose.bones["forearm." + s].constraints.new('IK')
        c.target, c.subtarget = rig, "IK_fwrist." + s
        c.pole_target, c.pole_subtarget = rig, "pole_elbow." + s
        c.chain_count = 2
        c = rig.pose.bones["shin." + s].constraints.new('IK')
        c.target, c.subtarget = rig, "IK_hock." + s
        c.pole_target, c.pole_subtarget = rig, "pole_knee." + s
        c.chain_count = 2
        c = rig.pose.bones["fmeta." + s].constraints.new('DAMPED_TRACK')
        c.target, c.subtarget = rig, "IK_fpaw." + s
        c = rig.pose.bones["hmeta." + s].constraints.new('DAMPED_TRACK')
        c.target, c.subtarget = rig, "IK_hpaw." + s
    _calibrate_poles(rig)
    return rig


def _calibrate_poles(rig):
    """pick pole_angle that reproduces the rest pose exactly"""
    vl = bpy.context.view_layer
    for s in ("L", "R"):
        for bone, parent in (("forearm." + s, "upperarm." + s), ("shin." + s, "thigh." + s)):
            c = rig.pose.bones[bone].constraints[0]
            best = None
            for k in range(72):
                a = -math.pi + k * math.pi / 36
                c.pole_angle = a
                vl.update()
                err = 0.0
                for bn in (bone, parent):
                    pb = rig.pose.bones[bn]
                    err += (pb.matrix.to_3x3() - pb.bone.matrix_local.to_3x3()).median_scale if False else \
                        sum((pb.matrix.col[i].to_3d() - pb.bone.matrix_local.col[i].to_3d()).length for i in range(3))
                if best is None or err < best[0]:
                    best = (err, a)
            c.pole_angle = best[1]
            vl.update()


# ---------------------------------------------------------------- skinning
def _seg_dist(P, a, b):
    ab = b - a
    t = np.clip(((P - a) @ ab) / max(ab @ ab, 1e-12), 0.0, 1.0)
    proj = a + t[:, None] * ab[None, :]
    return np.linalg.norm(P - proj, axis=1)


def skin(body, rig, ear_set):
    me = body.data
    P = np.array([v.co for v in me.vertices])
    names = [b[0] for b in BONES if b[5]]
    W = np.zeros((len(P), len(names)))
    y = P[:, 1]
    for j, n in enumerate(names):
        a, b = np.array(BONE[n][1]), np.array(BONE[n][2])
        base = n.split(".")[0]
        r = BONE_RADIUS.get(base, 0.03)
        d = _seg_dist(P, a, b) / r
        w = 1.0 / (d ** 5 + 0.02)
        if n.endswith(".L"):
            w *= np.clip((y + 0.004) / 0.012, 0, 1)
        elif n.endswith(".R"):
            w *= np.clip((-y + 0.004) / 0.012, 0, 1)
        if base in ("forearm", "fmeta", "fpaw", "shin", "hmeta", "hpaw"):
            # lower legs never influence the torso
            w *= np.clip((0.13 - P[:, 2]) / 0.02, 0, 1)
        if base.startswith("tail"):
            w *= np.clip((-0.17 - P[:, 0]) / 0.02, 0, 1)
        if base == "head":
            w *= np.clip((P[:, 0] - 0.165) / 0.02, 0, 1)
        W[:, j] = w
    # keep 4 strongest
    idx = np.argsort(-W, axis=1)
    keep = np.zeros_like(W, dtype=bool)
    rows = np.arange(len(P))[:, None]
    keep[rows, idx[:, :4]] = True
    W = np.where(keep, W, 0)
    W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-12)
    W[W < 0.01] = 0
    W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-12)
    ear = np.array(sorted(ear_set), dtype=int)
    if len(ear):
        W[ear] = 0
        W[ear, names.index("head")] = 1.0
    for j, n in enumerate(names):
        vg = body.vertex_groups.new(name=n)
        nz = np.nonzero(W[:, j])[0]
        for i in nz:
            vg.add([int(i)], float(W[i, j]), 'REPLACE')
    mod = body.modifiers.new("Armature", 'ARMATURE')
    mod.object = rig
    body.parent = rig


# ---------------------------------------------------------------- pour/melt geometry nodes
def build_pour_nodegroup():
    ng = bpy.data.node_groups.new("CatPour", 'GeometryNodeTree')
    ng.interface.new_socket("Geometry", in_out='INPUT', socket_type='NodeSocketGeometry')
    ng.interface.new_socket("Geometry", in_out='OUTPUT', socket_type='NodeSocketGeometry')
    N, Lk = ng.nodes, ng.links
    gi = N.new("NodeGroupInput")
    go = N.new("NodeGroupOutput")
    fac = N.new("ShaderNodeValue")
    fac.name = fac.label = "PourFactor"
    fac.outputs[0].default_value = 0.0
    selfo = N.new("GeometryNodeSelfObject")
    oi = N.new("GeometryNodeObjectInfo")
    oi.transform_space = 'ORIGINAL'
    Lk.new(selfo.outputs[0], oi.inputs["Object"])
    inv = N.new("FunctionNodeInvertMatrix")
    Lk.new(oi.outputs["Transform"], inv.inputs[0])
    pos = N.new("GeometryNodeInputPosition")
    tw = N.new("FunctionNodeTransformPoint")
    Lk.new(pos.outputs[0], tw.inputs["Vector"])
    Lk.new(oi.outputs["Transform"], tw.inputs["Transform"])
    sep = N.new("ShaderNodeSeparateXYZ")
    Lk.new(tw.outputs[0], sep.inputs[0])

    def m(op, a, b=None, c=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b, c)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Lk.new(v, n.inputs[i])
        return n.outputs[0]

    X, Y, Z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    # Pool model: material that falls below the moving "lead" level piles up on the glass floor,
    # compressed by POOL_S in z and spread radially (area ~ 1/POOL_S) inside the inner radius.
    zr, zf, R, S = 0.262, 0.026, 0.103, POOL_S
    lead = N.new("ShaderNodeValue")
    lead.name = lead.label = "PourLead"
    lead.outputs[0].default_value = 10.0
    ZL = lead.outputs[0]
    dx = m('SUBTRACT', X, GLASS_X)
    dy = m('SUBTRACT', Y, GLASS_Y)
    r = m('ADD', m('SQRT', m('ADD', m('MULTIPLY', dx, dx), m('MULTIPLY', dy, dy))), 1e-6)
    pz = m('ADD', zf, m('MULTIPLY', m('MAXIMUM', m('SUBTRACT', Z, ZL), 0.0), S))
    zc = m('SMOOTH_MAX', Z, pz, 0.015)
    zc = m('MAXIMUM', zc, zf + 0.002)
    poolw = m('MINIMUM', m('MAXIMUM', m('ADD', m('DIVIDE', m('SUBTRACT', pz, Z), 0.04), 0.5), 0.0), 1.0)
    gain = m('ADD', 1.0, m('MULTIPLY', poolw, 1.0 / math.sqrt(S) - 1.0))
    r0 = r
    funnel = None
    if POUR_V2:
        # funnel: above the rim the body is drawn in toward the glass axis, more strongly near the rim,
        # so the cat streams into the mouth of the glass instead of sliding down as a stiff statue
        funnel = N.new("ShaderNodeValue")
        funnel.name = funnel.label = "Funnel"
        funnel.outputs[0].default_value = 0.0
        u = m('MINIMUM', m('MAXIMUM', m('DIVIDE', m('SUBTRACT', zr + 0.30, Z), 0.28), 0.0), 1.0)
        u = m('MULTIPLY', m('MULTIPLY', u, u), m('SUBTRACT', 3.0, m('MULTIPLY', u, 2.0)))
        r = m('MULTIPLY', r, m('SUBTRACT', 1.0, m('MULTIPLY', u, funnel.outputs[0])))
    rt = m('MULTIPLY', m('TANH', m('DIVIDE', m('MULTIPLY', r, gain), R)), R)
    t = m('MINIMUM', m('MAXIMUM', m('DIVIDE', m('SUBTRACT', zr + 0.05, Z), 0.08), 0.0), 1.0)
    w = m('MULTIPLY', m('MULTIPLY', t, t), m('SUBTRACT', 3.0, m('MULTIPLY', t, 2.0)))
    rf = m('ADD', r, m('MULTIPLY', m('SUBTRACT', rt, r), w))
    sc = m('DIVIDE', rf, r0)
    nx = m('ADD', GLASS_X, m('MULTIPLY', dx, sc))
    ny = m('ADD', GLASS_Y, m('MULTIPLY', dy, sc))
    F = fac.outputs[0]
    fx = m('ADD', X, m('MULTIPLY', m('SUBTRACT', nx, X), F))
    fy = m('ADD', Y, m('MULTIPLY', m('SUBTRACT', ny, Y), F))
    fz = m('ADD', Z, m('MULTIPLY', m('SUBTRACT', zc, Z), F))
    cmb = N.new("ShaderNodeCombineXYZ")
    Lk.new(fx, cmb.inputs[0]); Lk.new(fy, cmb.inputs[1]); Lk.new(fz, cmb.inputs[2])
    tb = N.new("FunctionNodeTransformPoint")
    Lk.new(cmb.outputs[0], tb.inputs["Vector"])
    Lk.new(inv.outputs[0], tb.inputs["Transform"])
    def enabled_input(node, name):
        for s in node.inputs:
            if s.name == name and s.enabled:
                return s
        return node.inputs[name]

    # remember how much each point has "pooled" so the pool can be relaxed into a liquid-like blob
    store = N.new("GeometryNodeStoreNamedAttribute")
    store.data_type = 'FLOAT'
    store.domain = 'POINT'
    store.inputs["Name"].default_value = "pool"
    Lk.new(gi.outputs[0], store.inputs["Geometry"])
    Lk.new(m('MULTIPLY', poolw, F), enabled_input(store, "Value"))
    sp = N.new("GeometryNodeSetPosition")
    Lk.new(store.outputs[0], sp.inputs["Geometry"])
    Lk.new(tb.outputs[0], sp.inputs["Position"])
    pos2 = N.new("GeometryNodeInputPosition")
    blur = N.new("GeometryNodeBlurAttribute")
    blur.data_type = 'FLOAT_VECTOR'
    Lk.new(pos2.outputs[0], enabled_input(blur, "Value"))
    blur.inputs["Iterations"].default_value = 100
    na = N.new("GeometryNodeInputNamedAttribute")
    na.data_type = 'FLOAT'
    na.inputs["Name"].default_value = "pool"
    mix = N.new("ShaderNodeMix")
    mix.data_type = 'VECTOR'
    Lk.new(na.outputs["Attribute"], mix.inputs[0])
    Lk.new(pos2.outputs[0], mix.inputs[4])
    blur_out = [o for o in blur.outputs if o.enabled][0]
    Lk.new(blur_out, mix.inputs[5])
    sp2 = N.new("GeometryNodeSetPosition")
    Lk.new(sp.outputs[0], sp2.inputs["Geometry"])
    Lk.new(mix.outputs[1], sp2.inputs["Position"])
    Lk.new(sp2.outputs[0], go.inputs[0])
    if funnel is not None:
        s = funnel.outputs[0]
        for f, v in ((1, 0.0), (139, 0.0), (146, 0.38), (156, 0.50)):
            s.default_value = v
            s.keyframe_insert("default_value", frame=f)
    return ng, fac, lead


# ---------------------------------------------------------------- animation
def root_x(f):
    """root x along the walk with constant speed and a linear-velocity ease out"""
    tau = clamp((f - 1) / (WALK_END - 1), 0.0, 1.0)
    t0 = 0.80
    v = 1.0 / (t0 + (1 - t0) / 2)
    if tau < t0:
        g = v * tau
    else:
        u = tau - t0
        g = v * (t0 + u - u * u / (2 * (1 - t0)))
    return X_START + (X_STOP - X_START) * g


FEET = {  # name: (rest pos of paw contact (bone head), gait phase offset, front?)
    "hpaw.L": (bvec("hpaw.L", "head"), 0.00, False),
    "fpaw.L": (bvec("fpaw.L", "head") + Vector((0.02, 0, 0)), 0.25, True),
    "hpaw.R": (bvec("hpaw.R", "head"), 0.50, False),
    "fpaw.R": (bvec("fpaw.R", "head") + Vector((0.02, 0, 0)), 0.75, True),
}


def gait_foot(name, xr):
    """world position, paw pitch, swing-u (or None) for a foot when root is at xr"""
    n, off, front = FEET[name]
    q = (xr - X_START) / STRIDE - off
    k = math.floor(q)
    u = q - k
    xp = X_START + STRIDE * (k + off) + n.x + DUTY * STRIDE / 2
    if u < DUTY:
        return Vector((xp, n.y, n.z)), 0.0, None
    us = (u - DUTY) / (1 - DUTY)
    e = 0.5 - 0.5 * math.cos(math.pi * us)
    h = 0.032 if front else 0.028
    lift = h * math.sin(math.pi * min(1.0, us ** 0.8))
    pitch = (D(70) if front else D(35)) * math.sin(math.pi * us) ** 1.2
    return Vector((xp + STRIDE * e, n.y, n.z + lift)), pitch, us


GAIT_FREEZE = 97
SETTLE_STEP = 6


def _settle_plan():
    xf = root_x(GAIT_FREEZE)
    plan = {}
    start = 98
    order = sorted(("fpaw.R", "hpaw.L", "fpaw.L", "hpaw.R"), key=lambda nm: gait_foot(nm, xf)[2] is None)
    for name in order:
        p, pitch, us = gait_foot(name, xf)
        n = FEET[name][0]
        neutral = Vector((X_STOP + n.x, n.y, n.z))
        if us is not None or abs(p.x - neutral.x) > 0.03:
            plan[name] = (start, p, pitch, neutral)
            start += 3
        else:
            plan[name] = (None, p, 0.0, p)
    return plan


SETTLE = None


def ground_foot(name, f):
    """world-space foot position / pitch / swing for frames up to the jump"""
    xr = root_x(f)
    if f <= GAIT_FREEZE:
        return gait_foot(name, xr)
    st, p0, pitch0, p1 = SETTLE[name]
    if st is None:
        return p0, 0.0, None
    t = clamp((f - st) / SETTLE_STEP, 0.0, 1.0)
    e = 0.5 - 0.5 * math.cos(math.pi * t)
    dist = (p1 - p0).length
    p = p0.lerp(p1, e)
    p.z = lerp(p0.z, p1.z, e) + min(0.025, 0.2 * dist + 0.01) * math.sin(math.pi * t) * (1 if 0 < t < 1 else 0)
    pitch = lerp(pitch0, 0.0, e) + (D(40) * math.sin(math.pi * t) if 0 < t < 1 else 0.0)
    return p, pitch, (t if 0 < t < 1 else None)


def _rot_y(a):
    return Matrix.Rotation(a, 4, 'Y')


C_REST = Vector((0, 0, 0.19))          # body centre used for the jump
PAW_REACH = {"L": Vector((0.255, 0.020, 0.064)), "R": Vector((0.255, -0.020, 0.064))}
HEAD_TUCK = Vector((0.232, 0, 0.205))  # head centre with neck/head tucked (dive pose), root frame
PITCH_140 = D(25)
DIVE_DROP = 0.90


def _anchor_matrix(P, pitch, anchor):
    return Matrix.Translation(P) @ _rot_y(pitch) @ Matrix.Translation(-anchor)


def jump_C(f):
    """body centre (world) during the jump 124..140"""
    a_mid = (PAW_REACH["L"] + PAW_REACH["R"]) * 0.5
    M140 = _anchor_matrix(Vector((GLASS_X, 0, RIM_Z)), PITCH_140, a_mid)
    C140 = M140 @ C_REST
    APEX_F, APEX_Z = 132, 0.66
    # x
    xk = [(124, X_STOP), (127, X_STOP + 0.05), (132, 0.66), (140, C140.x)]
    if f <= 127:
        x = lerp(X_STOP, X_STOP + 0.05, ((f - 124) / 3) ** 2)
    else:
        # cubic hermite 127->140 with start slope matching
        t = (f - 127) / 13
        p0, p1 = X_STOP + 0.05, C140.x
        m0 = 0.10 / 3 * 13 * 0.6
        m1 = (p1 - p0) * 0.8
        h00, h10, h01, h11 = 2*t**3 - 3*t**2 + 1, t**3 - 2*t**2 + t, -2*t**3 + 3*t**2, t**3 - t**2
        x = h00 * p0 + h10 * m0 + h01 * p1 + h11 * m1
    # z
    z127 = 0.25
    if f <= 127:
        t = (f - 124) / 3
        z = C_REST.z + (z127 - C_REST.z) * t * t
    elif f <= APEX_F:
        z = APEX_Z - (APEX_Z - z127) * ((APEX_F - f) / (APEX_F - 127)) ** 2
    else:
        z = APEX_Z - (APEX_Z - C140.z) * ((f - APEX_F) / (140 - APEX_F)) ** 2
    return Vector((x, 0, z)), M140


def pitch_at(f):
    return D(env(f, [(124, 0), (127, -22), (131, -6), (135, 6), (140, 25), (146, 58), (154, 80), (168, 86)]))


# pitch channels (degrees -> radians) shared by the pose and by the head-centre FK used for the dive
def ch_s1(f):
    return env(f, [(1, 0), (110, 0), (120, D(6)), (124, D(7)), (127, D(-4)), (132, D(-2)), (140, 0)])


def ch_sp_air(f):
    return env(f, [(124, 0), (127, D(-5)), (134, D(-4)), (140, D(4)), (150, D(6))])


def ch_sp2(f):
    return env(f, [(110, 0), (122, D(-4)), (124, D(-4)), (126, 0)]) + ch_sp_air(f)


def ch_sp3(f):
    return env(f, [(110, 0), (122, D(-3)), (124, D(-3)), (126, 0)]) + ch_sp_air(f)


def ch_neck(f):
    return env(f, [(1, D(10)), (96, D(10)), (104, D(-8)), (112, D(-2)), (122, D(6)), (127, D(-6)),
                   (134, D(12)), (140, D(36)), (146, D(46)), (168, D(46))])


def ch_head(f):
    return env(f, [(1, D(-6)), (96, D(-6)), (104, D(-12)), (112, D(-14)), (122, D(-14)), (127, D(-6)),
                   (134, D(4)), (140, D(24)), (146, D(34)), (168, D(34))])


HEAD_CENTER_REST = Vector((0.205, 0, 0.275))


def head_center_rootframe(f, spine_off=Vector()):
    """FK (pitch only) of the head centre in root frame"""
    def rot_about(p, pivot, a):
        return pivot + Matrix.Rotation(a, 3, 'Y') @ (p - pivot)
    pts = HEAD_CENTER_REST.copy()
    chain = [("head", ch_head(f)), ("neck", ch_neck(f)), ("spine3", ch_sp3(f)),
             ("spine2", ch_sp2(f)), ("spine1", ch_s1(f))]
    # apply from the leaf outward: each rotation about its bone's rest head (parents applied after)
    for bn, a in chain:
        pts = rot_about(pts, bvec(bn, "head"), a)
    return pts + spine_off


def dive_ease(t):
    t = clamp(t, 0, 1)
    return t * t * (3 - 2 * t) * 0.3 + t * 0.7


def root_matrix(f):
    if f <= 124:
        return Matrix.Translation((root_x(min(f, WALK_END)), 0, 0))
    if f <= 140:
        C, _ = jump_C(f)
        return Matrix.Translation(C) @ _rot_y(pitch_at(f)) @ Matrix.Translation(-C_REST)
    # dive: blend paw-anchored -> head-centre-on-glass-axis
    a_mid = (PAW_REACH["L"] + PAW_REACH["R"]) * 0.5
    pitch = pitch_at(f)
    drop = DIVE_DROP * dive_ease((f - 140) / 26)
    Ma = _anchor_matrix(Vector((GLASS_X, 0, RIM_Z - drop)), pitch, a_mid)
    M140 = _anchor_matrix(Vector((GLASS_X, 0, RIM_Z)), PITCH_140, a_mid)
    h140 = M140 @ head_center_rootframe(140)
    Mh = _anchor_matrix(Vector((GLASS_X, 0, h140.z - drop)), pitch, head_center_rootframe(f))
    w = smooth(140, 145, f)
    loc = Ma.translation.lerp(Mh.translation, w)
    return Matrix.Translation(loc) @ _rot_y(pitch)


def frame_pose(f):
    """returns root matrix, dict of bone rotations (pitch,yaw,roll in rest axes), spine1 offset, feet"""
    Mroot = root_matrix(f)
    Minv = Mroot.inverted()
    xr = root_x(min(f, WALK_END))
    q = (xr - X_START) / STRIDE
    walkw = 1.0 - smooth(94, 104, f)
    rot = {}
    # ---------------- spine / body
    bob = 0.003 * math.cos(4 * math.pi * q) * walkw
    off_z = env(f, [(1, 0), (110, 0), (118, -0.040), (124, -0.046), (127, 0.0), (168, 0)]) + bob
    wig = smooth(113, 116, f) * (1 - smooth(121, 124, f))
    off_y = 0.008 * math.sin(2 * math.pi * (f - 113) / 3.2) * wig
    spine_off = Vector((0, off_y, off_z))
    s1p = ch_s1(f)
    rot["spine1"] = (s1p, D(2.5) * math.sin(2 * math.pi * q) * walkw + D(6) * math.sin(2 * math.pi * (f - 113) / 3.2) * wig,
                     D(2) * math.sin(2 * math.pi * q + 0.5) * walkw)
    rot["spine2"] = (ch_sp2(f),
                     -D(1.5) * math.sin(2 * math.pi * q) * walkw, 0)
    rot["spine3"] = (ch_sp3(f),
                     -D(1.5) * math.sin(2 * math.pi * q) * walkw, -D(1.5) * math.sin(2 * math.pi * q + 0.5) * walkw)
    # ---------------- neck / head  (positive pitch = nose down)
    nb = D(2) * math.cos(4 * math.pi * q + 1.0) * walkw
    neck_p = ch_neck(f) + nb
    head_p = ch_head(f) - nb * 1.4
    head_y = D(4) * math.sin(f / 18.0) * walkw
    rot["neck"] = (neck_p, head_y * 0.5, 0)
    rot["head"] = (head_p, head_y * 0.5 - rot["spine1"][1] * 0.6, D(3) * math.sin(f / 14.0) * walkw)
    # ---------------- tail
    t1p = env(f, [(1, D(38)), (96, D(38)), (110, D(25)), (122, D(8)), (127, D(12)), (134, D(8)), (140, D(0)), (168, D(-4))])
    curl = env(f, [(1, D(-10)), (96, D(-10)), (110, D(-8)), (122, D(-3)), (127, D(2)), (140, D(1)), (150, D(-4)), (166, D(-22))])
    swayA = lerp(D(4), D(9), walkw) * (1 - smooth(122, 128, f))
    for i in range(TAIL_N):
        ph = 2 * math.pi * q - 0.7 * i if walkw > 0.01 else 0
        sway = swayA * math.sin(2 * math.pi * q - 0.7 * i) * walkw \
            + (1 - walkw) * swayA * math.sin(f / 7.0 - 0.6 * i)
        twitch = D(14) * math.sin(f * 1.3) * smooth(112, 116, f) * (1 - smooth(122, 125, f)) * (i >= 3)
        cp = t1p if i == 0 else curl
        if POUR_V2:
            # tail goes limp and ripples like a ribbon while the cat pours in
            pw = smooth(140, 147, f)
            cp += pw * (D(10) * math.sin(f / 2.4 - 0.9 * i) + (D(-14) if i else D(-20)))
            sway += pw * D(8) * math.sin(f / 3.1 - 0.8 * i)
        rot["tail%d" % (i + 1)] = (cp, sway + twitch, 0)
    # ---------------- scapula swing with gait
    for s in ("L", "R"):
        ph = FEET["fpaw." + s][1]
        rot["scapula." + s] = (0.0, 0, 0)

    # ---------------- feet
    feet = {}
    for s in ("L", "R"):
        for kind in ("f", "h"):
            name = kind + "paw." + s
            n, off, front = FEET[name]
            # ground (world -> root frame)
            gp, gpitch, gus = ground_foot(name, min(f, 124))
            gl = Minv @ gp
            # air pose (root frame)
            if front:
                tuck = Vector((0.15, 0.030 * (1 if s == "L" else -1), 0.085))
                reach = PAW_REACH[s].copy()
                ap = tuck.lerp(reach, smooth(128, 135, f))
                shoulder = bvec("upperarm." + s, "head")
                dvec = (ap - shoulder)
                reach_pitch = math.atan2(-dvec.z, dvec.x)
                apitch = lerp(D(80), reach_pitch, smooth(128, 135, f))
                aw = smooth(124, 127.5, f)
            else:
                ext = Vector((-0.300, 0.030 * (1 if s == "L" else -1), 0.095))
                dive = Vector((-0.290, 0.022 * (1 if s == "L" else -1), 0.090))
                if POUR_V2:     # hind legs fold in toward the belly as they follow the body down
                    dive = Vector((-0.200, 0.016 * (1 if s == "L" else -1), 0.120))
                ap = ext.lerp(dive, smooth(141, 156, f) if POUR_V2 else smooth(142, 152, f))
                apitch = D(95)
                aw = smooth(127, 131, f)
            pos = gl.lerp(ap, aw)
            pitch = lerp(gpitch - pitch_at(f) * 0, apitch, aw)
            # wrist / hock
            if front:
                rel = gp.x - (xr + n.x)
                if gus is not None:
                    th = D(23) - D(75) * math.sin(math.pi * gus)
                else:
                    th = D(20) + D(40) * clamp(-rel / 0.07, -0.4, 1.0) * walkw
                th += env(f, [(110, 0), (122, D(10))])
                rot["scapula." + s] = (D(18) * clamp(-rel / 0.07, -1.0, 1.0) * walkw * (1 - aw), 0, 0)
                wr_g = gl + L_CARP * Vector((-math.sin(th), 0, math.cos(th)))
                shoulder = bvec("upperarm." + s, "head")
                if f < 135:
                    wr_tuck = ap + L_CARP * Vector((math.sin(D(55)), 0, math.cos(D(55))))
                else:
                    wr_tuck = ap
                wr_reach = ap + L_CARP * (shoulder - ap).normalized()
                wr_a = wr_tuck.lerp(wr_reach, smooth(128, 135, f))
                feet[name] = (pos, pitch, wr_g.lerp(wr_a, aw))
            else:
                rel = gp.x - (xr + n.x)
                if gus is not None:
                    th = D(30) + D(16) * math.sin(math.pi * gus)
                else:
                    th = D(16) + D(14) * clamp(-rel / 0.09, -0.8, 1.0) * walkw
                th += env(f, [(110, 0), (122, D(38)), (124, D(40)), (127, D(10))])
                hk_g = gl + L_META * Vector((-math.sin(th), 0, math.cos(th)))
                hip = bvec("thigh." + s, "head") + spine_off
                hk_a = ap + L_META * (hip - ap).normalized()
                feet[name] = (pos, pitch, hk_g.lerp(hk_a, aw))
    return Mroot, spine_off, rot, feet


def _local_quat(rest3, pitch, yaw, roll):
    R = (Matrix.Rotation(yaw, 3, 'Z') @ Matrix.Rotation(pitch, 3, 'Y') @ Matrix.Rotation(roll, 3, 'X'))
    return (rest3.inverted() @ R @ rest3).to_quaternion()


def animate(rig, pour_fac_node, objs_to_hide):
    global SETTLE
    SETTLE = _settle_plan()
    pbs = rig.pose.bones
    rest3 = {pb.name: pb.bone.matrix_local.to_3x3() for pb in pbs}
    resthead = {pb.name: pb.bone.head_local.copy() for pb in pbs}
    for f in range(1, LAST_FRAME + 1):
        key_pose(rig, f, *frame_pose(f), rest3=rest3, resthead=resthead)
    _animate_rest(pour_fac_node, objs_to_hide)


def key_pose(rig, f, Mroot, spine_off, rot, feet, rest3=None, resthead=None):
    """key one full pose (as returned by frame_pose) on the rig at frame f"""
    pbs = rig.pose.bones
    if rest3 is None:
        rest3 = {pb.name: pb.bone.matrix_local.to_3x3() for pb in pbs}
        resthead = {pb.name: pb.bone.head_local.copy() for pb in pbs}
    if True:
        pr = pbs["root"]
        pr.location = Mroot.translation
        pr.rotation_quaternion = Mroot.to_quaternion()
        pr.keyframe_insert("location", frame=f)
        pr.keyframe_insert("rotation_quaternion", frame=f)
        p1 = pbs["spine1"]
        p1.location = rest3["spine1"].inverted() @ spine_off
        p1.keyframe_insert("location", frame=f)
        for bn, (pt, yw, rl) in rot.items():
            pb = pbs[bn]
            pb.rotation_quaternion = _local_quat(rest3[bn], pt, yw, rl)
            pb.keyframe_insert("rotation_quaternion", frame=f)
        for name, (pos, pitch, joint) in feet.items():
            s = name[-1]
            ikp = pbs["IK_" + name]
            ikp.location = pos - resthead["IK_" + name]
            ikp.rotation_quaternion = Quaternion((0, 1, 0), pitch)
            ikp.keyframe_insert("location", frame=f)
            ikp.keyframe_insert("rotation_quaternion", frame=f)
            jn = ("IK_fwrist." if name.startswith("f") else "IK_hock.") + s
            ikj = pbs[jn]
            ikj.location = joint - resthead[jn]
            ikj.keyframe_insert("location", frame=f)
        # poles follow the spine offset so knees/elbows stay sensible in crouch
        for s in ("L", "R"):
            for pn in ("pole_elbow." + s, "pole_knee." + s):
                pp = pbs[pn]
                pp.location = spine_off * 0.5
                pp.keyframe_insert("location", frame=f)


def _animate_rest(pour_fac_node, objs_to_hide):
    # pour factor (shared node group value)
    sock = pour_fac_node.outputs[0]
    for f, v in ((1, 0.0), (137, 0.0), (141, 1.0)):
        sock.default_value = v
        sock.keyframe_insert("default_value", frame=f)
    # hide everything from HIDE_FRAME
    for ob in objs_to_hide:
        for f, v in ((1, False), (HIDE_FRAME - 1, False), (HIDE_FRAME, True)):
            ob.hide_viewport = v
            ob.hide_render = v
            ob.keyframe_insert("hide_viewport", frame=f)
            ob.keyframe_insert("hide_render", frame=f)
        if ob.animation_data and ob.animation_data.action:
            _set_constant(ob.animation_data.action)
    for ad_owner in (pour_fac_node.id_data,):
        if ad_owner.animation_data and ad_owner.animation_data.action:
            _set_linear(ad_owner.animation_data.action)


def _iter_fcurves(action):
    try:
        for layer in action.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    for fc in bag.fcurves:
                        yield fc
        return
    except AttributeError:
        pass
    for fc in action.fcurves:
        yield fc


def _set_constant(action):
    for fc in _iter_fcurves(action):
        if "hide" not in fc.data_path and "show_" not in fc.data_path:
            continue
        for k in fc.keyframe_points:
            k.interpolation = 'CONSTANT'


def _set_linear(action):
    for fc in _iter_fcurves(action):
        for k in fc.keyframe_points:
            k.interpolation = 'LINEAR'


def add_fur(body):
    """short combed hair strands (particle hair) for a real fur silhouette; shrinks away during the pour"""
    md = body.modifiers.new("Fur", 'PARTICLE_SYSTEM')
    # hair must sit directly after the armature (before the geometry-nodes pour) to keep its face mapping
    idx = list(body.modifiers).index(md)
    arm_idx = [i for i, m in enumerate(body.modifiers) if m.type == 'ARMATURE'][0]
    try:
        body.modifiers.move(idx, arm_idx + 1)
    except Exception:
        with bpy.context.temp_override(object=body, active_object=body):
            bpy.ops.object.modifier_move_to_index(modifier="Fur", index=arm_idx + 1)
    md = body.modifiers["Fur"]
    ps = md.particle_system
    s = ps.settings
    s.name = "CatFurHair"
    s.type = 'HAIR'
    s.count = 14000
    s.hair_length = FUR_LEN
    s.emit_from = 'FACE'
    s.use_emit_random = True
    s.use_even_distribution = True
    s.use_advanced_hair = True
    s.normal_factor = 0.0019
    s.object_align_factor = (-0.0025, 0.0, -0.0010)     # comb toward the tail and down
    s.factor_random = 0.0006
    s.hair_step = 4
    s.display_step = 3
    s.render_step = 4
    s.child_type = 'INTERPOLATED'
    s.child_percent = 8
    s.rendered_child_count = 8
    s.child_length = 0.9
    s.child_length_threshold = 0.3
    s.child_radius = 0.004
    s.clump_factor = 0.05
    s.roughness_1 = 0.0006
    s.roughness_endpoint = 0.0008
    s.root_radius = 1.0
    s.tip_radius = 0.0
    s.radius_scale = 0.00016
    s.material_slot = "CatFur"
    s.display_percentage = 100
    # density / length maps: short fur on face, ears and paws; none on nose leather and inner ear
    P = np.array([v.co for v in body.data.vertices])
    dens = np.ones(len(P))
    ln = np.ones(len(P))
    x, z = P[:, 0], P[:, 2]
    head = (x > 0.17) & (z > 0.215)
    ln[head] = 0.55
    ln[(x > 0.225) & head] = 0.4
    ln[z < 0.06] = 0.45
    ln[x < -0.2] = 0.75                     # tail
    ears = np.array(sorted(EAR_SET), dtype=int) if EAR_SET else np.zeros(0, dtype=int)
    dens[ears] = 0.6
    ln[ears] = 0.3
    for poly in body.data.polygons:
        if poly.material_index in (1, 2):
            for vi in poly.vertices:
                dens[vi] = 0.0
    gd = body.vertex_groups.new(name="fur_density")
    gl = body.vertex_groups.new(name="fur_length")
    for i in range(len(P)):
        gd.add([i], float(dens[i]), 'REPLACE')
        gl.add([i], float(ln[i]), 'REPLACE')
    ps.vertex_group_density = "fur_density"
    ps.vertex_group_length = "fur_length"
    return s


FUR_LEN = 0.0075
EAR_SET = set()


def _key_pour_lead(scene, body, lead_node):
    """Sample the lowest point of the (un-warped) cat each frame of the pour and key it as the pool 'lead'."""
    md = body.modifiers["CatPour"]
    md.show_viewport = False
    md.show_render = False
    sock = lead_node.outputs[0]
    keys = []
    lowest = 10.0
    for f in range(136, LAST_FRAME + 1):
        scene.frame_set(f)
        ev = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
        me = ev.to_mesh()
        co = np.empty(len(me.vertices) * 3)
        me.vertices.foreach_get("co", co)
        ev.to_mesh_clear()
        z = co.reshape(-1, 3)[:, 2]
        lowest = min(lowest, float(z.min()))        # monotonic: the pool never shrinks
        keys.append((f, lowest - 0.004))
    md.show_viewport = True
    md.show_render = True
    sock.default_value = 10.0
    sock.keyframe_insert("default_value", frame=1)
    for f, v in keys:
        sock.default_value = v
        sock.keyframe_insert("default_value", frame=f)
    ad = lead_node.id_data.animation_data
    if ad and ad.action:
        _set_linear(ad.action)


# ---------------------------------------------------------------- public entry
def build_and_animate_cat():
    """Create CatRig, CatBody, CatEye.L/R (+CatWhiskers) with all animation (frames 1-168)."""
    scene = bpy.context.scene
    col = _get_collection()
    fur = make_fur_material()
    inner_ear = make_simple_material("CatEarInner", (0.02, 0.014, 0.014, 1), 0.8, sheen=0.3, spec=0.2)
    nose = make_simple_material("CatNose", (0.012, 0.010, 0.010, 1), 0.42, spec=0.4)
    eye_mat = make_eye_material()

    global EAR_SET
    me, ear_set = build_cat_mesh(col)
    EAR_SET = ear_set
    for m in (fur, inner_ear, nose):
        me.materials.append(m)
    body = _link(bpy.data.objects.new("CatBody", me), col)

    rig = build_rig(col)
    skin(body, rig, ear_set)

    eyes = [build_eye(col, s, eye_mat) for s in ("L", "R")]
    whisk = build_whiskers(col)
    bpy.context.view_layer.update()
    for ob in eyes + [whisk]:
        mw = ob.matrix_world.copy()
        ob.parent = rig
        ob.parent_type = 'BONE'
        ob.parent_bone = "head"
        bpy.context.view_layer.update()
        ob.matrix_world = mw

    ng, fac, lead = build_pour_nodegroup()
    for ob in [body] + eyes + [whisk]:
        md = ob.modifiers.new("CatPour", 'NODES')
        md.node_group = ng

    animate(rig, fac, [body, rig] + eyes + [whisk])
    _key_pour_lead(scene, body, lead)
    if USE_FUR:
        fur_settings = add_fur(body)
        # fur slicks down into "liquid" as the cat pours into the glass
        for f, v in ((1, 0.9), (140, 0.9), (145, 0.05)):
            fur_settings.child_length = v
            fur_settings.keyframe_insert("child_length", frame=f)
        fm = body.modifiers["Fur"]
        for f, v in ((1, True), (145, True), (146, False)):
            fm.show_render = v
            fm.show_viewport = v
            body.keyframe_insert('modifiers["Fur"].show_render', frame=f)
            body.keyframe_insert('modifiers["Fur"].show_viewport', frame=f)
    lf = fur.node_tree.nodes["LiquidFactor"].outputs[0]
    lkeys = ((1, 0.0), (138, 0.0), (152, 1.0)) if POUR_V2 else ((1, 0.0), (140, 0.0), (147, 1.0))
    for f, v in lkeys:
        lf.default_value = v
        lf.keyframe_insert("default_value", frame=f)
    if body.animation_data and body.animation_data.action:
        _set_constant(body.animation_data.action)
    scene.frame_set(1)
    return {"rig": rig, "body": body, "eyes": eyes, "whiskers": whisk,
            "objects": [rig, body] + eyes + [whisk]}


# ---------------------------------------------------------------- standalone test
def _test_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE_NEXT'
    sc.render.resolution_x, sc.render.resolution_y = 800, 450
    sc.render.resolution_percentage = 100
    sc.eevee.taa_render_samples = 24
    sc.render.fps = 24
    sc.frame_start, sc.frame_end = 1, 240
    sc.view_settings.view_transform = 'AgX'
    w = sc.world or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.38, 0.42, 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = 0.3
    # floor
    me = bpy.data.meshes.new("TestFloor")
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=3.0)
    bm.to_mesh(me); bm.free()
    fl = bpy.data.objects.new("TestFloor", me)
    sc.collection.objects.link(fl)
    me.materials.append(make_simple_material("TestWood", (0.35, 0.22, 0.12, 1), 0.5))
    # placeholder glass
    me = bpy.data.meshes.new("TestGlass")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=48, radius1=0.11, radius2=0.13, depth=0.28)
    bm.to_mesh(me); bm.free()
    gl = bpy.data.objects.new("TestGlass", me)
    gl.location = (GLASS_X, GLASS_Y, 0.14)
    sc.collection.objects.link(gl)
    gm = bpy.data.materials.new("TestGlassMat")
    gm.use_nodes = True
    p = _principled(gm.node_tree)
    p.inputs["Transmission Weight"].default_value = 1.0
    p.inputs["Roughness"].default_value = 0.02
    p.inputs["Alpha"].default_value = 0.25
    gm.surface_render_method = 'BLENDED'
    me.materials.append(gm)
    # lights
    def light(name, typ, loc, energy, size=1.0, color=(1, 1, 1)):
        ld = bpy.data.lights.new(name, typ)
        ld.energy = energy
        ld.color = color
        if typ == 'AREA':
            ld.size = size
        ob = bpy.data.objects.new(name, ld)
        ob.location = loc
        d = (Vector((0.0, 0, 0.2)) - Vector(loc))
        ob.rotation_euler = d.to_track_quat('-Z', 'Y').to_euler()
        sc.collection.objects.link(ob)
        return ob
    light("Key", 'AREA', (0.6, -2.0, 2.0), 160, 2.0)
    light("Rim", 'AREA', (-0.8, 1.8, 1.4), 220, 1.5, (0.9, 0.95, 1.0))
    light("Fill", 'AREA', (-1.8, -1.2, 0.8), 80, 2.0)
    # cameras
    cd = bpy.data.cameras.new("TestCam")
    cd.lens = 32
    cam = bpy.data.objects.new("TestCam", cd)
    cam.location = (0.05, -2.45, 0.85)
    cam.rotation_euler = (Vector((0.08, 0, 0.22)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.collection.objects.link(cam)
    cd2 = bpy.data.cameras.new("TestCamClose")
    cd2.lens = 85
    cam2 = bpy.data.objects.new("TestCamClose", cd2)
    sc.collection.objects.link(cam2)
    sc.camera = cam
    return cam, cam2


if __name__ == "__main__":
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "test_renders")
    os.makedirs(out, exist_ok=True)
    cam, cam2 = _test_scene()
    res = build_and_animate_cat()
    sc = bpy.context.scene
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    frames = [int(a) for a in argv if a.isdigit()] or [1, 30, 60, 100, 110, 120, 128, 132, 138, 145, 152, 160, 166]
    want_close = "close" in argv or not argv
    want_wide = "wide" in argv or not argv
    want_model = "model" in argv or not argv
    body = res["body"]
    rig = res["rig"]
    print("CatBody verts:", len(body.data.vertices), "dims:", tuple(round(v, 3) for v in body.dimensions))
    for f in (140, 144, 148, 152, 156, 160, 164, 166, 167):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        stats = []
        for ob in [body] + res["eyes"]:
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            co = np.empty(len(me.vertices) * 3)
            me.vertices.foreach_get("co", co)
            ev.to_mesh_clear()
            co = co.reshape(-1, 3) @ np.array(ob.matrix_world.to_3x3()).T + np.array(ob.matrix_world.translation)
            r = np.hypot(co[:, 0] - GLASS_X, co[:, 1] - GLASS_Y)
            inside = co[:, 2] < RIM_Z
            stats.append("%s z[%.3f,%.3f] rmax_below_rim=%.3f" % (ob.name, co[:, 2].min(), co[:, 2].max(),
                                                                 r[inside].max() if inside.any() else -1))
        print("DIAG f%d " % f + " | ".join(stats))

    def shoot(camob, target, off, lens, path):
        camob.data.lens = lens
        camob.location = target + off
        camob.rotation_euler = (target - camob.location).to_track_quat('-Z', 'Y').to_euler()
        sc.camera = camob
        sc.render.filepath = path
        bpy.ops.render.render(write_still=True)

    for f in frames:
        sc.frame_set(f)
        c = rig.matrix_world @ rig.pose.bones["spine2"].head
        if f >= 138:
            c = Vector((GLASS_X, 0, 0.25))
        shoot(cam2, c, Vector((0.30, -1.15, 0.22)), 50, os.path.join(out, "cat_f%03d.png" % f))
        if want_wide:
            sc.camera = cam
            sc.render.filepath = os.path.join(out, "cat_wide_f%03d.png" % f)
            bpy.ops.render.render(write_still=True)
    if want_model:
        sc.frame_set(109)
        c = rig.matrix_world @ rig.pose.bones["spine2"].head + Vector((0, 0, -0.03))
        for tag, off in (("side", Vector((0.0, -1.0, 0.0))), ("front34", Vector((0.62, -0.62, 0.15))),
                         ("top", Vector((0.0, -0.01, 1.0))), ("back34", Vector((-0.6, -0.6, 0.3)))):
            shoot(cam2, c, off, 50, os.path.join(out, "cat_model_%s.png" % tag))
    if want_close:
        sc.frame_set(104)
        hm = rig.matrix_world @ rig.pose.bones["head"].matrix
        hc = hm @ Vector((0, 0.035, 0))
        for tag, off in (("close_front", Vector((0.38, -0.28, 0.04))), ("close_side", Vector((0.0, -0.5, 0.02)))):
            shoot(cam2, hc, off, 85, os.path.join(out, "cat_%s.png" % tag))
        sc.camera = cam
    print("DONE")
