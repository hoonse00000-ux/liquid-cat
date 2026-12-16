# Build the full-quality kitchen scene -> assets/kitchen_full.blend (+ game/colliders.json)
import bpy, bmesh, math, random, json, os, sys
from mathutils import Vector, Matrix, Euler
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import importlib, lib, mats
importlib.reload(lib); importlib.reload(mats)
from lib import *
from mats import *

ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
TEX = os.path.join(HERE, 'tex'); os.makedirs(TEX, exist_ok=True)
random.seed(11)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
lib.COLS.clear()

RW, RD, RH = 4.5, 5.5, 2.6
X0, X1, Y0, Y1 = -RW / 2, RW / 2, -RD / 2, RD / 2
COLL = {'boxes': [], 'circles': []}
CAM = Vector((-1.25, -0.45, 0.08))
CYAW, CPITCH, CLENS = math.radians(14.0), math.radians(8.0), 16.0

def cbox(name, cx, cy, w, d, rot=0.0):
    COLL['boxes'].append(dict(name=name, bx=cx, by=cy, w=w, d=d, rot=rot))

def ccirc(name, cx, cy, r):
    COLL['circles'].append(dict(name=name, bx=cx, by=cy, r=r))

# ------------------------------------------------------------------ materials
M = {}
M['floor'] = mat_floor()
M['tile'] = mat_tiles()
M['paint'] = mat_paint('M_WallPaint', '#f3ece3', 0.6)
M['ceiling'] = mat_paint('M_Ceiling', '#f6f0e8', 0.8)
M['white'] = mat_paint('M_CabinetWhite', '#f2eee8', 0.32, coat=0.15)
M['trim'] = mat_paint('M_TrimWhite', '#f5f1ec', 0.35)
M['kick'] = mat_paint('M_ToeKick', '#d9d2c8', 0.5)
M['enamel'] = simple_mat('M_FridgeEnamel', hexc('#f4efe6'), rough=0.18, coat=0.6, coat_rough=0.04)
M['chrome'] = simple_mat('M_Chrome', hexc('#e8e8ea'), rough=0.08, metal=1.0)
M['steel'] = simple_mat('M_Steel', hexc('#c9c9cc'), rough=0.28, metal=1.0)
M['darkglass'] = simple_mat('M_OvenGlass', hexc('#25201e'), rough=0.05, coat=1.0, coat_rough=0.02)
M['black'] = simple_mat('M_BlackPlastic', hexc('#2a2726'), rough=0.35)
M['grate'] = simple_mat('M_Grate', hexc('#3a3634'), rough=0.5, metal=0.6)
M['counter'] = mat_wood('M_CounterWood', '#c98a4e', '#9c6233', axis='X', scale=18.0, rough=0.3, coat=0.3)
M['woodZ'] = mat_wood('M_WoodLegs', '#d4934f', '#ad6b33', axis='Z', scale=34.0)
M['woodX'] = mat_wood('M_WoodBoardX', '#d69652', '#ad6b33', axis='X', scale=30.0)
M['woodY'] = mat_wood('M_WoodBoardY', '#d69652', '#ad6b33', axis='Y', scale=30.0)
M['shelf'] = mat_wood('M_ShelfWood', '#d39a5c', '#a96e3a', axis='X', scale=24.0)
M['rug'] = mat_gingham('M_RugGingham', 0.075, red='#a8191a', white='#f6ede2')
M['rug2'] = mat_gingham('M_RugGingham2', 0.05, red='#c53a35', white='#f6eee4')
M['towel'] = mat_gingham('M_TowelGingham', 0.022, red='#d23a36', white='#f7f0e8', axes='XZ', rough=0.8)
M['cushion'] = mat_gingham('M_CushionGingham', 0.045, red='#c9786f', white='#f6ece4', rough=0.85)
M['glass'] = mat_glass('M_Glass')
M['jarglass'] = mat_glass('M_JarGlass', rough=0.02)
M['water'] = mat_glass('M_Water', ior=1.333, rough=0.02)
M['winglass'] = mat_window_glass()
M['puddle'] = mat_puddle()
M['leaf'] = mat_leaf('M_PothosLeaf')
M['leaf2'] = mat_leaf('M_PlantLeaf', c1='#3c6e2c', c2='#6f9a3a', scale=14.0)
M['stem'] = simple_mat('M_Stem', hexc('#5c7a2a'), rough=0.5)
M['terracotta'] = simple_mat('M_Terracotta', hexc('#c8704a'), rough=0.6)
M['potwhite'] = simple_mat('M_PotWhite', hexc('#efe9e0'), rough=0.3, coat=0.3)
M['foliage'] = mat_foliage()
M['flower'] = simple_mat('M_FlowerYellow', hexc('#f6c825'), rough=0.5, sheen=0.3)
M['flowerc'] = simple_mat('M_FlowerCenter', hexc('#c9761c'), rough=0.6)
M['catmag'] = simple_mat('M_CatMagnet', hexc('#e9a83c'), rough=0.3, coat=0.5)
M['paperroll'] = simple_mat('M_PaperRoll', hexc('#f7f4ef'), rough=0.9)
M['lidwood'] = mat_wood('M_LidWood', '#c99158', '#9a6232', axis='Z', scale=30.0)
M['notes'] = [simple_mat('M_Note%d' % i, hexc(h), rough=0.85) for i, h in enumerate(
    ['#f7e7a1', '#f6c9c4', '#cfe6c7', '#f9f5ec', '#c9dcef', '#f3d6a6'])]
M['mag'] = [simple_mat('M_Magnet%d' % i, hexc(h), rough=0.3, coat=0.4) for i, h in enumerate(
    ['#d9443b', '#3b78c4', '#4ca35a', '#f1b62b', '#8a5ac4'])]
M['jarc'] = [simple_mat('M_JarFill%d' % i, hexc(h), rough=0.8) for i, h in enumerate(
    ['#e8d6a8', '#8a5a34', '#d9822e', '#b6452f', '#e9e2d0', '#6b8f3a', '#c9a55a'])]
M['rubber'] = simple_mat('M_Rubber', hexc('#2b2a2a'), rough=0.6)

# cat face decal image
def make_catface(path, N=256, SS=4):
    import numpy as np
    n = N * SS
    yy, xx = np.mgrid[0:n, 0:n]
    x = (xx + 0.5) / n * 2 - 1
    y = (yy + 0.5) / n * 2 - 1
    head = (x / 0.66) ** 2 + ((y + 0.12) / 0.56) ** 2 <= 1.0
    def tri(p, a, b, c):
        (px, py) = p
        def s(p1, p2):
            return (px - p2[0]) * (p1[1] - p2[1]) - (p1[0] - p2[0]) * (py - p2[1])
        d1, d2, d3 = s(a, b), s(b, c), s(c, a)
        neg = (d1 < 0) | (d2 < 0) | (d3 < 0)
        pos = (d1 > 0) | (d2 > 0) | (d3 > 0)
        return ~(neg & pos)
    earL = tri((x, y), (-0.66, 0.05), (-0.56, 0.82), (-0.12, 0.38))
    earR = tri((x, y), (0.66, 0.05), (0.56, 0.82), (0.12, 0.38))
    mask = (head | earL | earR).astype(np.float32)
    eyeL = ((x + 0.25) / 0.075) ** 2 + ((y + 0.02) / 0.1) ** 2 <= 1
    eyeR = ((x - 0.25) / 0.075) ** 2 + ((y + 0.02) / 0.1) ** 2 <= 1
    nose = ((x) / 0.05) ** 2 + ((y + 0.2) / 0.035) ** 2 <= 1
    rgb = np.zeros((n, n, 3), np.float32)
    grey = np.array([0.43, 0.42, 0.44]); light = np.array([0.86, 0.85, 0.83]); dk = np.array([0.30, 0.29, 0.31])
    rgb[:] = grey
    rgb[eyeL | eyeR] = light
    rgb[nose] = dk
    img = np.concatenate([rgb, mask[..., None]], axis=2)
    img = img.reshape(N, SS, N, SS, 4).mean(axis=(1, 3))
    im = bpy.data.images.new('CatFaceDecal', N, N, alpha=True)
    im.pixels = img.ravel().tolist()
    im.filepath_raw = path
    im.file_format = 'PNG'
    im.save()
    im.pack()
    return im

catimg = make_catface(os.path.join(TEX, 'catface.png'))
M['bowl'] = mat_ceramic_decal('M_BowlCeramic', catimg)

# ------------------------------------------------------------------ room shell
def plane(name, verts, mat, cname, group):
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in verts]
    bm.faces.new(vs)
    ob = bpy.data.objects.new(name, mesh_from_bm(name, bm))
    finish(ob, cname, mat, group)
    return ob

floor = plane('Floor', [(X0, Y0, 0), (X1, Y0, 0), (X1, Y1, 0), (X0, Y1, 0)], M['floor'], 'Room', 'floor')
plane('Ceiling', [(X0, Y0, RH), (X0, Y1, RH), (X1, Y1, RH), (X1, Y0, RH)], M['ceiling'], 'Room', 'walls')

T = 0.12  # wall thickness (outside the room)
# back window opening
BW0, BW1, BZ0, BZ1 = -0.72, 0.30, 1.05, 2.15
# front (sun) window opening
FW0, FW1, FZ0, FZ1 = -0.20, 1.10, 0.62, 2.12

def wall_with_hole(prefix, axis, pos, outward, span, hole):
    """axis 'y' wall lies in XZ plane at y=pos; outward = +1/-1 direction to outside."""
    a0, a1 = span
    pieces = []
    if hole:
        h0, h1, z0, z1 = hole
        pieces = [(a0, h0, 0, RH), (h1, a1, 0, RH), (h0, h1, 0, z0), (h0, h1, z1, RH)]
    else:
        pieces = [(a0, a1, 0, RH)]
    for i, (p0, p1, z0, z1) in enumerate(pieces):
        if axis == 'y':
            ob = box('%s_%d' % (prefix, i), (p1 - p0, T, z1 - z0), ((p0 + p1) / 2, pos + outward * T / 2, z0), M['tile'], 'Room', bevel=0, group='walls')
        else:
            ob = box('%s_%d' % (prefix, i), (T, p1 - p0, z1 - z0), (pos + outward * T / 2, (p0 + p1) / 2, z0), M['tile'], 'Room', bevel=0, group='walls')

wall_with_hole('WallBack', 'y', Y1, 1, (X0 - T, X1 + T), (BW0, BW1, BZ0, BZ1))
wall_with_hole('WallFront', 'y', Y0, -1, (X0 - T, X1 + T), (FW0, FW1, FZ0, FZ1))
wall_with_hole('WallLeft', 'x', X0, -1, (Y0, Y1), None)
wall_with_hole('WallRight', 'x', X1, 1, (Y0, Y1), None)

def window(prefix, x0, x1, z0, z1, wall_y, inward, cols, rows, mw=0.024):
    """Window frame + muntins in an opening of the wall at y=wall_y; inward=-1 if room is at y<wall_y."""
    fd = 0.10   # frame depth
    fw = 0.055  # frame width
    yc = wall_y - inward * (-T / 2)  # middle of wall thickness
    yc = wall_y + (T / 2) * (1 if inward < 0 else -1)
    W = x1 - x0; H = z1 - z0
    g = 'walls'
    box(prefix + '_FrameL', (fw, fd, H), (x0 + fw / 2, yc, z0), M['trim'], 'Room', bevel=0.008, group=g)
    box(prefix + '_FrameR', (fw, fd, H), (x1 - fw / 2, yc, z0), M['trim'], 'Room', bevel=0.008, group=g)
    box(prefix + '_FrameB', (W, fd, fw), ((x0 + x1) / 2, yc, z0), M['trim'], 'Room', bevel=0.008, group=g)
    box(prefix + '_FrameT', (W, fd, fw), ((x0 + x1) / 2, yc, z1 - fw), M['trim'], 'Room', bevel=0.008, group=g)
    md = 0.045
    for i in range(1, cols):
        x = x0 + fw + (W - 2 * fw) * i / cols
        w = mw * (1.8 if (cols % 2 == 0 and i == cols // 2) else 1.0)
        box(prefix + '_MunV%d' % i, (w, md, H - 2 * fw), (x, yc, z0 + fw), M['trim'], 'Room', bevel=0.005, segs=2, group=g)
    for j in range(1, rows):
        z = z0 + fw + (H - 2 * fw) * j / rows
        box(prefix + '_MunH%d' % j, (W - 2 * fw, md, mw), ((x0 + x1) / 2, yc, z - mw / 2), M['trim'], 'Room', bevel=0.005, segs=2, group=g)
    # inner sill
    room_side = wall_y + (0.0 if inward < 0 else 0.0)
    sy = wall_y - inward * 0.035 if False else (wall_y - 0.035 if wall_y > 0 else wall_y + 0.035)
    box(prefix + '_Sill', (W + 0.12, 0.09, 0.03), ((x0 + x1) / 2, sy, z0 - 0.03), M['trim'], 'Room', bevel=0.01, group=g)
    gname = 'GlassWindowBack' if wall_y > 0 else 'GlassWindowFront'
    gl = box(gname, (W - 2 * fw, 0.004, H - 2 * fw), ((x0 + x1) / 2, yc, z0 + fw), M['winglass'], 'Glass', bevel=0, group='glass')
    gl.visible_shadow = False

window('WinBack', BW0, BW1, BZ0, BZ1, Y1, -1, 4, 3)
window('WinFront', FW0, FW1, FZ0, FZ1, Y0, 1, 3, 3, mw=0.045)

# skirting boards on exposed walls
SK = 0.075
box('Skirt_Front', (RW, 0.014, SK), (0, Y0 + 0.007, 0), M['trim'], 'Room', bevel=0.004, segs=2, group='walls')
box('Skirt_Left', (0.014, 2.95, SK), (X0 + 0.007, Y0 + 2.95 / 2, 0), M['trim'], 'Room', bevel=0.004, segs=2, group='walls')
box('Skirt_Right', (0.014, 3.8, SK), (X1 - 0.007, Y0 + 1.9, 0), M['trim'], 'Room', bevel=0.004, segs=2, group='walls')

# outside: garden foliage behind back window
fol = plane('Foliage', [(-1.6, Y1 + 0.75, 0.4), (1.4, Y1 + 0.75, 0.4), (1.4, Y1 + 0.75, 3.2), (-1.6, Y1 + 0.75, 3.2)], M['foliage'], 'Outside', 'foliage')
fol.visible_shadow = False
# ------------------------------------------------------------------ fridge (back-left corner)
FX0, FX1, FY0, FY1, FH = -2.21, -1.43, 2.03, 2.72, 1.78
fcx = (FX0 + FX1) / 2
box('Fridge_Body', (FX1 - FX0, FY1 - FY0 - 0.05, FH - 0.06), (fcx, (FY0 + 0.05 + FY1) / 2, 0.06), M['enamel'], 'Kitchen', bevel=0.09, segs=6, group='kitchen')
box('Fridge_Kick', (FX1 - FX0 - 0.1, 0.05, 0.07), (fcx, FY0 + 0.08, 0.0), M['black'], 'Kitchen', bevel=0.01, group='kitchen')
box('Fridge_DoorLow', (FX1 - FX0 - 0.012, 0.06, 0.98), (fcx, FY0 + 0.03, 0.075), M['enamel'], 'Kitchen', bevel=0.045, segs=5, group='kitchen')
box('Fridge_DoorUp', (FX1 - FX0 - 0.012, 0.06, 0.585), (fcx, FY0 + 0.03, 1.07), M['enamel'], 'Kitchen', bevel=0.06, segs=5, group='kitchen')
# chrome handles (retro levers)
box('Fridge_HandleLow', (0.20, 0.035, 0.03), (FX1 - 0.16, FY0 - 0.012, 0.93), M['chrome'], 'Kitchen', bevel=0.012, segs=3, group='kitchen')
box('Fridge_HandleUp', (0.03, 0.035, 0.16), (FX1 - 0.07, FY0 - 0.012, 1.12), M['chrome'], 'Kitchen', bevel=0.012, segs=3, group='kitchen')
box('Fridge_Badge', (0.10, 0.006, 0.018), (fcx, FY0 - 0.001, 1.0), M['chrome'], 'Kitchen', bevel=0.004, segs=2, group='kitchen')
cbox('fridge', fcx, (FY0 + FY1) / 2, FX1 - FX0 + 0.02, FY1 - FY0 + 0.02)

# notes and magnets on upper door (front plane y = FY0)
note_specs = [(-2.08, 1.48, 0.075, 0.095, 4), (-1.98, 1.36, 0.07, 0.085, 0), (-1.86, 1.50, 0.08, 0.10, 1),
              (-1.74, 1.40, 0.065, 0.08, 2), (-1.95, 1.22, 0.09, 0.11, 3), (-1.70, 1.57, 0.06, 0.07, 5),
              (-2.10, 1.27, 0.06, 0.075, 2)]
for i, (nx, nz, w, h, ci) in enumerate(note_specs):
    rot = random.uniform(-0.12, 0.12)
    box('Note_%d' % i, (w, 0.002, h), (nx, FY0 - 0.001, nz - h / 2), M['notes'][ci], 'Props', bevel=0.0008, segs=1, rot=(0, rot, 0), group='props')
    lathe('Magnet_%d' % i, [(0, 0), (0.009, 0), (0.011, 0.002), (0.011, 0.005), (0.008, 0.008), (0, 0.008)], 12,
          M['mag'][i % 5], 'Props', loc=(nx + random.uniform(-0.01, 0.01), FY0 - 0.003, nz - 0.012), rot=(math.pi / 2, 0, 0), group='props')

# cat-face magnet
def cat_magnet(name, loc, s=1.0):
    bm = bmesh.new()
    pts = []
    for k in range(48):
        a = 2 * math.pi * k / 48
        r = 0.026
        for ea in (math.radians(52), math.radians(128)):
            dd = abs((a - ea + math.pi) % (2 * math.pi) - math.pi)
            r += max(0.0, 1 - dd / math.radians(20)) * 0.018
        pts.append((r * math.cos(a) * s, 0, r * math.sin(a) * s))
    vs = [bm.verts.new(p) for p in pts]
    f = bm.faces.new(list(reversed(vs)))
    ext = bmesh.ops.extrude_face_region(bm, geom=[f])
    for v in [e for e in ext['geom'] if isinstance(e, bmesh.types.BMVert)]:
        v.co.y -= 0.009
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    ob = bpy.data.objects.new(name, mesh_from_bm(name, bm))
    ob.location = loc
    finish(ob, 'Props', M['catmag'], 'props')
    add_bevel(ob, 0.003, 2)
    for sx in (-1, 1):
        lathe(name + '_Eye%d' % (sx > 0), [(0, 0), (0.004, 0), (0.0045, 0.002), (0.003, 0.0035), (0, 0.0038)], 10, M['black'], 'Props',
              loc=(loc[0] + sx * 0.010 * s, loc[1] - 0.009, loc[2] + 0.002 * s), rot=(math.pi / 2, 0, 0), group='props')
    lathe(name + '_Nose', [(0, 0), (0.0025, 0), (0.0025, 0.0015), (0, 0.0025)], 8, M['mag'][0], 'Props',
          loc=(loc[0], loc[1] - 0.009, loc[2] - 0.006 * s), rot=(math.pi / 2, 0, 0), group='props')
    return ob

cat_magnet('CatMagnet', (-1.60, FY0 - 0.001, 1.28), 1.0)

# ------------------------------------------------------------------ stove
SX0, SX1, SY0, SY1, SH = -1.40, -0.64, 2.10, 2.73, 0.92
scx = (SX0 + SX1) / 2
box('Stove_Body', (SX1 - SX0, SY1 - SY0, SH), (scx, (SY0 + SY1) / 2, 0), M['enamel'], 'Kitchen', bevel=0.03, segs=4, group='kitchen')
box('Stove_Back', (SX1 - SX0, 0.08, 0.20), (scx, SY1 - 0.04, SH - 0.01), M['enamel'], 'Kitchen', bevel=0.035, segs=4, group='kitchen')
box('Stove_Door', (SX1 - SX0 - 0.08, 0.03, 0.52), (scx, SY0 - 0.01, 0.12), M['enamel'], 'Kitchen', bevel=0.02, segs=4, group='kitchen')
box('Stove_Window', (SX1 - SX0 - 0.24, 0.006, 0.24), (scx, SY0 - 0.026, 0.25), M['darkglass'], 'Kitchen', bevel=0.012, segs=3, group='kitchen')
box('Stove_Drawer', (SX1 - SX0 - 0.08, 0.025, 0.07), (scx, SY0 - 0.008, 0.025), M['enamel'], 'Kitchen', bevel=0.01, segs=3, group='kitchen')
box('Stove_Panel', (SX1 - SX0 - 0.04, 0.02, 0.10), (scx, SY0 - 0.006, 0.76), M['enamel'], 'Kitchen', bevel=0.01, segs=3, group='kitchen')
HY = SY0 - 0.055
HZ = 0.68
lathe('Stove_HandleBar', [(0, -0.29), (0.011, -0.29), (0.012, -0.287), (0.012, 0.287), (0.011, 0.29), (0, 0.29)], 16, M['chrome'], 'Kitchen',
      loc=(scx, HY, HZ), rot=(0, math.pi / 2, 0), group='kitchen')
for sx in (-0.26, 0.26):
    box('Stove_HandlePost%d' % (sx > 0), (0.018, 0.05, 0.018), (scx + sx, SY0 - 0.03, HZ - 0.009), M['chrome'], 'Kitchen', bevel=0.006, segs=2, group='kitchen')
for i in range(4):
    kx = scx - 0.24 + i * 0.16
    lathe('Stove_Knob%d' % i, [(0, 0), (0.022, 0), (0.024, 0.004), (0.022, 0.02), (0.016, 0.026), (0, 0.027)], 20, M['trim'], 'Kitchen',
          loc=(kx, SY0 - 0.016, 0.81), rot=(math.pi / 2, 0, 0), group='kitchen')
    box('Stove_KnobMark%d' % i, (0.004, 0.004, 0.016), (kx, SY0 - 0.044, 0.808), M['black'], 'Kitchen', bevel=0.001, segs=1, group='kitchen')
for i, (bx, by) in enumerate([(-0.18, -0.12), (0.18, -0.12), (-0.18, 0.15), (0.18, 0.15)]):
    lathe('Stove_Burner%d' % i, [(0, 0), (0.085, 0), (0.09, 0.01), (0.07, 0.016), (0, 0.016)], 20, M['grate'], 'Kitchen',
          loc=(scx + bx, (SY0 + SY1) / 2 - 0.03 + by, SH), group='kitchen')
cbox('stove', scx, (SY0 + SY1) / 2 - 0.02, SX1 - SX0 + 0.02, SY1 - SY0 + 0.1)

# pot on the stove
pcx, pcy = scx - 0.18, (SY0 + SY1) / 2 - 0.15
lathe('StovePot', [(0, 0), (0.095, 0), (0.1, 0.006), (0.1, 0.125), (0.104, 0.13), (0.098, 0.132), (0.095, 0.127), (0.095, 0.01), (0, 0.01)], 32,
      M['steel'], 'Props', loc=(pcx, pcy, SH + 0.016), group='props')
lathe('StovePotLid', [(0, 0), (0.1, 0), (0.098, 0.008), (0.06, 0.03), (0.0, 0.036)], 32, M['steel'], 'Props', loc=(pcx, pcy, SH + 0.016 + 0.128), group='props')
lathe('StovePotKnob', [(0, 0), (0.012, 0), (0.016, 0.012), (0.014, 0.02), (0, 0.022)], 16, M['black'], 'Props', loc=(pcx, pcy, SH + 0.016 + 0.162), group='props')
for sx in (-1, 1):
    box('StovePotHandle%d' % (sx > 0), (0.05, 0.03, 0.014), (pcx + sx * 0.12, pcy, SH + 0.016 + 0.1), M['black'], 'Props', bevel=0.006, segs=2, group='props')

# gingham towel over oven handle
def towel(name, cx, hy, hz, width=0.20):
    prof = [(hy + 0.017, hz - 0.17), (hy + 0.017, hz - 0.06), (hy + 0.016, hz), (hy + 0.011, hz + 0.012), (hy, hz + 0.017),
            (hy - 0.011, hz + 0.012), (hy - 0.016, hz), (hy - 0.02, hz - 0.08), (hy - 0.024, hz - 0.17), (hy - 0.026, hz - 0.25)]
    nx = 14
    bm = bmesh.new()
    grid = []
    for i in range(nx + 1):
        t = i / nx
        x = cx - width / 2 + width * t
        row = []
        for k, (py, pz) in enumerate(prof):
            fold = 0.006 * math.sin(t * math.pi * 3.0) * (1 if k > 6 else 0.4)
            droop = -0.01 * math.sin(t * math.pi) * (1 if k in (0, 9) else 0)
            row.append(bm.verts.new((x, py - fold if k > 5 else py + fold * 0.5, pz + droop)))
        grid.append(row)
    for i in range(nx):
        for k in range(len(prof) - 1):
            bm.faces.new((grid[i][k], grid[i + 1][k], grid[i + 1][k + 1], grid[i][k + 1]))
    ob = bpy.data.objects.new(name, mesh_from_bm(name, bm))
    finish(ob, 'Props', M['towel'], 'props')
    s = ob.modifiers.new('Solid', 'SOLIDIFY'); s.thickness = 0.004; s.offset = 0
    sd = ob.modifiers.new('Subd', 'SUBSURF'); sd.levels = 1; sd.render_levels = 1
    return ob

towel('Towel', scx - 0.06, HY, HZ)

# ------------------------------------------------------------------ base cabinets
CZ_TOP = 0.88
def cabinet_run(prefix, x0, x1, y0, y1, face, doors, kick=0.09):
    """face: '-y' (front faces -y), '+x' (front faces +x), '-x'."""
    if face == '-y':
        box(prefix + '_Carcass', (x1 - x0, y1 - y0, CZ_TOP - kick), ((x0 + x1) / 2, (y0 + y1) / 2, kick), M['white'], 'Kitchen', bevel=0.006, segs=2, group='kitchen')
        box(prefix + '_Kick', (x1 - x0, y1 - y0 - 0.06, kick), ((x0 + x1) / 2, (y0 + 0.06 + y1) / 2, 0), M['kick'], 'Kitchen', bevel=0.003, segs=1, group='kitchen')
        dw = (x1 - x0) / doors
        for i in range(doors):
            dx0 = x0 + i * dw + 0.003; dx1 = x0 + (i + 1) * dw - 0.003
            box(prefix + '_Door%d' % i, (dx1 - dx0, 0.02, CZ_TOP - kick - 0.03), ((dx0 + dx1) / 2, y0 - 0.008, kick + 0.012), M['white'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
            hx = dx1 - 0.04 if i % 2 == 0 else dx0 + 0.04
            box(prefix + '_Handle%d' % i, (0.012, 0.022, 0.11), (hx, y0 - 0.026, CZ_TOP - 0.17), M['chrome'], 'Kitchen', bevel=0.005, segs=2, group='kitchen')
    else:
        sgn = 1 if face == '+x' else -1
        box(prefix + '_Carcass', (x1 - x0, y1 - y0, CZ_TOP - kick), ((x0 + x1) / 2, (y0 + y1) / 2, kick), M['white'], 'Kitchen', bevel=0.006, segs=2, group='kitchen')
        kx0, kx1 = (x0, x1 - 0.06) if sgn > 0 else (x0 + 0.06, x1)
        box(prefix + '_Kick', (kx1 - kx0, y1 - y0, kick), ((kx0 + kx1) / 2, (y0 + y1) / 2, 0), M['kick'], 'Kitchen', bevel=0.003, segs=1, group='kitchen')
        fx = x1 if sgn > 0 else x0
        dw = (y1 - y0) / doors
        for i in range(doors):
            dy0 = y0 + i * dw + 0.003; dy1 = y0 + (i + 1) * dw - 0.003
            box(prefix + '_Door%d' % i, (0.02, dy1 - dy0, CZ_TOP - kick - 0.03), (fx + sgn * 0.008, (dy0 + dy1) / 2, kick + 0.012), M['white'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
            hy = dy1 - 0.04 if i % 2 == 0 else dy0 + 0.04
            box(prefix + '_Handle%d' % i, (0.022, 0.012, 0.11), (fx + sgn * 0.026, hy, CZ_TOP - 0.17), M['chrome'], 'Kitchen', bevel=0.005, segs=2, group='kitchen')

# back run (sink under window), right-wall return, left-wall run
BY0 = 2.15
cabinet_run('CabBack', -0.62, 1.63, BY0, 2.73, '-y', 5)
box('CabBack_Corner', (0.6, 2.73 - BY0, CZ_TOP - 0.09), (1.93, (BY0 + 2.73) / 2, 0.09), M['white'], 'Kitchen', bevel=0.006, segs=2, group='kitchen')
cabinet_run('CabRight', 1.65, 2.23, 1.12, BY0, '-x', 2)
cabinet_run('CabLeft', -2.23, -1.65, 0.25, 1.98, '+x', 3)
box('Counter_Back', (2.25 - (-0.64), 0.65, 0.04), ((2.25 - 0.64) / 2, 2.75 - 0.325, CZ_TOP), M['counter'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
box('Counter_Right', (0.64, 1.05, 0.04), (2.25 - 0.32, 1.10 + 0.525, CZ_TOP), M['counter'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
box('Counter_Left', (0.64, 1.77, 0.04), (-2.25 + 0.32, 0.23 + 0.885, CZ_TOP), M['counter'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
cbox('cabBack', (-0.62 + 2.23) / 2, (BY0 - 0.03 + 2.75) / 2, 2.23 + 0.62, 2.75 - BY0 + 0.03)
cbox('cabRight', (1.62 + 2.25) / 2, (1.10 + BY0) / 2, 2.25 - 1.62, BY0 - 1.10)
cbox('cabLeft', (-2.25 - 1.62) / 2, (0.23 + 2.0) / 2, 2.25 - 1.62, 2.0 - 0.23)
# backsplash band under back window
box('Backsplash', (BW1 - BW0, 0.02, BZ0 - CZ_TOP - 0.04), ((BW0 + BW1) / 2, Y1 - 0.01, CZ_TOP + 0.04), M['tile'], 'Room', bevel=0, group='walls')

# upper cabinets on the left wall
UZ0, UZ1 = 1.45, 2.20
box('UpperLeft_Carcass', (0.34, 1.73, UZ1 - UZ0), (-2.25 + 0.17, 0.25 + 0.865, UZ0), M['white'], 'Kitchen', bevel=0.008, segs=2, group='kitchen')
for i in range(3):
    dy0 = 0.25 + i * 1.73 / 3 + 0.003; dy1 = 0.25 + (i + 1) * 1.73 / 3 - 0.003
    box('UpperLeft_Door%d' % i, (0.02, dy1 - dy0, UZ1 - UZ0 - 0.02), (-2.25 + 0.34 + 0.008, (dy0 + dy1) / 2, UZ0 + 0.01), M['white'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
    hy = dy1 - 0.04 if i % 2 == 0 else dy0 + 0.04
    box('UpperLeft_Handle%d' % i, (0.022, 0.012, 0.10), (-2.25 + 0.34 + 0.026, hy, UZ0 + 0.06), M['chrome'], 'Kitchen', bevel=0.005, segs=2, group='kitchen')

# sink + faucet (centred under back window)
SKX = (BW0 + BW1) / 2
box('Sink_Rim', (0.58, 0.44, 0.006), (SKX, 2.43, CZ_TOP + 0.04), M['steel'], 'Kitchen', bevel=0.004, segs=2, group='kitchen')
box('Sink_Basin', (0.52, 0.38, 0.004), (SKX, 2.43, CZ_TOP + 0.043), M['grate'], 'Kitchen', bevel=0.0, group='kitchen')
lathe('Faucet_Base', [(0, 0), (0.03, 0), (0.03, 0.01), (0.022, 0.03), (0.018, 0.06), (0, 0.06)], 20, M['chrome'], 'Kitchen', loc=(SKX, 2.68, CZ_TOP + 0.04), group='kitchen')
tube('Faucet_Neck', [(SKX, 2.68, CZ_TOP + 0.09), (SKX, 2.68, CZ_TOP + 0.33), (SKX, 2.62, CZ_TOP + 0.42), (SKX, 2.53, CZ_TOP + 0.36), (SKX, 2.52, CZ_TOP + 0.27)], 0.012, M['chrome'], 'Kitchen', group='kitchen')
box('Faucet_Lever', (0.016, 0.07, 0.016), (SKX + 0.035, 2.67, CZ_TOP + 0.08), M['chrome'], 'Kitchen', bevel=0.006, segs=2, rot=(0.4, 0, 0), group='kitchen')

# wall shelves
def shelf(name, x0, x1, z, depth=0.24, wall_y=Y1, side='y'):
    if side == 'y':
        box(name, (x1 - x0, depth, 0.035), ((x0 + x1) / 2, wall_y - depth / 2, z), M['shelf'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
        for bx in (x0 + 0.08, x1 - 0.08):
            box(name + '_Br%d' % (bx > (x0 + x1) / 2), (0.02, depth * 0.7, 0.12), (bx, wall_y - depth * 0.35, z - 0.12), M['black'], 'Kitchen', bevel=0.004, segs=1, group='kitchen')
    else:
        box(name, (depth, x1 - x0, 0.035), (X1 - depth / 2, (x0 + x1) / 2, z), M['shelf'], 'Kitchen', bevel=0.008, segs=3, group='kitchen')
        for by in (x0 + 0.08, x1 - 0.08):
            box(name + '_Br%d' % (by > (x0 + x1) / 2), (depth * 0.7, 0.02, 0.12), (X1 - depth * 0.35, by, z - 0.12), M['black'], 'Kitchen', bevel=0.004, segs=1, group='kitchen')

shelf('ShelfL1', -1.42, -0.80, 1.55)
shelf('ShelfL2', -1.42, -0.80, 1.92)
shelf('ShelfR1', 0.62, 1.60, 1.50)
shelf('ShelfR2', 0.62, 1.60, 1.86)
shelf('ShelfW1', 1.15, 2.05, 1.55, depth=0.22, side='x')

# ------------------------------------------------------------------ props: jars, plants
jar_id = [0]
def jar(x, y, z, r, h, fill_i, lid='wood', fill=0.75):
    i = jar_id[0]; jar_id[0] += 1
    lathe('JarShell_%d' % i, [(0, 0), (r - 0.006, 0), (r, 0.006), (r, h - 0.012), (r - 0.008, h - 0.004), (r - 0.008, h), (r - 0.0105, h),
                              (r - 0.0105, h - 0.006), (r - 0.0025, h - 0.014), (r - 0.0025, 0.008), (r - 0.008, 0.004), (0, 0.004)], 20,
          M['jarglass'], 'Props', loc=(x, y, z), group='jarshell')
    lathe('JarFill_%d' % i, [(0, 0), (r - 0.006, 0), (r - 0.003, 0.004), (r - 0.003, (h - 0.02) * fill), (r - 0.012, (h - 0.02) * fill + 0.006), (0, (h - 0.02) * fill + 0.008)], 16,
          M['jarc'][fill_i % len(M['jarc'])], 'Props', loc=(x, y, z + 0.004), group='props')
    lm = M['lidwood'] if lid == 'wood' else (M['steel'] if lid == 'steel' else M['mag'][fill_i % 5])
    lathe('JarLid_%d' % i, [(0, 0), (r - 0.004, 0), (r - 0.002, 0.004), (r - 0.002, 0.016), (r - 0.006, 0.02), (0, 0.021)], 20, lm, 'Props',
          loc=(x, y, z + h - 0.006), group='props')

# leaf template (heart shaped, cupped). x along leaf, y across.
LEAF = [(0.0, 0.0), (-0.04, 0.22), (0.04, 0.40), (0.2, 0.5), (0.42, 0.46), (0.66, 0.3), (0.86, 0.12), (1.0, 0.0),
        (0.86, -0.12), (0.66, -0.3), (0.42, -0.46), (0.2, -0.5), (0.04, -0.40), (-0.04, -0.22)]

def add_leaf(bm, origin, xdir, ndir, L, W):
    xd = Vector(xdir).normalized()
    nd = (Vector(ndir) - xd * xd.dot(Vector(ndir))).normalized()
    yd = nd.cross(xd)
    c = bm.verts.new(Vector(origin) + xd * (0.42 * L) + nd * (0.03 * L))
    ring = []
    for (lx, ly) in LEAF:
        z = -0.18 * abs(ly) * W + (-0.08 * L * lx * lx)
        ring.append(bm.verts.new(Vector(origin) + xd * (lx * L) + yd * (ly * W) + nd * z))
    n = len(ring)
    for i in range(n):
        try:
            bm.faces.new((c, ring[i], ring[(i + 1) % n]))
        except ValueError:
            pass

def pothos(name, pot_loc, pot_r, vines, cname='Props', seed=1, pot_mat=None, leaf_scale=1.0, reach=0.07):
    rnd = random.Random(seed)
    px, py, pz = pot_loc
    ph = pot_r * 1.1
    lathe(name + '_Pot', [(0, 0), (pot_r * 0.75, 0), (pot_r * 0.8, 0.01), (pot_r, ph - 0.015), (pot_r + 0.008, ph - 0.012), (pot_r + 0.008, ph),
                          (pot_r - 0.008, ph), (pot_r - 0.01, ph - 0.03), (0, ph - 0.03)], 24, pot_mat or M['potwhite'], cname, loc=pot_loc, group='props')
    bm = bmesh.new()
    top = Vector((px, py, pz + ph - 0.02))
    # a crown of leaves on top
    for k in range(9):
        a = rnd.uniform(0, 2 * math.pi)
        d = Vector((math.cos(a), math.sin(a), 0))
        o = top + d * rnd.uniform(0.0, pot_r * 0.7)
        add_leaf(bm, o, d * 0.8 + Vector((0, 0, rnd.uniform(0.5, 1.2))), Vector((0, 0, 1)) + d * 0.3,
                 0.07 * leaf_scale * rnd.uniform(0.8, 1.15), 0.05 * leaf_scale)
    stems = []
    for (dirv, length, out, swing) in vines:
        d = Vector(dirv).normalized()
        outv = Vector(out).normalized()
        pts = []
        p0 = top + d * pot_r * 0.6
        pts.append(p0.copy())
        p1 = top + d * (pot_r + reach) + Vector((0, 0, 0.02))
        pts.append(p1.copy())
        n = max(3, int(length / 0.05))
        side = Vector((-outv.y, outv.x, 0))
        for i in range(1, n + 1):
            t = i / n
            q = p1 + Vector((0, 0, -length * t)) + outv * (0.03 + 0.03 * math.sin(t * 3.0)) + side * swing * math.sin(t * 4.0 + seed)
            pts.append(q)
        stems.append(pts)
        # leaves along the vine
        for i in range(1, len(pts)):
            p = pts[i]
            sgn = 1 if i % 2 else -1
            xd = outv * 0.7 + side * sgn * 0.6 + Vector((0, 0, -0.35 + rnd.uniform(-0.2, 0.3)))
            nd = outv + Vector((0, 0, 0.5)) + side * rnd.uniform(-0.4, 0.4)
            sc = leaf_scale * rnd.uniform(0.75, 1.1) * (0.8 + 0.3 * (1 - i / len(pts)))
            add_leaf(bm, p, xd, nd, 0.065 * sc, 0.045 * sc)
    ob = bpy.data.objects.new(name + '_Leaves', mesh_from_bm(name + '_Leaves', bm))
    finish(ob, cname, M['leaf'], 'props')
    for si, pts in enumerate(stems):
        tube(name + '_Stem%d' % si, [tuple(p) for p in pts], 0.0022, M['stem'], cname, group='props', res=3, bevel_res=1)
    return ob

def small_plant(name, loc, r=0.045, seed=3, leaves=10, mat_pot=None):
    rnd = random.Random(seed)
    ph = r * 1.15
    lathe(name + '_Pot', [(0, 0), (r * 0.75, 0), (r * 0.8, 0.008), (r, ph - 0.01), (r + 0.006, ph), (r - 0.006, ph), (r - 0.008, ph - 0.02), (0, ph - 0.02)], 20,
          mat_pot or M['terracotta'], 'Props', loc=loc, group='props')
    bm = bmesh.new()
    top = Vector(loc) + Vector((0, 0, ph - 0.015))
    for k in range(leaves):
        a = 2 * math.pi * k / leaves + rnd.uniform(-0.3, 0.3)
        d = Vector((math.cos(a), math.sin(a), 0))
        el = rnd.uniform(0.6, 1.6)
        add_leaf(bm, top + d * 0.01, d + Vector((0, 0, el)), Vector((0, 0, 1)) - d * 0.4, rnd.uniform(0.05, 0.08), rnd.uniform(0.03, 0.045))
    ob = bpy.data.objects.new(name + '_Leaves', mesh_from_bm(name + '_Leaves', bm))
    finish(ob, 'Props', M['leaf2'], 'props')

# shelves left (above stove)
for i, (x, r, h, lid) in enumerate([(-1.33, 0.045, 0.16, 'wood'), (-1.22, 0.04, 0.12, 'steel'), (-0.97, 0.05, 0.18, 'red'), (-0.87, 0.038, 0.11, 'wood')]):
    jar(x, Y1 - 0.11, 1.585, r, h, i, lid)
small_plant('PlantL1', (-1.09, Y1 - 0.11, 1.585), seed=4)
for i, (x, r, h, lid) in enumerate([(-1.34, 0.04, 0.14, 'steel'), (-1.18, 0.045, 0.17, 'wood'), (-0.88, 0.04, 0.12, 'red')]):
    jar(x, Y1 - 0.11, 1.955, r, h, i + 3, lid)
pothos('PothosShelf', (-1.02, Y1 - 0.13, 1.955), 0.05, reach=0.10, vines=[((0, -1, 0), 0.35, (0, -1, 0), 0.03), ((0.6, -1, 0), 0.22, (0, -1, 0), 0.02)], seed=8, pot_mat=M['terracotta'], leaf_scale=0.8)
# shelves right
for i, (x, r, h, lid) in enumerate([(0.72, 0.045, 0.15, 'wood'), (0.84, 0.04, 0.11, 'steel'), (1.14, 0.05, 0.19, 'wood'), (1.27, 0.04, 0.13, 'red'), (1.50, 0.045, 0.16, 'steel')]):
    jar(x, Y1 - 0.11, 1.535, r, h, i + 1, lid)
small_plant('PlantR1', (1.0, Y1 - 0.11, 1.535), seed=5)
for i, (x, r, h, lid) in enumerate([(0.75, 0.04, 0.13, 'red'), (0.98, 0.045, 0.18, 'wood'), (1.10, 0.04, 0.12, 'steel'), (1.48, 0.05, 0.17, 'wood')]):
    jar(x, Y1 - 0.11, 1.895, r, h, i + 2, lid)
small_plant('PlantR2', (1.30, Y1 - 0.11, 1.895), seed=6, mat_pot=M['potwhite'])
for i, (y, r, h, lid) in enumerate([(1.30, 0.045, 0.15, 'wood'), (1.45, 0.04, 0.12, 'steel'), (1.86, 0.045, 0.17, 'red')]):
    jar(X1 - 0.11, y, 1.585, r, h, i + 4, lid)
small_plant('PlantW1', (X1 - 0.11, 1.66, 1.585), seed=7)
# counter jars / canisters
for i, (x, y, r, h, lid) in enumerate([(1.30, 2.60, 0.06, 0.20, 'steel'), (1.45, 2.62, 0.05, 0.16, 'steel'), (1.58, 2.62, 0.045, 0.13, 'wood'),
                                        (2.05, 1.40, 0.055, 0.18, 'wood'), (2.08, 1.25, 0.045, 0.13, 'red')]):
    jar(x, y, CZ_TOP + 0.04, r, h, i, lid)
# paper towel
PTX, PTY = 0.85, 2.58
lathe('PaperTowel_Base', [(0, 0), (0.07, 0), (0.07, 0.012), (0, 0.014)], 20, M['lidwood'], 'Props', loc=(PTX, PTY, CZ_TOP + 0.04), group='props')
lathe('PaperTowel_Roll', [(0, 0), (0.058, 0), (0.06, 0.004), (0.06, 0.25), (0.058, 0.255), (0.02, 0.255), (0.02, 0.24), (0, 0.24)], 24, M['paperroll'], 'Props', loc=(PTX, PTY, CZ_TOP + 0.054), group='props')
# vase with yellow flowers (vase is glass)
VX, VY = 0.62, 2.50
lathe('GlassVase', [(0, 0), (0.035, 0), (0.042, 0.01), (0.048, 0.06), (0.04, 0.13), (0.03, 0.17), (0.034, 0.19), (0.031, 0.19), (0.027, 0.17),
                    (0.037, 0.13), (0.045, 0.06), (0.039, 0.013), (0.03, 0.006), (0, 0.006)], 28, M['glass'], 'Glass', loc=(VX, VY, CZ_TOP + 0.04), group='glass')
bpy.data.objects['GlassVase'].visible_shadow = False
lathe('VaseWater', [(0, 0), (0.038, 0), (0.044, 0.06), (0.036, 0.12), (0, 0.12)], 20, M['water'], 'Props', loc=(VX, VY, CZ_TOP + 0.048), group='jarshell')
fl_bm = bmesh.new()
rnd = random.Random(21)
for k in range(9):
    a = 2 * math.pi * k / 9 + rnd.uniform(-0.2, 0.2)
    lean = rnd.uniform(0.12, 0.35)
    hgt = rnd.uniform(0.30, 0.42)
    d = Vector((math.cos(a), math.sin(a), 0))
    base = Vector((VX, VY, CZ_TOP + 0.06))
    top = base + d * (lean * hgt) + Vector((0, 0, hgt))
    mid = base + d * (lean * hgt * 0.3) + Vector((0, 0, hgt * 0.55))
    tube('FlowerStem%d' % k, [tuple(base), tuple(mid), tuple(top)], 0.0025, M['stem'], 'Props', group='props', res=3, bevel_res=1)
    # flower head
    fn = (d * lean * 1.4 + Vector((0, 0, 1))).normalized()
    lathe('FlowerCenter%d' % k, [(0, 0), (0.008, 0.002), (0.009, 0.006), (0.006, 0.009), (0, 0.010)], 10, M['flowerc'], 'Props',
          loc=tuple(top), rot=fn.to_track_quat('Z', 'Y').to_euler(), group='props')
    t1 = fn.orthogonal().normalized(); t2 = fn.cross(t1)
    for p in range(10):
        pa = 2 * math.pi * p / 10
        pd = t1 * math.cos(pa) + t2 * math.sin(pa)
        add_leaf(fl_bm, top + fn * 0.004, pd + fn * 0.35, fn, 0.028, 0.009)
    # a leaf on the stem
    add_leaf(fl_bm, mid, d + Vector((0, 0, 0.6)), Vector((0, 0, 1)), 0.06, 0.018)
fob = bpy.data.objects.new('FlowerPetals', mesh_from_bm('FlowerPetals', fl_bm))
finish(fob, 'Props', M['flower'], 'props')

# pothos on top of fridge and on the left upper cabinets
pothos('PothosFridge', (FX0 + 0.17, FY0 + 0.13, FH), 0.075, reach=0.13, vines=
       [((0.2, -1, 0), 0.55, (0, -1, 0), 0.04), ((-0.4, -1, 0), 0.85, (0, -1, 0), 0.05), ((0.7, -0.7, 0), 0.38, (0.2, -1, 0), 0.03)], seed=2)
pothos('PothosUpper', (-2.25 + 0.19, 1.35, UZ1), 0.08, reach=0.13, vines=
       [((1, -0.3, 0), 0.75, (1, 0, 0), 0.05), ((1, 0.4, 0), 1.0, (1, 0, 0), 0.06), ((1, -0.9, 0), 0.5, (1, -0.2, 0), 0.04), ((1, 0.9, 0), 0.6, (1, 0.1, 0), 0.04)], seed=5)

pothos('PothosCounter', (-1.79, 0.62, CZ_TOP + 0.04), 0.085, reach=0.16, vines=
       [((1, -0.4, 0), 0.62, (1, 0, 0), 0.05), ((1, 0.3, 0), 0.82, (1, 0, 0), 0.06), ((0.6, -1, 0), 0.45, (0.6, -1, 0), 0.04), ((1, 0.9, 0), 0.55, (1, 0.2, 0), 0.04)], seed=9)

# trash can (pedal bin)
TCX, TCY, TCR = 0.15, 1.97, 0.14
lathe('TrashCan_Body', [(0, 0.03), (TCR - 0.01, 0.03), (TCR, 0.045), (TCR, 0.40), (TCR - 0.004, 0.405), (0, 0.405)], 32, M['steel'], 'Props', loc=(TCX, TCY, 0), group='props')
lathe('TrashCan_Base', [(0, 0), (TCR - 0.005, 0), (TCR + 0.002, 0.008), (TCR + 0.002, 0.035), (TCR - 0.01, 0.04), (0, 0.04)], 32, M['rubber'], 'Props', loc=(TCX, TCY, 0), group='props')
lathe('TrashCan_Lid', [(0, 0), (TCR + 0.004, 0), (TCR + 0.004, 0.012), (TCR - 0.02, 0.035), (TCR - 0.06, 0.048), (0, 0.054)], 32, M['steel'], 'Props', loc=(TCX, TCY, 0.40), group='props')
box('TrashCan_Pedal', (0.10, 0.07, 0.018), (TCX, TCY - TCR - 0.02, 0.012), M['rubber'], 'Props', bevel=0.006, segs=2, group='props')
ccirc('trashCan', TCX, TCY - 0.01, TCR + 0.02)

# ------------------------------------------------------------------ table group (rotated)
TC = Vector((0.16, 0.70)); TROT = math.radians(25)
def tw(lx, ly):
    c, s = math.cos(TROT), math.sin(TROT)
    return Vector((TC.x + c * lx - s * ly, TC.y + s * lx + c * ly))

TOPZ = 0.78
p = tw(0, 0)
box('Table_Top', (1.5, 0.9, 0.07), (p.x, p.y, TOPZ - 0.07), M['woodX'], 'Furniture', bevel=0.02, segs=4, rot=(0, 0, TROT), group='furniture')
for nm, (lx, ly, sx, sy) in {'F': (0, -0.34, 1.16, 0.035), 'B': (0, 0.34, 1.16, 0.035), 'L': (-0.64, 0, 0.035, 0.56), 'R': (0.64, 0, 0.035, 0.56)}.items():
    p = tw(lx, ly)
    box('Table_Apron' + nm, (sx, sy, 0.12), (p.x, p.y, TOPZ - 0.07 - 0.12), M['woodX'] if sx > sy else M['woodY'], 'Furniture', bevel=0.008, segs=2, rot=(0, 0, TROT), group='furniture')
for i, (lx, ly) in enumerate([(-0.64, -0.34), (0.64, -0.34), (-0.64, 0.34), (0.64, 0.34)]):
    p = tw(lx, ly)
    box('Table_Leg%d' % (i + 1), (0.13, 0.13, TOPZ - 0.07), (p.x, p.y, 0), M['woodZ'], 'Furniture', bevel=0.016, segs=4, rot=(0, 0, TROT), group='furniture')
    ccirc('tableLeg%d' % (i + 1), p.x, p.y, 0.078)
# gingham table runner
p = tw(0, 0)
box('Table_Runner', (1.56, 0.34, 0.006), (p.x, p.y, TOPZ), M['cushion'], 'Furniture', bevel=0.002, segs=1, rot=(0, 0, TROT), group='rugs')

# bench at table's right end (long axis along local y)
BX = 0.98
p = tw(BX, 0)
box('Bench_Seat', (0.40, 1.10, 0.055), (p.x, p.y, 0.42), M['woodY'], 'Furniture', bevel=0.014, segs=3, rot=(0, 0, TROT), group='furniture')
box('Bench_Cushion', (0.38, 1.04, 0.075), (p.x, p.y, 0.475), M['cushion'], 'Furniture', bevel=0.03, segs=4, rot=(0, 0, TROT), group='rugs')
for nm, (lx, ly, sx, sy) in {'A': (BX - 0.15, 0, 0.03, 0.86), 'B': (BX + 0.15, 0, 0.03, 0.86)}.items():
    p = tw(lx, ly)
    box('Bench_Apron' + nm, (sx, sy, 0.08), (p.x, p.y, 0.34), M['woodY'], 'Furniture', bevel=0.006, segs=2, rot=(0, 0, TROT), group='furniture')
p = tw(BX, 0)
box('Bench_Stretcher', (0.035, 0.86, 0.05), (p.x, p.y, 0.12), M['woodY'], 'Furniture', bevel=0.008, segs=2, rot=(0, 0, TROT), group='furniture')
for i, (lx, ly) in enumerate([(BX - 0.15, -0.47), (BX + 0.15, -0.47), (BX - 0.15, 0.47), (BX + 0.15, 0.47)]):
    p = tw(lx, ly)
    box('Bench_Leg%d' % (i + 1), (0.085, 0.085, 0.42), (p.x, p.y, 0), M['woodZ'], 'Furniture', bevel=0.012, segs=3, rot=(0, 0, TROT), group='furniture')
    ccirc('benchLeg%d' % (i + 1), p.x, p.y, 0.055)
for i, ly in enumerate((-0.47, 0.47)):
    p = tw(BX, ly)
    box('Bench_Rail%d' % i, (0.30, 0.035, 0.04), (p.x, p.y, 0.10), M['woodX'], 'Furniture', bevel=0.008, segs=2, rot=(0, 0, TROT), group='furniture')

# chair on the far side of the table (faces the table)
def chair(prefix, lx, ly, face_rot):
    c = tw(lx, ly)
    rot = TROT + face_rot
    def cw(dx, dy):
        cc, ss = math.cos(rot), math.sin(rot)
        return Vector((c.x + cc * dx - ss * dy, c.y + ss * dx + cc * dy))
    box(prefix + '_Seat', (0.44, 0.42, 0.045), (c.x, c.y, 0.43), M['woodX'], 'Furniture', bevel=0.012, segs=3, rot=(0, 0, rot), group='furniture')
    box(prefix + '_Cushion', (0.40, 0.38, 0.05), (c.x, c.y, 0.475), M['cushion'], 'Furniture', bevel=0.02, segs=3, rot=(0, 0, rot), group='rugs')
    for i, (dx, dy) in enumerate([(-0.18, -0.17), (0.18, -0.17), (-0.18, 0.17), (0.18, 0.17)]):
        q = cw(dx, dy)
        hgt = 0.43 if dy < 0 else 0.92
        box(prefix + '_Leg%d' % (i + 1), (0.05, 0.05, hgt), (q.x, q.y, 0), M['woodZ'], 'Furniture', bevel=0.01, segs=3, rot=(0, 0, rot), group='furniture')
        ccirc(prefix[0].lower() + prefix[1:] + 'Leg%d' % (i + 1), q.x, q.y, 0.035)
    q = cw(0, 0.17)
    box(prefix + '_BackRail', (0.40, 0.03, 0.10), (q.x, q.y, 0.78), M['woodX'], 'Furniture', bevel=0.008, segs=2, rot=(0, 0, rot), group='furniture')
    box(prefix + '_BackRail2', (0.40, 0.025, 0.05), (q.x, q.y, 0.62), M['woodX'], 'Furniture', bevel=0.008, segs=2, rot=(0, 0, rot), group='furniture')
    for dy in (-0.17, 0.17):
        q = cw(0, dy)
        box(prefix + '_Rung%d' % (dy > 0), (0.36, 0.022, 0.03), (q.x, q.y, 0.15), M['woodX'], 'Furniture', bevel=0.006, segs=2, rot=(0, 0, rot), group='furniture')

chair('Chair', -0.30, 0.66, 0.0)

# stools
def stool(name, x, y, h=0.62, seed=0):
    rnd = random.Random(seed)
    lathe(name + '_Seat', [(0, 0), (0.15, 0), (0.165, 0.008), (0.17, 0.022), (0.163, 0.034), (0.15, 0.038), (0, 0.038)], 32, M['woodX'], 'Furniture',
          loc=(x, y, h - 0.038), group='furniture')
    a0 = rnd.uniform(0, math.pi / 2)
    for i in range(4):
        a = a0 + i * math.pi / 2
        top = Vector((x + 0.10 * math.cos(a), y + 0.10 * math.sin(a), h - 0.038))
        bot = Vector((x + 0.155 * math.cos(a), y + 0.155 * math.sin(a), 0.0))
        d = top - bot
        lathe(name + '_Leg%d' % i, [(0, 0), (0.016, 0), (0.019, 0.006), (0.019, d.length - 0.004), (0.015, d.length), (0, d.length)], 12, M['woodZ'], 'Furniture',
              loc=tuple(bot), rot=d.to_track_quat('Z', 'Y').to_euler(), group='furniture')
        ccirc(name[0].lower() + name[1:] + 'Leg%d' % (i + 1), bot.x, bot.y, 0.026)
    # ring of rungs
    for i in range(4):
        a = a0 + i * math.pi / 2 + math.pi / 4
        rr = 0.135
        q = Vector((x + rr * math.cos(a) * 0.72, y + rr * math.sin(a) * 0.72))
        lathe(name + '_Rung%d' % i, [(0, -0.095), (0.011, -0.095), (0.011, 0.095), (0, 0.095)], 10, M['woodZ'], 'Furniture',
              loc=(q.x, q.y, 0.22), rot=(0, math.pi / 2, a + math.pi / 2), group='furniture')

stool('Stool1', 0.52, 1.80, seed=1)
stool('Stool2', 1.30, 1.88, seed=2)

# sideboard on the right wall
SBX0, SBX1, SBY0, SBY1, SBH = 1.84, 2.24, -0.95, 0.35, 0.78
box('Sideboard_Body', (SBX1 - SBX0, SBY1 - SBY0, SBH - 0.1), ((SBX0 + SBX1) / 2, (SBY0 + SBY1) / 2, 0.1), M['woodY'], 'Furniture', bevel=0.012, segs=3, group='furniture')
box('Sideboard_Top', (SBX1 - SBX0 + 0.03, SBY1 - SBY0 + 0.04, 0.035), ((SBX0 + SBX1) / 2 - 0.015, (SBY0 + SBY1) / 2, SBH), M['woodY'], 'Furniture', bevel=0.01, segs=3, group='furniture')
for i in range(2):
    for j in range(2):
        y0 = SBY0 + 0.02 + j * (SBY1 - SBY0 - 0.04) / 2 + 0.005
        y1 = SBY0 + 0.02 + (j + 1) * (SBY1 - SBY0 - 0.04) / 2 - 0.005
        z0 = 0.13 + i * 0.32
        box('Sideboard_Drawer%d%d' % (i, j), (0.02, y1 - y0, 0.29), (SBX0 - 0.008, (y0 + y1) / 2, z0), M['woodY'], 'Furniture', bevel=0.008, segs=2, group='furniture')
        lathe('Sideboard_Knob%d%d' % (i, j), [(0, 0), (0.012, 0), (0.014, 0.01), (0.008, 0.018), (0, 0.02)], 12, M['shelf'], 'Furniture',
              loc=(SBX0 - 0.018, (y0 + y1) / 2, z0 + 0.145), rot=(0, -math.pi / 2, 0), group='furniture')
for (lx, ly) in [(SBX0 + 0.04, SBY0 + 0.04), (SBX0 + 0.04, SBY1 - 0.04), (SBX1 - 0.04, SBY0 + 0.04), (SBX1 - 0.04, SBY1 - 0.04)]:
    box('Sideboard_Foot', (0.05, 0.05, 0.1), (lx, ly, 0), M['woodZ'], 'Furniture', bevel=0.01, segs=2, group='furniture')
cbox('sideboard', (SBX0 + SBX1) / 2 - 0.01, (SBY0 + SBY1) / 2, SBX1 - SBX0 + 0.04, SBY1 - SBY0 + 0.04)
small_plant('PlantSide', ((SBX0 + SBX1) / 2, SBY1 - 0.25, SBH + 0.035), r=0.06, seed=9, leaves=12)
jar((SBX0 + SBX1) / 2, SBY0 + 0.25, SBH + 0.035, 0.05, 0.16, 2, 'wood')

# big floor plant in the front-right corner (behind CamRef)
def floor_plant(name, x, y, seed=12):
    rnd = random.Random(seed)
    pr, ph = 0.17, 0.36
    lathe(name + '_Pot', [(0, 0), (pr * 0.78, 0), (pr * 0.82, 0.012), (pr, ph - 0.02), (pr + 0.012, ph - 0.012), (pr + 0.012, ph), (pr - 0.012, ph),
                          (pr - 0.015, ph - 0.04), (0, ph - 0.04)], 32, M['terracotta'], 'Props', loc=(x, y, 0), group='props')
    bm = bmesh.new()
    base = Vector((x, y, ph - 0.04))
    for k in range(16):
        a = 2 * math.pi * k / 16 + rnd.uniform(-0.2, 0.2)
        d = Vector((math.cos(a), math.sin(a), 0))
        hgt = rnd.uniform(0.25, 0.75)
        tip = base + d * rnd.uniform(0.1, 0.3) + Vector((0, 0, hgt))
        mid = base + d * 0.04 + Vector((0, 0, hgt * 0.6))
        tube(name + '_Stem%d' % k, [tuple(base + d * 0.02), tuple(mid), tuple(tip)], 0.005, M['stem'], 'Props', group='props', res=3, bevel_res=1)
        add_leaf(bm, tip, d + Vector((0, 0, rnd.uniform(0.2, 0.9))), Vector((0, 0, 1)) - d * 0.3, rnd.uniform(0.2, 0.28), rnd.uniform(0.12, 0.16))
    ob = bpy.data.objects.new(name + '_Leaves', mesh_from_bm(name + '_Leaves', bm))
    finish(ob, 'Props', M['leaf2'], 'props')
    ccirc('floorPlant', x, y, pr + 0.03)

floor_plant('FloorPlant', 1.90, -2.33)

# ------------------------------------------------------------------ rugs
def rug(name, cx, cy, w, d, rot, mat, thick=0.008):
    ob = box(name, (w, d, thick), (cx, cy, 0.0), mat, 'Rugs', bevel=0.004, segs=2, rot=(0, 0, rot), group='rugs')
    return ob

# foreground rug: back edge passes ~0.17m in front of camera, rotated -33deg
er = math.radians(-30)
edge_dir = Vector((math.cos(er), math.sin(er)))
inward = Vector((math.sin(er), -math.cos(er)))  # points to the rug interior (toward -y)
ep = CAM.xy + (-inward) * 0.21
RFW, RFD = 1.15, 0.85
rc = ep + inward * (RFD / 2) - edge_dir * 0.30 + Vector((0.2, 0.0))
rug('RugFront', rc.x, rc.y, RFW, RFD, er, M['rug'])
rug('RugRunner', 0.45, 1.80, 2.0, 0.52, 0.0, M['rug2'])
p = tw(0.95, 0.15)
rug('RugTable', p.x + 0.15, p.y, 1.1, 1.6, TROT, M['rug2'])

# ------------------------------------------------------------------ cat bowl on its side + puddle, glass
BOWL = CAM.xy + Vector((-0.17, 0.53))
FWD = Vector((math.sin(CYAW), math.cos(CYAW))); RGT = Vector((math.cos(CYAW), -math.sin(CYAW)))
tocam = (CAM.xy - BOWL).normalized(); vleft = Vector((-tocam.y, tocam.x))
if vleft.dot(RGT) > 0: vleft = -vleft
A2 = (tocam * 0.6 + vleft * 0.8).normalized()
A = Vector((A2.x, A2.y, 0))
P = Vector((A2.y, -A2.x, 0))
if P.xy.dot(CAM.xy - BOWL) < 0:
    P = -P
R_, H_, t_ = 0.078, 0.145, 0.008
prof = [(0, 0), (R_ - 0.01, 0), (R_ - 0.003, 0.002), (R_, 0.009), (R_, H_ - 0.007), (R_ - 0.0015, H_ - 0.002), (R_ - 0.0045, H_), (R_ - t_ + 0.0025, H_),
        (R_ - t_, H_ - 0.003), (R_ - t_, 0.014 + 0.006), (R_ - t_ - 0.007, 0.014), (0, 0.014)]
bowl = lathe('CatBowl', prof, 48, M['bowl'], 'Props', group='props')
Zl = A; Yl = -P; Xl = Yl.cross(Zl)
origin = Vector((BOWL.x, BOWL.y, R_)) - A * (H_ / 2)
bowl.matrix_world = frame_from_axes(Xl, Yl, Zl, origin)
# decal UV (cat face on the side facing the camera = local -Y)
me = bowl.data
duv = me.uv_layers.new(name='DecalUV')
S = 0.085; zc = H_ * 0.42
for poly in me.polygons:
    for li in poly.loop_indices:
        co = me.vertices[me.loops[li].vertex_index].co
        rr = math.hypot(co.x, co.y)
        if rr > R_ - 0.0015 and 0.004 < co.z < H_ - 0.003:
            ang = math.atan2(co.y, co.x) + math.pi / 2
            ang = (ang + math.pi) % (2 * math.pi) - math.pi
            duv.data[li].uv = ((zc - co.z) / S + 0.5, ang * R_ / S + 0.5)
        else:
            duv.data[li].uv = (-1.0, -1.0)
me.uv_layers.active = me.uv_layers['UVMap']
cbox('catBowl', BOWL.x, BOWL.y, H_ + 0.02, 2 * R_ + 0.02, math.atan2(A.y, A.x))

# puddle (irregular thin water blob), from the bowl mouth spreading toward camera/right
def puddle(name, centre, rmean, seed=3):
    rnd = random.Random(seed)
    bm = bmesh.new()
    n = 64
    ph = [rnd.uniform(0, 6.28) for _ in range(4)]
    pts = []
    for k in range(n):
        a = 2 * math.pi * k / n
        r = rmean * (1 + 0.22 * math.sin(2 * a + ph[0]) + 0.12 * math.sin(3 * a + ph[1]) + 0.07 * math.sin(5 * a + ph[2]) + 0.04 * math.sin(9 * a + ph[3]))
        pts.append((centre[0] + r * math.cos(a) * 1.35, centre[1] + r * math.sin(a) * 0.85))
    # rotate ellipse to align with A
    ang = math.atan2(A.y, A.x) + 0.5
    c, s = math.cos(ang), math.sin(ang)
    pts = [(centre[0] + c * (x - centre[0]) - s * (y - centre[1]), centre[1] + s * (x - centre[0]) + c * (y - centre[1])) for x, y in pts]
    bot = [bm.verts.new((x, y, 0.0004)) for x, y in pts]
    top = [bm.verts.new((centre[0] + (x - centre[0]) * 0.985, centre[1] + (y - centre[1]) * 0.985, 0.0022)) for x, y in pts]
    bm.faces.new(top)
    for k in range(n):
        bm.faces.new((bot[k], bot[(k + 1) % n], top[(k + 1) % n], top[k]))
    ob = bpy.data.objects.new(name, mesh_from_bm(name, bm))
    finish(ob, 'Glass', M['puddle'], 'glass')
    ob.visible_shadow = False
    return ob

pc = BOWL + A2 * 0.05 + (CAM.xy - BOWL) * 0.33 + RGT * 0.10
puddle('GlassPuddle', (pc.x, pc.y), 0.16)

# drinking glass on the floor near the table legs
GL = CAM.xy + Vector((0.70, 0.78))
rb, rt, gh, wt, bt = 0.030, 0.035, 0.10, 0.0025, 0.009
gprof = [(0, 0), (rb - 0.003, 0), (rb, 0.0025), (rt, gh - 0.0015), (rt - 0.0008, gh), (rt - wt + 0.0008, gh), (rt - wt, gh - 0.0015),
         (rb - wt + (rt - rb) * (bt / gh), bt + 0.003), (rb - wt - 0.004, bt), (0, bt + 0.0006)]
glass = lathe('GlassCup', gprof, 48, M['glass'], 'Glass', loc=(GL.x, GL.y, 0), group='glass')
glass.visible_shadow = False

# ------------------------------------------------------------------ lights / world / camera
def look_rot(d):
    return Vector(d).normalized().to_track_quat('-Z', 'Y').to_euler()

sun_el, sun_az = math.radians(12.0), math.radians(27.0)
D = Vector((-math.sin(sun_az) * math.cos(sun_el), math.cos(sun_az) * math.cos(sun_el), -math.sin(sun_el)))
sund = bpy.data.lights.new('Sun', 'SUN'); sund.energy = 14.0; sund.color = hexc('#ffa552')[:3]; sund.angle = math.radians(0.35)
sun = bpy.data.objects.new('Sun', sund); col('Lights').objects.link(sun); sun.rotation_euler = look_rot(D)

ad = bpy.data.lights.new('WindowGlow', 'AREA'); ad.shape = 'RECTANGLE'; ad.size = 1.2; ad.size_y = 1.3
ad.energy = 320.0; ad.color = hexc('#ffc27a')[:3]
try:
    ad.spread = math.radians(70)
except Exception:
    pass
ao = bpy.data.objects.new('WindowGlow', ad); col('Lights').objects.link(ao)
ao.location = ((BW0 + BW1) / 2, Y1 + 0.35, (BZ0 + BZ1) / 2 + 0.1); ao.rotation_euler = look_rot((0, -1, -0.25))

fd = bpy.data.lights.new('FillCeiling', 'AREA'); fd.shape = 'RECTANGLE'; fd.size = 3.0; fd.size_y = 3.5
fd.energy = 10.0; fd.color = hexc('#ffd9b0')[:3]
fo = bpy.data.objects.new('FillCeiling', fd); col('Lights').objects.link(fo)
fo.location = (0, -0.3, RH - 0.05); fo.rotation_euler = (0, 0, 0)

world = bpy.data.worlds.new('KitchenWorld'); scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes['Background']
bg.inputs['Color'].default_value = hexc('#ffc58e'); bg.inputs['Strength'].default_value = 0.45
bd = bpy.data.lights.new('BounceFill', 'AREA'); bd.shape = 'DISK'; bd.size = 1.6; bd.energy = 45.0; bd.color = hexc('#ffc79a')[:3]
bo = bpy.data.objects.new('BounceFill', bd); col('Lights').objects.link(bo); bo.location = (-0.5, -0.2, 0.45); bo.rotation_euler = look_rot(Vector((-1.8, 2.3, 1.0)) - Vector((-0.5, -0.2, 0.45)))

camd = bpy.data.cameras.new('CamRef'); camd.lens = CLENS; camd.sensor_width = 36.0; camd.sensor_fit = 'HORIZONTAL'
camd.clip_start = 0.005; camd.clip_end = 30.0
cam = bpy.data.objects.new('CamRef', camd); col('Camera').objects.link(cam)
cam.location = CAM
cam.rotation_euler = Euler((math.pi / 2 + CPITCH, 0, -CYAW), 'XYZ')
scene.camera = cam
fwd = Vector((math.sin(CYAW) * math.cos(CPITCH), math.cos(CYAW) * math.cos(CPITCH), math.sin(CPITCH)))
tgt = CAM + fwd * 3.0
emp = bpy.data.objects.new('CamRef_Target', None); emp.empty_display_type = 'SPHERE'; emp.empty_display_size = 0.05
col('Camera').objects.link(emp); emp.location = tgt

# ------------------------------------------------------------------ UVs for everything (world-box, metres)
bpy.context.view_layer.update()
for ob in scene.objects:
    if ob.type == 'MESH' and 'UVMap' not in ob.data.uv_layers:
        uv_box(ob)

# ------------------------------------------------------------------ render settings
r = scene.render
scene.render.engine = 'CYCLES'
cy = scene.cycles
cy.device = 'GPU'
cy.samples = 128
cy.use_denoising = True
cy.max_bounces = 12; cy.diffuse_bounces = 4; cy.glossy_bounces = 6; cy.transmission_bounces = 12; cy.transparent_max_bounces = 12
cy.caustics_reflective = True; cy.caustics_refractive = True
cy.sample_clamp_indirect = 6.0
cy.blur_glossy = 1.0
r.resolution_x, r.resolution_y, r.resolution_percentage = 1280, 720, 100
vs = scene.view_settings
vs.view_transform = 'AgX'
try:
    vs.look = 'AgX - Punchy'
except Exception:
    pass
vs.exposure = 0.0

# ------------------------------------------------------------------ colliders.json (three.js coords: x, z=-y)
def vfov(lens, sw=36.0, aspect=16 / 9):
    return math.degrees(2 * math.atan((sw / aspect) / 2 / lens))

out = {
    'bounds': {'minX': round(X0 + 0.02, 3), 'maxX': round(X1 - 0.02, 3), 'minZ': round(-Y1 + 0.02, 3), 'maxZ': round(-Y0 + 0.02 - 0.04, 3)},
    'boxes': [dict(name=b['name'], x=round(b['bx'], 3), z=round(-b['by'], 3), w=round(b['w'], 3), d=round(b['d'], 3), rotY=round(b['rot'], 4)) for b in COLL['boxes']],
    'circles': [dict(name=c['name'], x=round(c['bx'], 3), z=round(-c['by'], 3), r=round(c['r'], 3)) for c in COLL['circles']],
    'points': {
        'catSpawn': [-1.05, 0.40],
        'mouseSpawn': [-0.25, -1.93],
        'glass': [round(GL.x, 3), round(-GL.y, 3)],
        'camRefPos': [round(CAM.x, 3), round(CAM.z, 3), round(-CAM.y, 3)],
        'camRefTarget': [round(tgt.x, 3), round(tgt.z, 3), round(-tgt.y, 3)],
        'camRefFov': round(vfov(CLENS), 2),
    },
}
KOUT = os.environ.get('KBUILD_OUT')
if not KOUT:
  with open(os.path.join(HERE, 'colliders_src.json'), 'w') as f:
    json.dump(out, f, indent=1)
  os.makedirs(os.path.join(ROOT, 'game'), exist_ok=True)
  with open(os.path.join(ROOT, 'game', 'colliders.json'), 'w') as f:
    json.dump(out, f, indent=1)

os.makedirs(os.path.join(ROOT, 'assets'), exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=KOUT or os.path.join(ROOT, 'assets', 'kitchen_full.blend'), compress=True)
ntri = 0
dg = bpy.context.evaluated_depsgraph_get()
for ob in scene.objects:
    if ob.type in ('MESH', 'CURVE'):
        ev = ob.evaluated_get(dg)
        try:
            m = ev.to_mesh()
            ntri += sum(len(p.vertices) - 2 for p in m.polygons)
            ev.to_mesh_clear()
        except Exception:
            pass
print('BUILD OK objects=%d tris=%d' % (len(scene.objects), ntri))
