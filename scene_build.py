"""scene_build.py - environment, camera, lights, glass, liquid and liquid-cat eyes.

See SPEC.md. Public API:
    reset_and_setup()          -> clears scene, render settings, world, floor/wall, lights, camera
    build_glass_and_liquid()   -> Glass, Liquid, LiquidEye.L/R (all animated); returns Glass object
"""
import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix

HERE = os.path.dirname(os.path.abspath(__file__))

FPS = 24
FRAME_START, FRAME_END = 1, 240

GLASS_CENTER = Vector((0.90, 0.0, 0.0))
GLASS_H = 0.28
GLASS_WALL = 0.006
INNER_FLOOR = 0.02
INNER_R_BOTTOM = 0.115      # inner radius at z = 0.02
INNER_R_TOP = 0.124         # inner radius at z = 0.28 (wall 0.006 -> outer 0.130)
LIQUID_TOP = 0.22

# camera path (world space)
CAM_TARGET_START = Vector((0.08, 0.0, 0.22))
CAM_START = Vector((0.80, -3.45, 0.62))
CAM_TARGET_END = Vector((0.90, 0.0, 0.16))
CAM_END = Vector((1.27, -1.00, 0.84))
# mid-push key: crane up early so the eyes are seen over the rim, not only through the glass wall
CAM_MID_FRAME = 200
CAM_MID = Vector((1.06, -2.15, 0.98))
PUSH_START, PUSH_END = 160, 240

# timeline
FILL_START, FILL_END = 146, 176
EYES_APPEAR = (168, 176)
BLINKS = (200, 226)


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def _smoothstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)


def _link(obj, coll=None):
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


def _new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    return m


def _principled(mat):
    return mat.node_tree.nodes.get("Principled BSDF")


def _set_input(node, names, value):
    if isinstance(names, str):
        names = [names]
    for n in names:
        if n in node.inputs:
            node.inputs[n].default_value = value
            return True
    return False


def _fcurves(idblock):
    ad = idblock.animation_data
    if not ad or not ad.action:
        return []
    act = ad.action
    try:
        fcs = list(act.fcurves)
        if fcs:
            return fcs
    except Exception:
        pass
    out = []
    try:
        for layer in act.layers:
            for strip in layer.strips:
                for cb in strip.channelbags:
                    out.extend(cb.fcurves)
    except Exception:
        pass
    return out


def _set_interp(idblock, interp="LINEAR"):
    for fc in _fcurves(idblock):
        for kp in fc.keyframe_points:
            kp.interpolation = interp


def _lathe(name, profile, segments=96):
    """Revolve a (r, z) profile around Z. r == 0 points become a single pole."""
    bm = bmesh.new()
    rings = []
    for (r, z) in profile:
        if r < 1e-7:
            rings.append([bm.verts.new((0.0, 0.0, z))])
        else:
            ring = []
            for i in range(segments):
                a = 2 * math.pi * i / segments
                ring.append(bm.verts.new((r * math.cos(a), r * math.sin(a), z)))
            rings.append(ring)
    for k in range(len(rings) - 1):
        A, B = rings[k], rings[k + 1]
        for i in range(segments):
            j = (i + 1) % segments
            if len(A) == 1 and len(B) == 1:
                continue
            if len(A) == 1:
                bm.faces.new((A[0], B[i], B[j]))
            elif len(B) == 1:
                bm.faces.new((A[i], A[j], B[0]))
            else:
                bm.faces.new((A[i], A[j], B[j], B[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


# ----------------------------------------------------------------------------
# materials
# ----------------------------------------------------------------------------
def _wood_material():
    m = _new_mat("WoodFloor")
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = _principled(m)
    tc = N.new("ShaderNodeTexCoord")
    mp = N.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.0, 1.0, 1.0)
    L.new(tc.outputs["Object"], mp.inputs["Vector"])

    # planks: long bricks along X
    brick = N.new("ShaderNodeTexBrick")
    brick.offset = 0.37
    brick.squash = 1.0
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Brick Width"].default_value = 1.6
    brick.inputs["Row Height"].default_value = 0.16
    brick.inputs["Mortar Size"].default_value = 0.0025
    brick.inputs["Mortar Smooth"].default_value = 0.3
    brick.inputs["Bias"].default_value = 0.0
    brick.inputs["Color1"].default_value = (0.20, 0.095, 0.04, 1)
    brick.inputs["Color2"].default_value = (0.13, 0.06, 0.025, 1)
    brick.inputs["Mortar"].default_value = (0.05, 0.025, 0.01, 1)
    L.new(mp.outputs["Vector"], brick.inputs["Vector"])

    # grain
    grain_map = N.new("ShaderNodeMapping")
    grain_map.inputs["Scale"].default_value = (0.25, 4.0, 1.0)
    L.new(tc.outputs["Object"], grain_map.inputs["Vector"])
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 2.0
    noise.inputs["Detail"].default_value = 6.0
    L.new(grain_map.outputs["Vector"], noise.inputs["Vector"])
    wave = N.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 6.0
    wave.inputs["Distortion"].default_value = 6.0
    wave.inputs["Detail"].default_value = 3.0
    L.new(grain_map.outputs["Vector"], wave.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.55, 0.55, 0.55, 1)
    ramp.color_ramp.elements[1].position = 1.0
    ramp.color_ramp.elements[1].color = (1.15, 1.1, 1.05, 1)
    L.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    mul = N.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.inputs["Factor"].default_value = 0.85
    L.new(brick.outputs["Color"], mul.inputs[6])
    L.new(ramp.outputs["Color"], mul.inputs[7])
    L.new(mul.outputs[2], bsdf.inputs["Base Color"])

    rough = N.new("ShaderNodeMapRange")
    rough.inputs["To Min"].default_value = 0.45
    rough.inputs["To Max"].default_value = 0.65
    L.new(noise.outputs["Fac"], rough.inputs["Value"])
    L.new(rough.outputs["Result"], bsdf.inputs["Roughness"])
    _set_input(bsdf, ["Coat Weight"], 0.08)
    _set_input(bsdf, ["Specular IOR Level"], 0.35)
    _set_input(bsdf, ["Coat Roughness"], 0.12)

    bump = N.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.002
    L.new(brick.outputs["Fac"], bump.inputs["Height"])
    L.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def _wall_material():
    m = _new_mat("WarmWall")
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = _principled(m)
    tc = N.new("ShaderNodeTexCoord")
    noise = N.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 4.0
    L.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = N.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.30, 0.20, 0.11, 1)
    ramp.color_ramp.elements[1].color = (0.36, 0.25, 0.14, 1)
    L.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    L.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.85
    return m


def _glass_material():
    m = _new_mat("ClearGlass")
    bsdf = _principled(m)
    bsdf.inputs["Base Color"].default_value = (1, 1, 1, 1)
    bsdf.inputs["Roughness"].default_value = 0.01
    bsdf.inputs["IOR"].default_value = 1.45
    _set_input(bsdf, ["Transmission Weight", "Transmission"], 1.0)
    _set_input(bsdf, ["Specular IOR Level"], 1.0)
    for attr, val in (("surface_render_method", "DITHERED"),
                      ("use_raytrace_refraction", True),
                      ("thickness_mode", "SLAB"),
                      ("use_screen_refraction", True)):
        try:
            setattr(m, attr, val)
        except Exception:
            pass
    out = m.node_tree.nodes.get("Material Output")
    if out and "Thickness" in out.inputs:
        out.inputs["Thickness"].default_value = GLASS_WALL
    return m


def _liquid_material():
    m = _new_mat("BlackLiquid")
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = _principled(m)
    bsdf.inputs["Base Color"].default_value = (0.006, 0.006, 0.008, 1)
    bsdf.inputs["Roughness"].default_value = 0.06
    _set_input(bsdf, ["Specular IOR Level"], 0.7)
    _set_input(bsdf, ["Coat Weight"], 0.6)
    _set_input(bsdf, ["Coat Roughness"], 0.02)
    # faint inner glow at grazing angles -> reads like dark translucent ink






    return m


def _eye_material():
    """Cat eye on a unit sphere looking down local -Y: amber-yellow iris, vertical slit pupil,
    glossy cornea (coat). Everything off the iris is black (submerged in the liquid)."""
    m = _new_mat("LiquidCatEye")
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    bsdf = _principled(m)

    def math_node(op, a=None, b=None):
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

    tc = N.new("ShaderNodeTexCoord")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(tc.outputs["Object"], sep.inputs[0])
    x, y, z = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    rxz = math_node("SQRT", math_node("ADD", math_node("MULTIPLY", x, x), math_node("MULTIPLY", z, z)))
    front = math_node("LESS_THAN", y, 0.0)
    IRIS_R = 0.70
    ir = N.new("ShaderNodeMapRange")
    ir.interpolation_type = "SMOOTHSTEP"
    ir.inputs["From Min"].default_value = IRIS_R - 0.04
    ir.inputs["From Max"].default_value = IRIS_R
    ir.inputs["To Min"].default_value = 1.0
    ir.inputs["To Max"].default_value = 0.0
    L.new(rxz, ir.inputs["Value"])
    iris_mask = math_node("MULTIPLY", ir.outputs["Result"], front)

    # vertical slit pupil (lens shaped)
    ex = math_node("DIVIDE", x, 0.10)
    ez = math_node("DIVIDE", z, 0.62)
    e = math_node("ADD", math_node("MULTIPLY", ex, ex), math_node("MULTIPLY", ez, ez))
    pr = N.new("ShaderNodeMapRange")
    pr.interpolation_type = "SMOOTHSTEP"
    pr.inputs["From Min"].default_value = 0.75
    pr.inputs["From Max"].default_value = 1.15
    pr.inputs["To Min"].default_value = 0.0
    pr.inputs["To Max"].default_value = 1.0
    L.new(e, pr.inputs["Value"])
    not_pupil = pr.outputs["Result"]
    lit = math_node("MULTIPLY", iris_mask, not_pupil)

    # iris colour: radial ramp + radial fibres
    rn = math_node("DIVIDE", rxz, IRIS_R)
    ramp = N.new("ShaderNodeValToRGB")
    els = ramp.color_ramp.elements
    els[0].position = 0.0
    els[0].color = (0.55, 0.16, 0.0, 1)
    els[1].position = 1.0
    els[1].color = (0.03, 0.015, 0.0, 1)
    for pos, col in ((0.25, (0.80, 0.30, 0.0, 1)), (0.55, (0.90, 0.55, 0.01, 1)),
                     (0.82, (0.85, 0.62, 0.03, 1)), (0.93, (0.35, 0.18, 0.0, 1))):
        el = els.new(pos)
        el.color = col
    L.new(rn, ramp.inputs["Fac"])
    ang = math_node("ARCTAN2", z, x)
    comb = N.new("ShaderNodeCombineXYZ")
    L.new(math_node("MULTIPLY", ang, 3.0), comb.inputs[0])
    L.new(math_node("MULTIPLY", rxz, 1.2), comb.inputs[1])
    fib = N.new("ShaderNodeTexNoise")
    fib.inputs["Scale"].default_value = 4.0
    fib.inputs["Detail"].default_value = 6.0
    L.new(comb.outputs[0], fib.inputs["Vector"])
    fibm = N.new("ShaderNodeMapRange")
    fibm.inputs["To Min"].default_value = 0.65
    fibm.inputs["To Max"].default_value = 1.35
    L.new(fib.outputs["Fac"], fibm.inputs["Value"])
    iris_col = N.new("ShaderNodeMix")
    iris_col.data_type = "RGBA"
    iris_col.blend_type = "MULTIPLY"
    iris_col.inputs["Factor"].default_value = 1.0
    L.new(ramp.outputs["Color"], iris_col.inputs[6])
    L.new(fibm.outputs["Result"], iris_col.inputs[7])

    final = N.new("ShaderNodeMix")
    final.data_type = "RGBA"
    final.inputs[6].default_value = (0.004, 0.004, 0.005, 1)
    L.new(lit, final.inputs["Factor"])
    L.new(iris_col.outputs[2], final.inputs[7])
    L.new(final.outputs[2], bsdf.inputs["Base Color"])
    em_col = "Emission Color" if "Emission Color" in bsdf.inputs else "Emission"
    L.new(final.outputs[2], bsdf.inputs[em_col])
    _set_input(bsdf, ["Emission Strength"], 0.3)
    bsdf.inputs["Roughness"].default_value = 0.35
    _set_input(bsdf, ["Coat Weight"], 1.0)
    _set_input(bsdf, ["Coat Roughness"], 0.015)
    _set_input(bsdf, ["Coat IOR"], 1.376)
    _set_input(bsdf, ["Specular IOR Level"], 0.6)
    return m


# ----------------------------------------------------------------------------
# 1. scene reset + environment
# ----------------------------------------------------------------------------
def _wipe():
    sc = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras,
                 bpy.data.textures, bpy.data.node_groups, bpy.data.actions, bpy.data.curves,
                 bpy.data.armatures, bpy.data.worlds):
        for b in list(coll):
            try:
                coll.remove(b)
            except Exception:
                pass
    for img in list(bpy.data.images):
        if img.type not in ("RENDER_RESULT", "COMPOSITING"):
            bpy.data.images.remove(img)
    return sc


def _aim(obj, target):
    d = Vector(target) - obj.location
    obj.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()


def reset_and_setup():
    sc = _wipe()
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = FRAME_START, FRAME_END
    sc.frame_set(FRAME_START)

    r = sc.render
    r.engine = "BLENDER_EEVEE_NEXT"
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1280, 720, 100
    ee = sc.eevee
    for attr, val in (("taa_render_samples", 64), ("use_raytracing", True),
                      ("ray_tracing_method", "SCREEN"), ("use_shadows", True),
                      ("shadow_ray_count", 2), ("shadow_step_count", 8),
                      ("use_gtao", True), ("use_ssr", True), ("use_ssr_refraction", True),
                      ("fast_gi_method", "GLOBAL_ILLUMINATION"), ("use_fast_gi", True)):
        try:
            setattr(ee, attr, val)
        except Exception:
            pass
    try:
        ee.ray_tracing_options.resolution_scale = "1"
        ee.ray_tracing_options.screen_trace_quality = 0.9
        ee.ray_tracing_options.screen_trace_thickness = 0.05
        ee.ray_tracing_options.use_denoise = True
    except Exception:
        pass
    try:
        sc.view_settings.view_transform = "AgX"
        sc.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass

    os.makedirs(os.path.join(HERE, "render"), exist_ok=True)
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format = "MPEG4"
    r.ffmpeg.codec = "H264"
    r.ffmpeg.constant_rate_factor = "HIGH"
    r.ffmpeg.ffmpeg_preset = "GOOD"
    r.ffmpeg.audio_codec = "NONE"
    r.filepath = os.path.join(HERE, "render", "liquid_cat.mp4")

    # world: warm, dim ambient
    w = bpy.data.worlds.new("CozyWorld")
    sc.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.09, 0.065, 0.045, 1)
    bg.inputs["Strength"].default_value = 0.45

    # floor (wooden boards / table top) and wall
    bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 1.0, 0))
    floor = bpy.context.active_object
    floor.name = "Floor"
    floor.data.materials.append(_wood_material())

    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 1.6, 2.0), rotation=(math.radians(90), 0, 0))
    wall = bpy.context.active_object
    wall.name = "Wall"
    wall.scale = (12, 4, 1)
    wall.data.materials.append(_wall_material())

    # baseboard for a bit of structure
    bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 1.58, 0.05))
    base = bpy.context.active_object
    base.name = "Baseboard"
    base.scale = (12, 0.03, 0.1)
    bm = _new_mat("Baseboard")
    _principled(bm).inputs["Base Color"].default_value = (0.75, 0.62, 0.48, 1)
    _principled(bm).inputs["Roughness"].default_value = 0.5
    base.data.materials.append(bm)

    # lights
    def area(name, loc, target, power, size, color, shape="SQUARE", size_y=None):
        ld = bpy.data.lights.new(name, "AREA")
        ld.energy = power
        ld.color = color
        ld.shape = shape
        ld.size = size
        if size_y is not None:
            ld.size_y = size_y
        o = _link(bpy.data.objects.new(name, ld))
        o.location = loc
        _aim(o, target)
        return o

    key = area("KeyLight", (-1.4, -1.6, 2.0), (0.3, 0, 0.15), 165, 2.2, (1.0, 0.80, 0.58))
    key.data.specular_factor = 0.45     # avoid a hot glare spot on the floor boards
    area("FillLight", (2.8, -1.6, 0.9), (0.4, 0, 0.2), 25, 2.0, (0.75, 0.82, 1.0))
    rd = bpy.data.lights.new("RimLight", "SPOT")
    rd.energy = 160
    rd.color = (1.0, 0.86, 0.66)
    rd.spot_size = math.radians(38)
    rd.spot_blend = 1.0
    rd.shadow_soft_size = 0.25
    rim = _link(bpy.data.objects.new("RimLight", rd))
    rim.location = (1.45, 0.85, 1.15)
    _aim(rim, (0.86, 0, 0.10))
    rd.energy = 110
    # tall strip lights flanking the glass -> crisp vertical highlights on glass and liquid
    for nm, loc, pw in (("GlassStripL", (0.35, -0.9, 0.45), 110), ("GlassStripR", (1.75, -0.45, 0.5), 90)):
        s = area(nm, loc, (0.9, 0, 0.18), pw, 0.08, (1.0, 0.95, 0.88), "RECTANGLE", 0.8)
        s.data.diffuse_factor = 0.0        # highlights only, no floor spill
        try:  # light-link the strips to the glass/liquid only (objects get added in build_glass_and_liquid)
            rc = bpy.data.collections.get("StripLightReceivers") or bpy.data.collections.new("StripLightReceivers")
            s.light_linking.receiver_collection = rc
        except Exception:
            pass
        s.data.volume_factor = 0.0
    # warm practical-like bounce from above
    pd = bpy.data.lights.new("WarmBounce", "POINT")
    pd.energy = 25
    pd.color = (1.0, 0.7, 0.45)
    pd.shadow_soft_size = 0.5
    _link(bpy.data.objects.new("WarmBounce", pd)).location = (-0.5, 0.8, 1.4)

    # camera + target with push-in
    tgt = _link(bpy.data.objects.new("CamTarget", None))
    tgt.empty_display_size = 0.1
    cd = bpy.data.cameras.new("Camera")
    cd.lens = 50
    cd.sensor_width = 36
    cd.clip_start = 0.05
    cd.clip_end = 50
    cd.dof.use_dof = True
    cd.dof.focus_object = tgt
    cd.dof.aperture_fstop = 5.6
    cam = _link(bpy.data.objects.new("Camera", cd))
    sc.camera = cam
    con = cam.constraints.new("TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"

    for f, loc, tl in ((FRAME_START, CAM_START, CAM_TARGET_START),
                       (PUSH_START, CAM_START, CAM_TARGET_START),
                       (CAM_MID_FRAME, CAM_MID, CAM_TARGET_START.lerp(CAM_TARGET_END, 0.8)),
                       (PUSH_END, CAM_END, CAM_TARGET_END)):
        cam.location = loc
        cam.keyframe_insert("location", frame=f)
        tgt.location = tl
        tgt.keyframe_insert("location", frame=f)
    # ease-in-out on the push (default bezier); hold before it as constant-ish
    for ob in (cam, tgt):
        for fc in _fcurves(ob):
            for kp in fc.keyframe_points:
                kp.interpolation = "BEZIER"
                kp.easing = "AUTO"
    cd.dof.keyframe_insert("aperture_fstop", frame=PUSH_START)
    cd.dof.aperture_fstop = 4.0
    cd.dof.keyframe_insert("aperture_fstop", frame=PUSH_END)

    sc.frame_set(FRAME_START)
    return sc


# ----------------------------------------------------------------------------
# 2. glass, liquid, eyes
# ----------------------------------------------------------------------------
def _inner_r(z):
    return INNER_R_BOTTOM + (INNER_R_TOP - INNER_R_BOTTOM) * (z - INNER_FLOOR) / (GLASS_H - INNER_FLOOR)


def _glass_profile():
    p = [(0.0, 0.0), (0.05, 0.0), (0.095, 0.0), (0.104, 0.0004), (0.108, 0.0015)]
    # chamfered heavy base: outer 0.11 at z=0 flaring to inner+wall at z=0.02
    for i in range(1, 7):
        t = i / 6
        r0, r1 = 0.108, _inner_r(INNER_FLOOR) + GLASS_WALL
        z = 0.0015 + (INNER_FLOOR - 0.0015) * t
        p.append((r0 + (r1 - r0) * math.sin(t * math.pi / 2), z))
    rc, zc, rr = (_inner_r(GLASS_H - 0.003) + GLASS_WALL / 2), GLASS_H - 0.003, GLASS_WALL / 2
    for i in range(1, 6):
        z = INNER_FLOOR + (zc - INNER_FLOOR) * i / 5
        p.append((_inner_r(z) + GLASS_WALL, z))
    for i in range(1, 12):  # rounded rim
        a = math.pi * i / 12
        p.append((rc + rr * math.cos(a), zc + rr * math.sin(a)))
    for i in range(0, 6):
        z = zc - (zc - (INNER_FLOOR + 0.004)) * i / 5
        p.append((_inner_r(z), z))
    # fillet into inner floor
    rf = _inner_r(INNER_FLOOR)
    for i in range(1, 5):
        a = math.pi / 2 * i / 4
        p.append((rf - 0.004 + 0.004 * math.cos(a), INNER_FLOOR + 0.004 - 0.004 * math.sin(a)))
    p += [(0.07, INNER_FLOOR), (0.03, INNER_FLOOR), (0.0, INNER_FLOOR)]
    return p


def _build_glass():
    me = _lathe("Glass", _glass_profile(), 128)
    g = _link(bpy.data.objects.new("Glass", me))
    g.location = GLASS_CENTER
    me.materials.append(_glass_material())
    return g


def _cam_dirs():
    u = (CAM_END - GLASS_CENTER)
    u.z = 0
    u.normalize()
    v = Vector((-u.y, u.x, 0))       # lateral (camera-right-ish)
    return u, v


def _build_liquid(mat):
    N = 96            # segments
    M = 30            # radial rings on top surface
    K = 6             # side rings
    zb = INNER_FLOOR + 0.001
    gap = 0.0006
    u, v = _cam_dirs()
    EYE_FWD, EYE_SIDE = 0.012, 0.030
    ears = [(-0.072 * u + s * 0.048 * v) for s in (-1, 1)]

    def rliq(z):
        return _inner_r(z) - gap

    # parametric description of every vertex: (kind, s or h, angle)
    params = []
    params.append(("top", 0.0, 0.0))
    for i in range(1, M + 1):
        t = i / M
        s = t * (1.7 - 0.7 * t)
        for k in range(N):
            params.append(("top", s, 2 * math.pi * k / N))
    for j in range(1, K + 1):
        h = 1 - j / K
        for k in range(N):
            params.append(("side", h, 2 * math.pi * k / N))
    params.append(("bottom", 0.0, 0.0))

    def meniscus(s, r_wall):
        d = (1 - s) * r_wall
        return 0.0045 * math.exp(-d / 0.0035)

    def position(p, top_z, with_meniscus):
        kind, s, a = p
        if kind == "top":
            zt = top_z
            r = s * rliq(zt)
            if with_meniscus:
                zt += meniscus(s, rliq(top_z))
            return Vector((r * math.cos(a), r * math.sin(a), zt))
        if kind == "side":
            ztop = top_z + (meniscus(1, rliq(top_z)) if with_meniscus else 0.0)
            z = zb + (ztop - zb) * s
            r = rliq(z)
            return Vector((r * math.cos(a), r * math.sin(a), z))
        return Vector((0, 0, zb))

    empty_top = zb + 0.0008
    basis = [position(p, empty_top, False) for p in params]
    full = [position(p, LIQUID_TOP, True) for p in params]

    faces = []
    idx_top = lambda i, k: 1 + (i - 1) * N + (k % N)
    for k in range(N):
        faces.append((0, idx_top(1, k), idx_top(1, k + 1)))
    for i in range(1, M):
        for k in range(N):
            faces.append((idx_top(i, k), idx_top(i + 1, k), idx_top(i + 1, k + 1), idx_top(i, k + 1)))
    side0 = 1 + M * N
    idx_side = lambda j, k: (idx_top(M, k) if j == 0 else side0 + (j - 1) * N + (k % N))
    for j in range(K):
        for k in range(N):
            faces.append((idx_side(j, k), idx_side(j + 1, k), idx_side(j + 1, k + 1), idx_side(j, k + 1)))
    bot = len(params) - 1
    for k in range(N):
        faces.append((idx_side(K, k), bot, idx_side(K, k + 1)))

    me = bpy.data.meshes.new("Liquid")
    me.from_pydata([tuple(b) for b in basis], [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    for poly in me.polygons:
        poly.use_smooth = True
    me.materials.append(mat)

    liq = _link(bpy.data.objects.new("Liquid", me))
    liq.location = GLASS_CENTER

    # vertex group for the free surface
    vg = liq.vertex_groups.new(name="Top")
    for i, p in enumerate(params):
        if p[0] == "top":
            w = 1.0 - 0.75 * _smoothstep(0.8, 1.0, p[1])
            vg.add([i], w, "REPLACE")

    # shape keys
    kb_basis = liq.shape_key_add(name="Basis", from_mix=False)
    kb_fill = liq.shape_key_add(name="Fill", from_mix=False)
    for i, co in enumerate(full):
        kb_fill.data[i].co = co

    def delta_key(name, fn, smin=-1.0):
        kb = liq.shape_key_add(name=name, from_mix=False)
        kb.relative_key = kb_fill
        kb.slider_min = smin
        kb.slider_max = 1.0
        for i, (p, co) in enumerate(zip(params, full)):
            d = fn(p, co)
            kb.data[i].co = co + Vector((0, 0, d))
        return kb

    def height_frac(p):
        if p[0] == "top":
            return 1.0
        if p[0] == "side":
            return p[1]
        return 0.0

    kb_tx = delta_key("TiltX", lambda p, co: 0.05 * co.x * height_frac(p))
    kb_ty = delta_key("TiltY", lambda p, co: 0.05 * co.y * height_frac(p))

    def ear_fn(p, co):
        if p[0] != "top":
            return 0.0
        tot = 0.0
        for c in ears:
            dx, dy = co.x - c.x, co.y - c.y
            a = dx * u.x + dy * u.y          # along view dir
            b = dx * v.x + dy * v.y          # lateral
            # slightly triangular: narrower toward the top/back
            d = math.sqrt((a / 0.019) ** 2 + (b / (0.021 - 0.005 * max(-1, min(1, a / 0.019)))) ** 2)
            if d < 1:
                tot += 0.014 * (1 - d) ** 1.6
        return tot

    kb_ears = delta_key("Ears", ear_fn, 0.0)

    # modifiers: animated noise displacement + impact ripples on the free surface
    drv = _link(bpy.data.objects.new("LiquidNoiseDriver", None))
    drv.location = GLASS_CENTER
    tex = bpy.data.textures.new("LiquidNoise", "CLOUDS")
    tex.noise_scale = 0.045
    tex.noise_depth = 1
    disp = liq.modifiers.new("Slosh", "DISPLACE")
    disp.texture = tex
    disp.texture_coords = "OBJECT"
    disp.texture_coords_object = drv
    disp.direction = "Z"
    disp.vertex_group = "Top"
    disp.mid_level = 0.5
    for ofs in (152, 163):
        wv = liq.modifiers.new("Ripple%d" % ofs, "WAVE")
        wv.use_normal = False
        wv.use_x = True
        wv.use_y = True
        wv.vertex_group = "Top"
        wv.time_offset = ofs
        wv.height = 0.0035
        wv.width = 0.035
        wv.narrowness = 1.5
        wv.speed = 0.0045
        wv.damping_time = 45
        wv.lifetime = 0

    # visibility: appears at the start of the fill
    for f, hide in ((FRAME_START, True), (FILL_START - 1, True), (FILL_START, False)):
        liq.hide_render = hide
        liq.hide_viewport = hide
        liq.keyframe_insert("hide_render", frame=f)
        liq.keyframe_insert("hide_viewport", frame=f)

    return liq, kb_fill, kb_tx, kb_ty, kb_ears, disp, drv


def _slosh_state(f):
    """Returns (fill, envelope, tiltx, tilty)."""
    fill = _smoothstep(FILL_START, FILL_END, f)
    # small overshoot at the end of the rise
    fill += 0.03 * math.sin(math.pi * _smoothstep(FILL_END - 6, FILL_END + 10, f))
    fill = min(fill, 1.04)
    if f < FILL_START:
        env = 0.0
    else:
        env = _smoothstep(FILL_START, 158, f) * (math.exp(-(f - 164) / 13.0) if f > 164 else 1.0)
    ph = 2 * math.pi * (f - FILL_START) / 15.0
    tx = env * math.sin(ph)
    ty = 0.6 * env * math.sin(ph * 1.13 + 1.3)
    return fill, env, tx, ty


def _sphere_mesh(name, rings=32, segs=48, r=1.0):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=r)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    return me


def _lid_mesh(name, upper, theta_open, theta_closed, R=1.07, rings=10, segs=48):
    """Spherical cap around +Z (upper) or -Z (lower); shape key 'Closed' extends the cap."""
    def verts(theta_max):
        vs = [(0.0, 0.0, R if upper else -R)]
        for i in range(1, rings + 1):
            th = theta_max * i / rings
            for k in range(segs):
                a = 2 * math.pi * k / segs
                z = R * math.cos(th)
                vs.append((R * math.sin(th) * math.cos(a), R * math.sin(th) * math.sin(a), z if upper else -z))
        return vs
    faces = []
    for k in range(segs):
        faces.append((0, 1 + k, 1 + (k + 1) % segs))
    for i in range(1, rings):
        for k in range(segs):
            a0 = 1 + (i - 1) * segs
            a1 = 1 + i * segs
            faces.append((a0 + k, a1 + k, a1 + (k + 1) % segs, a0 + (k + 1) % segs))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts(theta_open), [], faces)
    me.update()
    for p in me.polygons:
        p.use_smooth = True
    return me, verts(theta_closed)


def _build_eyes(liq_mat, kb_slosh_fn):
    sc = bpy.context.scene
    cam = sc.camera
    u, v = _cam_dirs()
    eye_mat = _eye_material()
    EYE_R = 0.0165

    root = _link(bpy.data.objects.new("LiquidEyesRoot", None))
    root.empty_display_size = 0.03
    root_local = -0.028 * u     # relative to glass centre (horizontal)

    # gaze target: child of the camera so the glance is relative to the moving camera
    gaze = _link(bpy.data.objects.new("LiquidEyeGaze", None))
    gaze.empty_display_size = 0.05
    if cam:
        gaze.parent = cam
    # camera local: x right, y up, -z forward. Look off to screen-left (where the cat came from), then at camera
    keys = [(FRAME_START, (-1.4, -0.15, 0.0)), (186, (-1.4, -0.15, 0.0)), (192, (0.0, 0.0, 0.0)),
            (212, (0.0, 0.0, 0.0)), (215, (0.45, 0.25, 0.0)), (221, (0.45, 0.25, 0.0)), (224, (0.0, 0.0, 0.0))]
    for f, loc in keys:
        gaze.location = loc
        gaze.keyframe_insert("location", frame=f)

    eyes = []
    for side, sgn in (("L", 1), ("R", -1)):
        # .L is the cat's left = camera's right when facing the camera
        e = _link(bpy.data.objects.new("LiquidEye." + side, _sphere_mesh("LiquidEye." + side)))
        e.data.materials.append(eye_mat)
        e.parent = root
        off = sgn * 0.030 * v
        e.location = (off.x, off.y, 0.0045)
        e.scale = (EYE_R, EYE_R, EYE_R)
        dt = e.constraints.new("DAMPED_TRACK")
        dt.target = gaze
        dt.track_axis = "TRACK_NEGATIVE_Y"
        eyes.append(e)
        for lid_name, upper, t_open, t_closed in (("LidUpper", True, math.radians(60), math.radians(118)),
                                                  ("LidLower", False, math.radians(46), math.radians(66))):
            me, closed = _lid_mesh("LiquidEye%s.%s" % (lid_name, side), upper, t_open, t_closed)
            me.materials.append(liq_mat)
            lid = _link(bpy.data.objects.new("LiquidEye%s.%s" % (lid_name, side), me))
            lid.parent = e
            lid.shape_key_add(name="Basis", from_mix=False)
            kb = lid.shape_key_add(name="Closed", from_mix=False)
            for i, co in enumerate(closed):
                kb.data[i].co = co
            # blinks
            kb.value = 0.0
            kb.keyframe_insert("value", frame=FRAME_START)
            for b in BLINKS:
                for f, val in ((b - 3, 0.0), (b, 1.0), (b + 1, 1.0), (b + 5, 0.0)):
                    kb.value = val
                    kb.keyframe_insert("value", frame=f)
            # eyes "open" from squinted while emerging
            for f, val in ((EYES_APPEAR[0], 0.7), (EYES_APPEAR[1] + 4, 0.0)):
                kb.value = val
                kb.keyframe_insert("value", frame=f)

    # appear: scale up from 0, with overshoot
    for f, s in ((FRAME_START, 0.0), (EYES_APPEAR[0], 0.0), (EYES_APPEAR[0] + 5, 1.15),
                 (EYES_APPEAR[1] + 2, 0.95), (EYES_APPEAR[1] + 6, 1.0)):
        root.scale = (s, s, s)
        root.keyframe_insert("scale", frame=f)
    for ob in eyes + [c for e in eyes for c in e.children]:
        for f, hide in ((FRAME_START, True), (EYES_APPEAR[0] - 1, True), (EYES_APPEAR[0], False)):
            ob.hide_render = hide
            ob.keyframe_insert("hide_render", frame=f)

    # bob with the surface (baked per frame)
    for f in range(FRAME_START, FRAME_END + 1):
        fill, env, tx, ty = kb_slosh_fn(f)
        zs = INNER_FLOOR + 0.001 + (LIQUID_TOP - INNER_FLOOR - 0.001) * fill
        zs += 0.05 * (tx * root_local.x + ty * root_local.y)
        bob = 0.0012 * math.sin(2 * math.pi * f / 40.0) * _smoothstep(170, 185, f)
        bob += 0.004 * env * math.sin(2 * math.pi * (f - FILL_START) / 11.0)
        root.location = (GLASS_CENTER.x + root_local.x, GLASS_CENTER.y + root_local.y, zs + bob)
        root.keyframe_insert("location", frame=f)
        # tiny rocking with the slosh
        root.rotation_euler = (0.25 * ty + 0.03 * math.sin(f / 9.0) * _smoothstep(170, 185, f),
                               -0.25 * tx, 0.0)
        root.keyframe_insert("rotation_euler", frame=f)
    return eyes


def build_glass_and_liquid():
    glass = _build_glass()
    liq_mat = _liquid_material()
    liq, kb_fill, kb_tx, kb_ty, kb_ears, disp, drv = _build_liquid(liq_mat)

    for f in range(FRAME_START, FRAME_END + 1):
        fill, env, tx, ty = _slosh_state(f)
        kb_fill.value = fill
        kb_fill.keyframe_insert("value", frame=f)
        kb_tx.value = tx
        kb_tx.keyframe_insert("value", frame=f)
        kb_ty.value = ty
        kb_ty.keyframe_insert("value", frame=f)
        ears = _smoothstep(168, 180, f) * (1 + 0.15 * math.sin((f - 168) / 3.0) * math.exp(-(max(0, f - 168)) / 15))
        kb_ears.value = ears
        kb_ears.keyframe_insert("value", frame=f)
        disp.strength = 0.012 * env + 0.0012
        disp.keyframe_insert("strength", frame=f)
    kb_fill.slider_max = 1.1
    # noise driver drifts/turns -> evolving surface
    for f, loc, rz in ((FRAME_START, (0, 0, 0), 0.0), (FRAME_END, (0.06, -0.04, 0.35), 1.2)):
        drv.location = GLASS_CENTER + Vector(loc)
        drv.rotation_euler = (0, 0, rz)
        drv.keyframe_insert("location", frame=f)
        drv.keyframe_insert("rotation_euler", frame=f)
    _set_interp(drv, "LINEAR")

    eyes = _build_eyes(liq_mat, _slosh_state)
    rc = bpy.data.collections.get("StripLightReceivers")
    if rc:
        for ob in [glass, liq] + eyes:
            if ob.name not in rc.objects:
                rc.objects.link(ob)
    bpy.context.scene.frame_set(FRAME_START)
    return glass


# ----------------------------------------------------------------------------
# standalone test
# ----------------------------------------------------------------------------
def _placeholder_cat():
    bpy.ops.mesh.primitive_uv_sphere_add(radius=1, location=(0.45, 0, 0.17))
    o = bpy.context.active_object
    o.name = "CatPlaceholder"
    o.scale = (0.23, 0.08, 0.09)
    m = _new_mat("PlaceholderBlack")
    _principled(m).inputs["Base Color"].default_value = (0.01, 0.01, 0.01, 1)
    _principled(m).inputs["Roughness"].default_value = 0.5
    o.data.materials.append(m)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=0.055, location=(0.68, 0, 0.25))
    h = bpy.context.active_object
    h.name = "CatPlaceholderHead"
    h.data.materials.append(m)
    # only stands in during the walk part
    for ob in (o, h):
        for f, hide in ((1, False), (167, False), (168, True)):
            ob.hide_render = hide
            ob.keyframe_insert("hide_render", frame=f)
    return o


def _render_tests(frames, pct=50, samples=24):
    import sys
    sc = bpy.context.scene
    out = os.path.join(HERE, "test_renders")
    os.makedirs(out, exist_ok=True)
    sc.render.image_settings.file_format = "PNG"
    sc.render.resolution_percentage = pct
    sc.eevee.taa_render_samples = samples
    for f in frames:
        sc.frame_set(f)
        sc.render.filepath = os.path.join(out, "scene_f%03d.png" % f)
        bpy.ops.render.render(write_still=True)
        print("rendered", sc.render.filepath)
        sys.stdout.flush()


if __name__ == "__main__":
    import sys
    reset_and_setup()
    build_glass_and_liquid()
    _placeholder_cat()
    frames = [1, 150, 170, 190, 200, 239]
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if argv:
        frames = [int(a) for a in argv[0].split(",")]
    pct = int(argv[1]) if len(argv) > 1 else 50
    _render_tests(frames, pct)
