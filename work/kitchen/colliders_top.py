# Top-down orthographic section (z < 0.45 m) of the kitchen with game/colliders.json drawn on top.
# usage: blender -b assets/kitchen_full.blend -P colliders_top.py -- out.png
import bpy, bmesh, json, math, os, sys
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
argv = sys.argv[sys.argv.index('--') + 1:]
out = argv[0]
C = json.load(open(os.path.join(ROOT, 'game', 'colliders.json')))
sc = bpy.context.scene
Z = 0.385
coll = bpy.data.collections.new('Debug'); sc.collection.children.link(coll)

def mat(name, rgba):
    m = bpy.data.materials.new(name); m.diffuse_color = rgba; return m
M_BOX = mat('dbg_box', (1, 0.05, 0.05, 1)); M_CIR = mat('dbg_cir', (0.1, 0.3, 1, 1)); M_BND = mat('dbg_bnd', (0, 0.9, 1, 1))
M_CAT = mat('dbg_cat', (0, 1, 0, 1)); M_MOUSE = mat('dbg_mouse', (1, 0, 1, 1)); M_GLASS = mat('dbg_glass', (0, 1, 1, 1)); M_CAM = mat('dbg_cam', (1, 1, 0, 1))

def add(name, bm, m):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); coll.objects.link(ob); me.materials.append(m); return ob

def rect(name, cx, cy, w, d, rot, m, lw=0.012):
    bm = bmesh.new()
    c, s = math.cos(rot), math.sin(rot)
    def P(x, y):
        return bm.verts.new((cx + c * x - s * y, cy + s * x + c * y, Z))
    o = [P(-w / 2, -d / 2), P(w / 2, -d / 2), P(w / 2, d / 2), P(-w / 2, d / 2)]
    i = [P(-w / 2 + lw, -d / 2 + lw), P(w / 2 - lw, -d / 2 + lw), P(w / 2 - lw, d / 2 - lw), P(-w / 2 + lw, d / 2 - lw)]
    for k in range(4):
        bm.faces.new((o[k], o[(k + 1) % 4], i[(k + 1) % 4], i[k]))
    add(name, bm, m)

def ring(name, cx, cy, r, m, lw=0.008, filled=False):
    bm = bmesh.new(); n = 32
    if filled:
        vs = [bm.verts.new((cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), Z)) for k in range(n)]
        bm.faces.new(vs)
    else:
        o = [bm.verts.new((cx + r * math.cos(2 * math.pi * k / n), cy + r * math.sin(2 * math.pi * k / n), Z)) for k in range(n)]
        ri = max(r - lw, 0.002)
        i = [bm.verts.new((cx + ri * math.cos(2 * math.pi * k / n), cy + ri * math.sin(2 * math.pi * k / n), Z)) for k in range(n)]
        for k in range(n):
            bm.faces.new((o[k], o[(k + 1) % n], i[(k + 1) % n], i[k]))
    add(name, bm, m)

b = C['bounds']
rect('bounds', (b['minX'] + b['maxX']) / 2, -(b['minZ'] + b['maxZ']) / 2, b['maxX'] - b['minX'], b['maxZ'] - b['minZ'], 0, M_BND, 0.02)
for bx in C['boxes']:
    rect(bx['name'], bx['x'], -bx['z'], bx['w'], bx['d'], bx.get('rotY', 0), M_BOX)
for ci in C['circles']:
    ring(ci['name'], ci['x'], -ci['z'], ci['r'], M_CIR)
p = C['points']
ring('catSpawn', p['catSpawn'][0], -p['catSpawn'][1], 0.06, M_CAT, filled=True)
ring('mouseSpawn', p['mouseSpawn'][0], -p['mouseSpawn'][1], 0.06, M_MOUSE, filled=True)
ring('glass', p['glass'][0], -p['glass'][1], 0.045, M_GLASS, lw=0.012)
cp = p['camRefPos']; ct = p['camRefTarget']
ring('cam', cp[0], -cp[2], 0.04, M_CAM, filled=True)
a = Vector((cp[0], -cp[2])); t = Vector((ct[0], -ct[2])); dvec = (t - a).normalized() * 1.0
rect('camdir', (a.x + a.x + dvec.x) / 2, (a.y + a.y + dvec.y) / 2, 1.0, 0.02, math.atan2(dvec.y, dvec.x), M_CAM, lw=0.01)

for ob in sc.objects:
    if ob.name.startswith('Ceiling'):
        ob.hide_render = True
camd = bpy.data.cameras.new('TopCam'); camd.type = 'ORTHO'; camd.ortho_scale = 5.8; camd.clip_start = 0.001; camd.clip_end = 2.0
cam = bpy.data.objects.new('TopCam', camd); coll.objects.link(cam); cam.location = (0, 0, 0.40); cam.rotation_euler = (0, 0, 0)
sc.camera = cam
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light = 'FLAT'; sh.color_type = 'MATERIAL'; sh.show_shadows = False; sh.show_cavity = False
sh.show_object_outline = True
sc.view_settings.view_transform = 'Standard'
sc.view_settings.look = 'None'
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 950, 1180, 100
sc.render.film_transparent = False
sc.render.image_settings.file_format = 'PNG'
sc.render.filepath = out
bpy.ops.render.render(write_still=True)
print('TOP DONE', out)
