# Overlay workbench renders of the model on the reference sheet crops (700 sheet px = 1 m).
# usage: blender -b file.blend -P overlay.py -- out.png
import bpy, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catlib import *
from mathutils import Vector

out = os.path.join(HERE, sys.argv[sys.argv.index('--') + 1])
PXM = 700.0
FLOOR = 330
scn = bpy.context.scene
for o in list(scn.objects):
    if o.type in ('CAMERA', 'LIGHT'):
        bpy.data.objects.remove(o)
scn.render.engine = 'BLENDER_WORKBENCH'
sh = scn.display.shading
sh.light = 'STUDIO'; sh.color_type = 'SINGLE'; sh.single_color = (0.2, 0.5, 1.0)
scn.render.film_transparent = True
scn.render.image_settings.file_format = 'PNG'
scn.render.image_settings.color_mode = 'RGBA'

sheet_im = bpy.data.images.load(os.path.join(ROOT, 'ref', 'liquid_cat_sheet.webp'))
SW, SH = sheet_im.size
sheet = np.array(sheet_im.pixels[:], dtype=np.float32).reshape(SH, SW, 4)[::-1]

# (name, crop x0,y0,x1,y1, cat-centre-x in sheet, cam dir, up)
views = [
    ('side', (420, 100, 760, 340), 590, Vector((1, 0, 0)), 'side'),
    ('front', (80, 100, 340, 340), 196.5, Vector((0, -1, 0)), 'front'),
    ('back', (820, 100, 1130, 340), 941, Vector((0, 1, 0)), 'back'),
]
panels = []
SC = 2
for name, (x0, y0, x1, y1), cx, d, kind in views:
    W, H = x1 - x0, y1 - y0
    scn.render.resolution_x = W * SC
    scn.render.resolution_y = H * SC
    mx = ((x0 + x1) / 2 - cx) / PXM      # horizontal offset of crop centre (m, screen-right)
    mz = (FLOOR - (y0 + y1) / 2) / PXM
    if kind == 'side':   # camera at +X, screen right = +Y
        c = Vector((0, mx, mz))
    elif kind == 'front':  # camera at -Y, screen right = +X
        c = Vector((mx, 0, mz))
    else:  # back: camera at +Y, screen right = -X
        c = Vector((-mx, 0, mz))
    cam = add_camera('c_' + name, c + d * 3, c, ortho=max(W, H) / PXM)
    scn.camera = cam
    p = os.path.join(HERE, '_ov_%s.png' % name)
    scn.render.filepath = p
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(p)
    r = np.array(im.pixels[:], dtype=np.float32).reshape(H * SC, W * SC, 4)[::-1]
    bpy.data.images.remove(im); os.remove(p)
    crop = sheet[y0:y1, x0:x1]
    crop = np.repeat(np.repeat(crop, SC, 0), SC, 1)
    a = r[..., 3:4] * 0.55
    ov = crop * (1 - a) + r * a
    ov[..., 3] = 1
    panels.append(np.concatenate([crop, ov], axis=1))
Wt = max(p.shape[1] for p in panels)
Hm = sum(p.shape[0] for p in panels)
sheet_out = np.ones((Hm, Wt, 4), dtype=np.float32)
y = 0
for p in panels:
    sheet_out[y:y + p.shape[0], :p.shape[1]] = p
    y += p.shape[0]
o = bpy.data.images.new('o', Wt, Hm, alpha=True)
o.pixels = sheet_out[::-1].ravel()
o.filepath_raw = out; o.file_format = 'PNG'; o.save()
print('WROTE', out)
