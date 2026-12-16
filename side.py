"""Pure side-view variant for the game artifact (higher quality).

blender.exe -b --factory-startup --python-exit-code 1 -P side.py -- [--stills 1,60,...] [--frames OUTDIR] [--res-pct N]
- Camera looks straight along +Y (no rotation, no tracking) and only trucks sideways along X,
  following the cat during the walk and settling on the glass.
- Liquid eyes are pressed against the glass side wall, facing the camera.
"""
import sys, os, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
from mathutils import Vector
import scene_build, cat_build

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if i + 1 < len(argv) else True
    return None

CAM_Y, CAM_Z, LENS = -2.20, 0.36, 50
GX, GY = 0.90, 0.0
# --view: side (camera at -Y), side2 (camera at +Y), front (+X), back (-X), top (overhead)
VIEW = arg("--view") or "side"
# final camera position per view: the liquid eyes/ears are laid out facing it
VIEW_END = {
    "side":  Vector((GX, CAM_Y, CAM_Z)),
    "side2": Vector((GX, -CAM_Y, CAM_Z)),
    "front": Vector((1.85, -0.35, 0.45)),
    "back":  Vector((0.05, -0.30, 0.42)),
    "top":   Vector((GX, CAM_Y, CAM_Z)),      # eyes side by side along X, ears toward +Y (screen up)
}
scene_build.CAM_END = VIEW_END[VIEW]
cat_build.USE_FUR = False    # clean silhouette, no hair strands
cat_build.SOFT = True        # smooth soft-black coat, shape kept
cat_build.POUR_V2 = True     # funnel into the glass, limp tail, folding hind legs
scene_build.reset_and_setup()
scene_build.build_glass_and_liquid()
cat_build.build_and_animate_cat()
sc = bpy.context.scene

def smooth(a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)

# ---------------- quality ----------------
sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
sc.render.resolution_percentage = 100
ee = sc.eevee
ee.taa_render_samples = 80
for attr, val in (("use_shadows", True), ("shadow_ray_count", 3), ("shadow_step_count", 12),
                  ("use_raytracing", True), ("fast_gi_resolution", "1")):
    if hasattr(ee, attr):
        try: setattr(ee, attr, val)
        except Exception: pass
try:
    ee.ray_tracing_options.resolution_scale = "1"
except Exception:
    pass
sc.render.filter_size = 0.9          # crisper edges (1.5 default is soft)

# light sharpen in the compositor for clean outlines
def add_sharpen(fac=0.14):
    sc.use_nodes = True
    nt = sc.node_tree
    rl = next((n for n in nt.nodes if n.type == "R_LAYERS"), None) or nt.nodes.new("CompositorNodeRLayers")
    comp = next((n for n in nt.nodes if n.type == "COMPOSITE"), None) or nt.nodes.new("CompositorNodeComposite")
    flt = nt.nodes.new("CompositorNodeFilter")
    flt.filter_type = "SHARPEN_DIAMOND"
    flt.inputs["Fac"].default_value = fac
    nt.links.new(rl.outputs["Image"], flt.inputs["Image"])
    nt.links.new(flt.outputs["Image"], comp.inputs["Image"])
    sc.render.use_compositing = True
try:
    add_sharpen()
except Exception as ex:
    print("SHARPEN_SKIPPED", ex)

# ---------------- glass: blended transparent + fresnel gloss ----------------
# EEVEE's raytraced refraction fails through the thick lathed glass at this angle (falls back to the
# dark world probe and hides the eyes), so the side view uses a classic transparent/glossy glass.
def fake_glass():
    m = bpy.data.materials.new("GlassSide")
    m.use_nodes = True
    nt = m.node_tree; N = nt.nodes; L = nt.links
    N.clear()
    out = N.new("ShaderNodeOutputMaterial")
    tr = N.new("ShaderNodeBsdfTransparent"); tr.inputs["Color"].default_value = (0.96, 0.98, 0.97, 1)
    gl = N.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = 0.03
    gl.inputs["Color"].default_value = (1, 1, 1, 1)
    fr = N.new("ShaderNodeFresnel"); fr.inputs["IOR"].default_value = 1.5
    lw = N.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.08
    edge = N.new("ShaderNodeMath"); edge.operation = "MAXIMUM"
    L.new(fr.outputs[0], edge.inputs[0]); L.new(lw.outputs["Facing"], edge.inputs[1])
    gain = N.new("ShaderNodeMath"); gain.operation = "MULTIPLY"; gain.inputs[1].default_value = 0.55
    gain.use_clamp = True
    L.new(edge.outputs[0], gain.inputs[0])
    mix = N.new("ShaderNodeMixShader")
    L.new(gain.outputs[0], mix.inputs[0]); L.new(tr.outputs[0], mix.inputs[1]); L.new(gl.outputs[0], mix.inputs[2])
    L.new(mix.outputs[0], out.inputs["Surface"])
    m.surface_render_method = "BLENDED"
    m.use_backface_culling = False
    try: m.use_transparency_overlap = True
    except Exception: pass
    return m
glass = bpy.data.objects["Glass"]
glass.data.materials.clear()
glass.data.materials.append(fake_glass())

# ---------------- per-view set dressing ----------------
from mathutils import Matrix
S_MIRROR = Matrix.Diagonal((1.0, -1.0, 1.0, 1.0))
if VIEW == "side2":
    # mirror the room (wall, baseboard, every light) across the walk line so the far side is lit the same way
    for ob in bpy.data.objects:
        if ob.type == "LIGHT" or ob.name in ("Wall", "Baseboard"):
            ob.matrix_world = S_MIRROR @ ob.matrix_world @ S_MIRROR
elif VIEW in ("front", "back"):
    wall = bpy.data.objects["Wall"]
    base = bpy.data.objects["Baseboard"]
    far = wall.copy(); far.data = wall.data.copy(); sc.collection.objects.link(far); far.name = "FarWall"
    fb = base.copy(); sc.collection.objects.link(fb); fb.name = "FarBaseboard"
    if VIEW == "front":   # wall behind the cat's start, key light by the camera (as in the front study)
        far.location = (-1.9, 0.0, 2.0); far.rotation_euler = (math.radians(90), 0, math.radians(90))
        fb.location = (-1.88, 0, 0.05); fb.rotation_euler = (0, 0, math.radians(90))
        ld = bpy.data.lights.new("FrontKey", "AREA")
        ld.energy = 70; ld.size = 1.6; ld.color = (1.0, 0.86, 0.68); ld.specular_factor = 0.6
        fk = bpy.data.objects.new("FrontKey", ld); sc.collection.objects.link(fk)
        fk.location = (2.3, -1.4, 1.4)
        fk.rotation_euler = (Vector((0.2, 0, 0.2)) - fk.location).to_track_quat("-Z", "Y").to_euler()
    else:                 # wall beyond the glass (past the fill light so it is not blocked)
        far.location = (3.1, 0.0, 2.0); far.rotation_euler = (math.radians(90), 0, math.radians(-90))
        fb.location = (3.08, 0, 0.05); fb.rotation_euler = (0, 0, math.radians(90))

# ---------------- camera ----------------
cam = bpy.data.objects["Camera"]
tgt = bpy.data.objects.get("CamTarget")
for c in list(cam.constraints):
    cam.constraints.remove(c)
for ob in (cam, tgt):
    if ob:
        ob.animation_data_clear()
cam.data.animation_data_clear()
cam.rotation_mode = "XYZ"
cam.data.lens = LENS
cam.data.dof.use_dof = False        # everything in focus: sharper cat

rig = bpy.data.objects["CatRig"]
pb = rig.pose.bones["root"]
cat_x = {}
for f in range(1, 125):
    sc.frame_set(f)
    cat_x[f] = (rig.matrix_world @ pb.head).x
LEAD = 0.15
follow_end = min(0.62, cat_x[110] + LEAD)


def truck_x(f):
    """side/top: follow the cat along X, then settle on the glass"""
    if f <= 110:
        return max(-0.75, min(follow_end, cat_x[f] + LEAD))
    return follow_end + (GX - follow_end) * smooth(116, 152, f)


def keyed(f, keys):
    """smoothstep interpolation through (frame, value) keys; values are tuples or floats"""
    if f <= keys[0][0]:
        return keys[0][1]
    for (f0, a), (f1, b) in zip(keys, keys[1:]):
        if f <= f1:
            t = smooth(f0, f1, f)
            if isinstance(a, tuple):
                return tuple(x + (y - x) * t for x, y in zip(a, b))
            return a + (b - a) * t
    return keys[-1][1]


FRONT_CAM = [(1, (2.40, -0.70, 0.55)), (110, (2.40, -0.70, 0.55)), (124, (2.40, -0.70, 0.62)),
             (134, (2.40, -0.70, 0.66)), (150, (2.25, -0.60, 0.62)), (200, (1.95, -0.40, 0.48)),
             (240, tuple(VIEW_END["front"]))]
FRONT_TGT = [(1, (0.05, 0.05, 0.20)), (110, (0.05, 0.05, 0.20)), (124, (0.45, 0.03, 0.34)),
             (134, (0.65, 0.02, 0.40)), (150, (0.85, 0.01, 0.24)), (200, (0.90, 0.0, 0.16)), (240, (0.90, 0.0, 0.15))]
FRONT_LENS = [(1, 42.0), (110, 42.0), (124, 33.0), (150, 33.0), (200, 42.0), (240, 42.0)]


def back_cam(f):
    if f <= 110:
        return (max(-1.95, cat_x[f] - 1.05), -0.40, 0.42)
    c110 = (cat_x[110] - 1.05, -0.40, 0.42)
    # pull back and up for the jump so the whole arc stays in frame, then dolly in on the glass
    return keyed(f, [(110, c110), (128, (-0.70, -0.50, 0.55)), (150, (-0.45, -0.45, 0.52)),
                     (175, (-0.20, -0.38, 0.46)), (215, tuple(VIEW_END["back"])), (240, tuple(VIEW_END["back"]))])


def back_tgt(f):
    if f <= 110:
        return (cat_x[f] + 0.70, 0.0, 0.16)
    return keyed(f, [(110, (cat_x[110] + 0.70, 0.0, 0.16)), (124, (0.60, 0.0, 0.38)), (132, (0.72, 0.0, 0.48)),
                     (142, (0.85, 0.0, 0.36)), (152, (0.90, 0.0, 0.24)), (170, (0.90, 0.0, 0.15)),
                     (240, (0.90, 0.0, 0.15))])


def cam_state(f):
    """(camera location, target location or None, lens) for frame f of the main clip"""
    if VIEW == "side":
        return (truck_x(f), CAM_Y, CAM_Z), None, LENS
    if VIEW == "side2":
        return (truck_x(f), -CAM_Y, CAM_Z), None, LENS
    if VIEW == "top":
        # rises a little while the cat leaps toward the lens, then lowers onto the glass
        return (truck_x(f), 0.0, keyed(f, [(1, 1.90), (116, 1.90), (130, 2.30), (142, 2.15), (175, 1.25)])), None, LENS
    if VIEW == "front":
        return keyed(f, FRONT_CAM), keyed(f, FRONT_TGT), keyed(f, FRONT_LENS)
    return back_cam(f), back_tgt(f), keyed(f, [(1, 35.0), (116, 35.0), (126, 26.0), (156, 26.0), (215, 45.0)])


ROT = {"side": (math.radians(90), 0, 0),              # looks along +Y, level
       "side2": (math.radians(90), 0, math.radians(180)),  # looks along -Y, level
       "top": (0, 0, 0)}                               # looks straight down, +X to the right
if VIEW in ROT:
    cam.rotation_euler = ROT[VIEW]
else:
    con = cam.constraints.new("TRACK_TO")
    con.target = tgt
    con.track_axis = "TRACK_NEGATIVE_Z"
    con.up_axis = "UP_Y"


def key_camera(f, state):
    loc, tl, lens = state
    cam.location = loc
    cam.keyframe_insert("location", frame=f)
    if tl is not None:
        tgt.location = tl
        tgt.keyframe_insert("location", frame=f)
    cam.data.lens = lens
    cam.data.keyframe_insert("lens", frame=f)


for f in range(1, 241):
    key_camera(f, cam_state(f))

# ---------------- liquid eyes ----------------
# side/front/back views: pressed against the glass wall on the camera's side, looking out.
# top view: keep scene_build's eyes floating on the liquid surface, looking up.
if VIEW != "top":
    root = bpy.data.objects["LiquidEyesRoot"]
    EYE_Z = 0.15
    EYE_R_CENTER = 0.106          # front of the 0.0165 eye sphere just reaches into the glass wall
    u = VIEW_END[VIEW] - Vector((GX, GY, 0)); u.z = 0; u.normalize()
    for f in range(1, 241):
        bob = 0.0015 * math.sin(2 * math.pi * f / 46.0) * smooth(176, 190, f)
        root.location = (GX + u.x * EYE_R_CENTER, GY + u.y * EYE_R_CENTER, EYE_Z + bob)
        root.keyframe_insert("location", frame=f)
        root.rotation_euler = (0.0, 0.0, 0.02 * math.sin(f / 13.0) * smooth(176, 190, f))
        root.keyframe_insert("rotation_euler", frame=f)

# ---------------- stop segments: from walk frame S the cat comes to a natural halt ----------------
# Root stays put; the paw in the air lands, the foot furthest behind steps up, body/head settle with a
# small forward lean, tail lifts and relaxes. Played backwards, the same frames start the walk again.
# Keyed at negative frames (everything else there holds its frame-1 state, same as during the walk).
STOPS = [6, 14, 22, 29, 37, 45, 53, 61, 69, 77, 86]
SEG = 12
SEG_BASE = -400
SEG_STEP = 20
D = math.radians


def seg_frame(k, j):
    return SEG_BASE + k * SEG_STEP + j


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def settle_pose(S, j):
    Mroot, spine_off, rot, feet = cat_build.frame_pose(S)
    t = j / (SEG - 1)
    xr = cat_build.root_x(S)
    root_off = Vector((xr, 0, 0))                     # walk root is a pure x translation
    e1 = ease(j / 6.0)
    e2 = ease((j - 4) / 7.0)
    info = {}
    for name in feet:
        p, pitch, us = cat_build.gait_foot(name, xr)
        n = cat_build.FEET[name][0]
        info[name] = (p, us, (xr + n.x) - p.x, n)
    behind = [nm for nm in feet if info[nm][1] is None and info[nm][2] > 0.045]
    stepper = max(behind, key=lambda nm: info[nm][2]) if behind else None
    out = {}
    for name, (pos, pitch, joint) in feet.items():
        p, us, gap, n = info[name]
        front = name.startswith("f")
        L = cat_build.L_CARP if front else cat_build.L_META
        th = D(20) if front else D(16)
        off_t = L * Vector((-math.sin(th), 0, math.cos(th)))
        off0 = joint - pos
        if us is not None:                 # paw in the air: comes down a little ahead of where it is
            tgt = Vector((p.x + max(0.0, gap) * 0.6, n.y, n.z)) - root_off
            e = e1
            arc = 0.006 * math.sin(math.pi * e)
        elif name == stepper:              # trailing foot steps up under the body
            tgt = Vector((p.x + gap - 0.01, n.y, n.z)) - root_off
            e = e2
            arc = 0.022 * math.sin(math.pi * e)
        else:
            out[name] = (pos, pitch, joint)
            continue
        np_ = pos.lerp(tgt, e)
        np_.z += arc
        npitch = pitch * (1 - e) + D(35) * math.sin(math.pi * e) * (0 if us is not None else 1)
        out[name] = (np_, npitch, np_ + off0.lerp(off_t, e))
    # body: momentum carries the chest forward/down a touch, then it settles; walk sway fades
    es = ease(t)
    dip = math.sin(math.pi * min(1.0, t * 1.2))
    so = spine_off + Vector((0, 0, -0.004 * dip))
    so.y *= (1 - es)
    r2 = {}
    for bn, (pt, yw, rl) in rot.items():
        k = 1 - 0.8 * es
        if bn == "spine1":
            pt += D(2.5) * dip
        elif bn == "neck":
            pt += D(-3) * dip
        elif bn == "head":
            pt += D(5) * dip - D(2) * es
        elif bn == "tail1":
            pt += D(7) * math.sin(math.pi * t)
        elif bn.startswith("tail"):
            pt += D(-3) * math.sin(math.pi * t)
        r2[bn] = (pt, yw * k, rl * k)
    return Mroot, so, r2, out


rig = bpy.data.objects["CatRig"]
pbs_rest3 = {pb.name: pb.bone.matrix_local.to_3x3() for pb in rig.pose.bones}
pbs_head = {pb.name: pb.bone.head_local.copy() for pb in rig.pose.bones}
for k, S in enumerate(STOPS):
    for j in range(SEG):
        f = seg_frame(k, j)
        cat_build.key_pose(rig, f, *settle_pose(S, j), rest3=pbs_rest3, resthead=pbs_head)
        key_camera(f, cam_state(S))         # camera holds where it was at walk frame S

sc.frame_set(1)

stills = arg("--stills")
pct = arg("--res-pct")
if pct:
    sc.render.resolution_percentage = int(pct)
if arg("--samples"):
    ee.taa_render_samples = int(arg("--samples"))
STILL_DIR = os.path.join(HERE, "render", "side_stills" if VIEW == "side" else "view_stills_" + VIEW)
if stills:
    sc.render.image_settings.file_format = "PNG"
    for tok in stills.split(","):
        if ":" in tok:                      # k:j -> stop segment frame
            k, j = (int(x) for x in tok.split(":"))
            f, nm = seg_frame(k, j), f"s{k:02d}_{j:02d}.png"
        else:
            f, nm = int(tok), f"f{int(tok):03d}.png"
        sc.frame_set(f)
        sc.render.filepath = os.path.join(STILL_DIR, nm)
        bpy.ops.render.render(write_still=True)

out = arg("--frames")
if out:
    out = os.path.abspath(out)
    os.makedirs(out, exist_ok=True)
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 95
    sc.render.use_file_extension = True
    if not arg("--segments-only"):
        sc.render.filepath = os.path.join(out, "f")
        bpy.ops.render.render(animation=True)
    for k in range(len(STOPS)):
        for j in range(SEG):
            sc.frame_set(seg_frame(k, j))
            sc.render.filepath = os.path.join(out, f"s{k:02d}_{j:02d}.jpg")
            bpy.ops.render.render(write_still=True)
    # playback order for the game video: main clip, 6 hold frames, then per stop point
    # [stop 0..11][start = stop 11..0][walk S+1..S+4 so a late seek still shows the right pose]
    order = [f"f{f:04d}.jpg" for f in range(1, 241)] + ["f0240.jpg"] * 6
    for k, S in enumerate(STOPS):
        order += [f"s{k:02d}_{j:02d}.jpg" for j in range(SEG)]
        order += [f"s{k:02d}_{j:02d}.jpg" for j in reversed(range(SEG))]
        order += [f"f{f:04d}.jpg" for f in range(S + 1, S + 5)]
    with open(os.path.join(out, "order.txt"), "w") as fh:
        fh.write("\n".join(order))
    print("STOPS", STOPS)
