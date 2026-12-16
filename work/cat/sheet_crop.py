# Crop a region of the reference sheet, upscale, draw a px grid (thin every 10, thick every 50) -> PNG
# usage: blender -b -P sheet_crop.py -- x0 y0 x1 y1 scale out.png   (sheet px, y down)
import bpy, sys, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
a = sys.argv[sys.argv.index('--') + 1:]
x0, y0, x1, y1, sc = map(int, a[:5]); out = os.path.join(HERE, a[5])
im = bpy.data.images.load(os.path.join(HERE, '..', '..', 'ref', 'liquid_cat_sheet.webp'))
w, h = im.size
px = np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1]  # top-down
crop = px[y0:y1, x0:x1]
big = np.repeat(np.repeat(crop, sc, axis=0), sc, axis=1).copy()
for yy in range(y0, y1):
    if yy % 10 == 0:
        r = (yy - y0) * sc
        col = (0, 0, 1, 1) if yy % 50 == 0 else (0.2, 0.2, 0.6, 1)
        big[r:r + (2 if yy % 50 == 0 else 1), :] = col
for xx in range(x0, x1):
    if xx % 10 == 0:
        c = (xx - x0) * sc
        col = (1, 0, 0, 1) if xx % 50 == 0 else (0.6, 0.2, 0.2, 1)
        big[:, c:c + (2 if xx % 50 == 0 else 1)] = col
H, W = big.shape[:2]
o = bpy.data.images.new('o', W, H, alpha=True)
o.pixels = big[::-1].ravel()
o.filepath_raw = out; o.file_format = 'PNG'; o.save()
print('WROTE', out, W, H)
