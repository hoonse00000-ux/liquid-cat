# Shared helpers for the realistic-cat (round 2) scripts.  Blender 4.5, headless.
import bpy, os, sys, math, importlib.util
from mathutils import Vector, Matrix, Quaternion

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))


def load_cat_build():
    """import the round-0 builder (project root cat_build.py) under its own name"""
    if 'cat0' in sys.modules:
        return sys.modules['cat0']
    spec = importlib.util.spec_from_file_location('cat0', os.path.join(ROOT, 'cat_build.py'))
    mod = importlib.util.module_from_spec(spec)
    sys.modules['cat0'] = mod
    spec.loader.exec_module(mod)
    return mod


def look_at_rot(loc, target, up=Vector((0, 0, 1))):
    d = (Vector(target) - Vector(loc)).normalized()
    if abs(d.dot(up)) > 0.999:
        up = Vector((0, 1, 0))
    right = d.cross(up).normalized()
    cup = right.cross(d).normalized()
    return Matrix((right, cup, -d)).transposed().to_quaternion()


def link(ob, coll=None):
    (coll or bpy.context.scene.collection).objects.link(ob)
    return ob


def add_camera(name, loc, target, ortho=None, lens=50, up=Vector((0, 0, 1))):
    cd = bpy.data.cameras.new(name)
    if ortho:
        cd.type = 'ORTHO'
        cd.ortho_scale = ortho
    else:
        cd.lens = lens
    cd.clip_start = 0.01
    cd.clip_end = 50
    cam = link(bpy.data.objects.new(name, cd))
    cam.location = loc
    cam.rotation_mode = 'QUATERNION'
    cam.rotation_quaternion = look_at_rot(loc, target, up)
    return cam


def add_area(name, loc, target, energy, size, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, 'AREA')
    ld.energy = energy
    ld.size = size
    ld.color = color
    ob = link(bpy.data.objects.new(name, ld))
    ob.location = loc
    ob.rotation_mode = 'QUATERNION'
    ob.rotation_quaternion = look_at_rot(loc, target)
    return ob


def compose(paths, cols, out, bg=(0.5, 0.5, 0.5)):
    import numpy as np
    imgs = []
    for p in paths:
        im = bpy.data.images.load(p)
        w, h = im.size
        imgs.append(np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4))
        bpy.data.images.remove(im)
    h, w = imgs[0].shape[:2]
    rows = (len(imgs) + cols - 1) // cols
    sheet = np.zeros((rows * h, cols * w, 4), dtype=np.float32)
    sheet[..., 0], sheet[..., 1], sheet[..., 2], sheet[..., 3] = bg[0], bg[1], bg[2], 1
    for i, a in enumerate(imgs):
        r, c = divmod(i, cols)
        rr = rows - 1 - r
        sheet[rr * h:(rr + 1) * h, c * w:(c + 1) * w] = a
    out_im = bpy.data.images.new('sheet', cols * w, rows * h, alpha=True)
    out_im.pixels = sheet.ravel()
    out_im.filepath_raw = out
    out_im.file_format = 'PNG'
    out_im.save()
    bpy.data.images.remove(out_im)


def iter_fcurves(action):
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
