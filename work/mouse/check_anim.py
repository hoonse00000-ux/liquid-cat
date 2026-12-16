# Per-clip floor penetration + loop check on the deformed mesh
import bpy, sys, os, json
import numpy as np

argv = sys.argv[sys.argv.index('--') + 1:]
ROOT = argv[0]
bpy.ops.wm.open_mainfile(filepath=os.path.join(ROOT, 'assets', 'mouse.blend'))
scene = bpy.context.scene
arm = bpy.data.objects['MouseRig']
body = bpy.data.objects['MouseBody']
me0 = body.data
skin_idx = me0.materials.find('MouseSkin')
pink_idx = me0.materials.find('MousePink')
mat_of_vert = np.full(len(me0.vertices), -1)
for p in me0.polygons:
    for v in p.vertices:
        mat_of_vert[v] = p.material_index
arm.animation_data_create()
out = {}
for act in bpy.data.actions:
    arm.animation_data.action = act
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    mins_skin, mins_pink = [], []
    first = last = None
    for f in range(f0, f1 + 1):
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg)
        m = ev.to_mesh()
        co = np.empty(len(m.vertices) * 3, dtype=np.float32)
        m.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3)
        ev.to_mesh_clear()
        mins_skin.append(float(co[mat_of_vert == skin_idx][:, 2].min()))
        mins_pink.append(float(co[mat_of_vert == pink_idx][:, 2].min()))
        if f == f0:
            first = co.copy()
        if f == f1:
            last = co.copy()
    out[act.name] = dict(range=(f0, f1), skin_min_z=round(min(mins_skin), 4), pink_min_z=round(min(mins_pink), 4),
                         worst_frame_skin=int(np.argmin(mins_skin)) + f0,
                         loop_err=round(float(np.abs(first - last).max()), 6))
print('CHECK', json.dumps(out, indent=0))
