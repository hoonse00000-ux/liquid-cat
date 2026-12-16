# Quick shape check: Workbench render of front/side/back/top (+3/4) of whatever .blend is given.
# usage: blender -b file.blend -P render_clay.py -- out.png
import bpy, sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catlib import *
from mathutils import Vector

out = os.path.join(HERE, sys.argv[sys.argv.index('--') + 1])
scn = bpy.context.scene
for o in list(scn.objects):
    if o.type in ('CAMERA', 'LIGHT'):
        bpy.data.objects.remove(o)
scn.render.engine = 'BLENDER_WORKBENCH'
sh = scn.display.shading
sh.light = 'STUDIO'
sh.color_type = 'SINGLE'
sh.single_color = (1.0, 0.45, 0.08)
sh.show_cavity = False
sh.show_specular_highlight = True
scn.render.resolution_x = 480
scn.render.resolution_y = 480
scn.render.film_transparent = False
scn.display.shading.background_type = 'VIEWPORT'
scn.display.shading.background_color = (0.55, 0.53, 0.55)
scn.render.image_settings.file_format = 'PNG'
c = Vector((0, 0.0, 0.15))
views = [
    ('front', c + Vector((0, -2, 0)), Vector((0, 0, 1))),
    ('side', c + Vector((2, 0, 0)), Vector((0, 0, 1))),
    ('back', c + Vector((0, 2, 0)), Vector((0, 0, 1))),
    ('top', c + Vector((0, 0, 2)), Vector((0, 1, 0))),
]
paths = []
for name, loc, up in views:
    cam = add_camera('cam_' + name, loc, c, ortho=0.52, up=up)
    scn.camera = cam
    p = os.path.join(HERE, '_tmp_%s.png' % name)
    scn.render.filepath = p
    bpy.ops.render.render(write_still=True)
    paths.append(p)
compose(paths, 4, out)
for p in paths:
    os.remove(p)
print('WROTE', out)
