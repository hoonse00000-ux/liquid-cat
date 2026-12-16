# Diagnose the cat bowl region inside the joined Props mesh (read-only).
import bpy, bmesh, sys, math
import numpy as np
from mathutils import Vector
ob = bpy.data.objects['Props']
me = ob.data
print('uv layers', [u.name for u in me.uv_layers], 'attrs', [a.name for a in me.attributes])
C = Vector((-1.42, 0.08, 0.078))
bm = bmesh.new(); bm.from_mesh(me)
uvl = bm.loops.layers.uv.active
mw = ob.matrix_world
bowl, other = [], []
for f in bm.faces:
    c = mw @ f.calc_center_median()
    (bowl if (c - C).length < 0.115 and c.z < 0.17 else other).append(f)
print('bowl faces', len(bowl), 'other', len(other))
def uvarea(fs):
    a = 0.0
    for f in fs:
        uv = [l[uvl].uv for l in f.loops]
        for i in range(1, len(uv) - 1):
            a += abs((uv[i] - uv[0]).cross(uv[i + 1] - uv[0])) / 2
    return a
A3b = sum(f.calc_area() for f in bowl); A3o = sum(f.calc_area() for f in other)
Ub = uvarea(bowl); Uo = uvarea(other)
print('3D area bowl %.4f other %.4f | UV area bowl %.5f other %.4f | density ratio bowl/other %.2f' % (A3b, A3o, Ub, Uo, (Ub / A3b) / (Uo / A3o)))
us = [l[uvl].uv.x for f in bowl for l in f.loops]; vs = [l[uvl].uv.y for f in bowl for l in f.loops]
print('bowl uv bounds', min(us), max(us), min(vs), max(vs))
# overlap test on a raster
N = 1024
def raster(fs):
    g = np.zeros((N, N), np.int32)
    for f in fs:
        uv = [(l[uvl].uv.x * N, l[uvl].uv.y * N) for l in f.loops]
        for i in range(1, len(uv) - 1):
            t = [uv[0], uv[i], uv[i + 1]]
            x0, x1 = int(max(0, min(p[0] for p in t))), int(min(N - 1, max(p[0] for p in t)))
            y0, y1 = int(max(0, min(p[1] for p in t))), int(min(N - 1, max(p[1] for p in t)))
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    px, py = x + 0.5, y + 0.5
                    def s(a, b):
                        return (px - b[0]) * (a[1] - b[1]) - (a[0] - b[0]) * (py - b[1])
                    d1, d2, d3 = s(t[0], t[1]), s(t[1], t[2]), s(t[2], t[0])
                    if not (((d1 < 0) or (d2 < 0) or (d3 < 0)) and ((d1 > 0) or (d2 > 0) or (d3 > 0))):
                        g[y, x] += 1
    return g
gb = raster(bowl)
print('bowl raster cells', int((gb > 0).sum()), 'self-overlap cells', int((gb > 1).sum()))
img = [i for i in bpy.data.images if i.name.startswith('K_Props')]
if img:
    im = img[0]; w, h = im.size
    px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(h, w, 4)
    ys, xs = np.nonzero(gb)
    col = px[(ys * h // N), (xs * w // N), :3].mean(axis=0)
    print('mean atlas colour under bowl UVs', col)
