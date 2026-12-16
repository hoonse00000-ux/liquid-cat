# blender -b --factory-startup -P sheet.py -- out.png cols tileW img1 img2 ...
# makes a contact sheet (nearest-neighbour downscale via numpy), saved as PNG in sRGB display space
import bpy, sys, numpy as np
argv = sys.argv[sys.argv.index('--') + 1:]
out, cols, tw = argv[0], int(argv[1]), int(argv[2])
paths = argv[3:]
tiles = []
for p in paths:
    im = bpy.data.images.load(p)
    im.colorspace_settings.name = 'Non-Color'   # keep raw display values
    w, h = im.size
    a = np.empty(w * h * 4, dtype=np.float32); im.pixels.foreach_get(a)
    a = a.reshape(h, w, 4)
    th = int(round(tw * h / w))
    ys = (np.arange(th) * h / th).astype(int); xs = (np.arange(tw) * w / tw).astype(int)
    # box-ish filter: average 2x2 offsets
    acc = np.zeros((th, tw, 4), np.float32)
    for oy in (0, 0.5):
        for ox in (0, 0.5):
            yy = np.clip((ys + oy * h / th).astype(int), 0, h - 1); xx = np.clip((xs + ox * w / tw).astype(int), 0, w - 1)
            acc += a[yy][:, xx]
    tiles.append(acc / 4)
    bpy.data.images.remove(im)
th = max(t.shape[0] for t in tiles)
rows = (len(tiles) + cols - 1) // cols
pad = 4
H = rows * th + (rows + 1) * pad; W = cols * tw + (cols + 1) * pad
sheet = np.ones((H, W, 4), np.float32) * 0.15; sheet[..., 3] = 1
for i, t in enumerate(tiles):
    r, c = divmod(i, cols)
    y0 = H - (r + 1) * (th + pad)  # blender images are bottom-up
    x0 = pad + c * (tw + pad)
    sheet[y0:y0 + t.shape[0], x0:x0 + tw] = t
img = bpy.data.images.new('sheet', W, H, alpha=False)
img.colorspace_settings.name = 'Non-Color'
img.pixels.foreach_set(sheet.ravel())
img.filepath_raw = out; img.file_format = 'PNG'; img.save()
print('SHEET', out, W, H)
