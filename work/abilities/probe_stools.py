# Stool leg / rung axes, door bottoms and the puddle outline, printed in three.js coords (x, y=up, z=-blender_y).
import bpy, re
from mathutils import Vector

def t3(v):
    return (round(v.x, 4), round(v.z, 4), round(-v.y, 4))

for ob in sorted(bpy.data.objects, key=lambda o: o.name):
    if ob.type != 'MESH':
        continue
    n = ob.name
    if re.match(r'^Stool\d_(Leg|Rung)\d$', n):
        zs = [v.co.z for v in ob.data.vertices]
        a = ob.matrix_world @ Vector((0, 0, min(zs)))
        b = ob.matrix_world @ Vector((0, 0, max(zs)))
        print('AXIS', n, t3(a), t3(b))
    elif re.match(r'^(Cab\w+_Door\d|Fridge_DoorLow|Stove_Drawer|Stove_Door)$', n):
        mw = ob.matrix_world
        ws = [mw @ v.co for v in ob.data.vertices]
        print('DOOR', n, 'ymin %.4f ymax %.4f' % (min(w.z for w in ws), max(w.z for w in ws)),
              'x[%.3f,%.3f] z[%.3f,%.3f]' % (min(w.x for w in ws), max(w.x for w in ws), -max(w.y for w in ws), -min(w.y for w in ws)))
    elif n == 'GlassPuddle':
        mw = ob.matrix_world
        vs = ob.data.vertices
        top = [mw @ v.co for v in vs if v.co.z > 0.0015]
        print('PUDDLE_TOP_N', len(top))
        print('PUDDLE', ';'.join('%.4f,%.4f' % (w.x, -w.y) for w in top))
