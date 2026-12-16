# Re-import game/realcat.glb into an empty scene, list what came in, compare a posed frame with the source
# rig, and save work/realcat/reimport.blend (renderable with rc_render.py).
import bpy, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import ROOT, HERE

src = os.path.join(ROOT, 'assets', 'realcat.blend')
glb = os.path.join(ROOT, 'game', 'realcat.glb')


def eval_body(ob_body):
    dg = bpy.context.evaluated_depsgraph_get()
    ev = ob_body.evaluated_get(dg)
    me = ev.to_mesh()
    co = np.array([ob_body.matrix_world @ v.co for v in me.vertices])
    ev.to_mesh_clear()
    return co


def set_act(rig, name, f):
    act = bpy.data.actions[name]
    rig.animation_data_create()
    rig.animation_data.action = act
    if rig.animation_data.action_slot is None and len(act.slots):
        rig.animation_data.action_slot = act.slots[0]
    bpy.context.scene.frame_set(f)


checks = [('Sit', 30), ('SleepCurl', 0), ('Walk', 8), ('HopUp', 20), ('WakeStretch', 46)]
bpy.ops.wm.open_mainfile(filepath=src)
rig = bpy.data.objects['RealCatRig']
ref = {}
for nm, f in checks:
    set_act(rig, nm, f)
    co = eval_body(bpy.data.objects['RealCatBody'])
    ref[nm] = (co.min(0), co.max(0))

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.render.fps = 30
bpy.ops.import_scene.gltf(filepath=glb)
print('IMPORTED objects', sorted((o.name, o.type) for o in bpy.data.objects))
print('IMPORTED actions', sorted(a.name for a in bpy.data.actions))
print('IMPORTED materials', sorted(m.name for m in bpy.data.materials))
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
arm.name = 'RealCatRig'
body = bpy.data.objects['RealCatBody']
for o in bpy.data.objects:
    if o.animation_data:
        o.animation_data.action = None
for a in list(bpy.data.actions):
    base = a.name.split('_')[0]
    if base != a.name and base not in bpy.data.actions:
        a.name = base
    a.use_fake_user = True
print('renamed actions', sorted(a.name for a in bpy.data.actions))
for nm, f in checks:
    set_act(arm, nm, f)
    co = eval_body(body)
    lo, hi = co.min(0), co.max(0)
    d = max(np.abs(lo - ref[nm][0]).max(), np.abs(hi - ref[nm][1]).max())
    print('COMPARE %-12s f%-3d bbox diff vs source %.4f m' % (nm, f, d))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(HERE, 'reimport.blend'))
print('SAVED reimport.blend')
