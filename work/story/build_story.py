# Build work/story/story.blend from the read-only sources.
# blender -b --factory-startup assets/kitchen_full.blend -P work/story/build_story.py
import bpy, os, math
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
ASSETS = os.path.join(ROOT, 'assets')
sc = bpy.context.scene


def append(blend, coll_name, prefix):
    path = os.path.join(ASSETS, blend)
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.collections = [coll_name]
        dst.actions = list(src.actions)
        names = list(src.actions)
    coll = dst.collections[0]
    sc.collection.children.link(coll)
    acts = {}
    for n, a in zip(names, dst.actions):
        a.name = prefix + n
        a.use_fake_user = True
        acts[n] = a
    return coll, acts


cat_coll, cat_acts = append('cat.blend', 'Cat', 'Cat_')
mouse_coll, mouse_acts = append('mouse.blend', 'Mouse', 'Mouse_')
print('CAT ACTIONS', sorted(a.name for a in cat_acts.values()))
print('MOUSE ACTIONS', sorted(a.name for a in mouse_acts.values()))
for o in list(cat_coll.objects) + list(mouse_coll.objects):
    print('OBJ', o.name, o.type, 'parent=', o.parent.name if o.parent else None)

# park both characters out of view; shot.py places them
bpy.data.objects['CatRig'].location = (-1.6, -0.2, 0.0)
bpy.data.objects['MouseRig'].location = (-1.6, 0.7, 0.0)
for rig, acts, a0 in ((bpy.data.objects['CatRig'], cat_acts, 'CurledUp'), (bpy.data.objects['MouseRig'], mouse_acts, 'Sniff')):
    ad = rig.animation_data or rig.animation_data_create()
    ad.action = acts[a0]
    if hasattr(ad, 'action_slot') and ad.action_slot is None and len(acts[a0].slots):
        ad.action_slot = acts[a0].slots[0]

# --- story lighting (golden late-afternoon sun through the back window, behind the stove/sink) ---
el, az = math.radians(27.0), math.radians(155.0)
D = Vector((-math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), -math.sin(el)))
sun = bpy.data.objects['Sun']
sun.rotation_euler = D.to_track_quat('-Z', 'Y').to_euler()
sun.data.energy = 16.0
sun.data.color = (1.0, 0.52, 0.18)
sun.data.angle = math.radians(1.2)
sc.world.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.2
bpy.data.objects['BounceFill'].data.energy = 15.0
bpy.data.objects['FillCeiling'].data.energy = 4.0

# --- colour management: warm, contrasty ---
vs = sc.view_settings
vs.view_transform = 'AgX'
vs.look = 'AgX - Punchy'
vs.exposure = -0.8
vs.gamma = 1.0

# --- render defaults ---
sc.render.engine = 'CYCLES'
sc.cycles.device = 'GPU'
sc.cycles.use_denoising = True
sc.cycles.denoiser = 'OPENIMAGEDENOISE'
sc.cycles.use_adaptive_sampling = True
sc.cycles.adaptive_threshold = 0.015
sc.cycles.sample_clamp_indirect = 8.0
sc.cycles.blur_glossy = 0.6
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1920, 1080, 100

out = os.path.join(HERE, 'story.blend')
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
print('SAVED', out)
