# Dump world-space bounds of kitchen objects relevant to the abilities, in three.js coords (x, y=up, z=-blender_y).
# Usage: blender -b assets/kitchen_full.blend --factory-startup --python-exit-code 1 -P work/abilities/probe_kitchen.py -- out.json
import bpy, sys, json, re
from mathutils import Vector

out = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else None
pat = re.compile(r'^(Fridge|Stove|Cab|Stool|GlassPuddle|CatBowl|Skirt|Counter|Chair|Bench|Table_Leg|TrashCan|Sideboard|GlassCup|Rug)')
dg = bpy.context.evaluated_depsgraph_get()
res = {}
for ob in bpy.data.objects:
    if ob.type != 'MESH' or not pat.match(ob.name):
        continue
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    mw = ob.matrix_world
    xs, ys, zs = [], [], []
    for v in me.vertices:
        w = mw @ v.co
        xs.append(w.x); ys.append(w.y); zs.append(w.z)
    ev.to_mesh_clear()
    if not xs:
        continue
    # three.js: x, y=blender z, z=-blender y
    res[ob.name] = {
        'x': [round(min(xs), 4), round(max(xs), 4)],
        'y': [round(min(zs), 4), round(max(zs), 4)],
        'z': [round(-max(ys), 4), round(-min(ys), 4)],
        'loc3': [round(mw.translation.x, 4), round(mw.translation.z, 4), round(-mw.translation.y, 4)],
        'nv': len(xs),
    }
txt = json.dumps(res, indent=1, sort_keys=True)
if out:
    open(out, 'w').write(txt)
print('N', len(res))
