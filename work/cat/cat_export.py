# Export game/cat.glb from assets/cat.blend and verify the GLB JSON.
# usage: blender -b assets/cat.blend -P cat_export.py
import bpy, os, sys, json, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from catlib import ROOT

out = os.path.join(ROOT, 'game', 'cat.glb')
os.makedirs(os.path.dirname(out), exist_ok=True)
scn = bpy.context.scene
rig = bpy.data.objects['CatRig']; body = bpy.data.objects['CatBody']; eyes = bpy.data.objects['CatEyes']

# GLB-side CatJelly: cheap, dark glossy description (the game builds its own jelly shader;
# the full transmissive/volume material stays in the .blend). Not saved back to the .blend.
jm = bpy.data.materials['CatJelly']
nt = jm.node_tree
bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
outn = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL')
for l in list(nt.links):
    if l.to_node == outn and l.to_socket.name == 'Volume':
        nt.links.remove(l)
bs.inputs['Base Color'].default_value = (0.018, 0.012, 0.009, 1)
bs.inputs['Transmission Weight'].default_value = 0.0
bs.inputs['Roughness'].default_value = 0.08

rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
for o in scn.objects:
    o.select_set(o in (rig, body, eyes))
bpy.context.view_layer.objects.active = rig

bpy.ops.export_scene.gltf(
    filepath=out, export_format='GLB', use_selection=True,
    export_apply=True, export_yup=True,
    export_texcoords=True, export_normals=True, export_tangents=False,
    export_materials='EXPORT', export_image_format='JPEG', export_jpeg_quality=90,
    export_cameras=False, export_lights=False, export_extras=False,
    export_skins=True, export_all_influences=False, export_def_bones=False,
    export_morph=False,
    export_animations=True, export_animation_mode='ACTIONS',
    export_force_sampling=True, export_frame_step=1, export_frame_range=False,
    export_anim_single_armature=True, export_reset_pose_bones=True,
    export_optimize_animation_size=True, export_anim_slide_to_zero=False,
    export_draco_mesh_compression_enable=False,
)

# ---------------------------------------------------------------- verify
with open(out, 'rb') as f:
    data = f.read()
magic, ver, length = struct.unpack('<III', data[:12])
clen, ctype = struct.unpack('<II', data[12:20])
gj = json.loads(data[20:20 + clen])
acc = gj['accessors']
print('GLB size bytes', len(data), 'version', ver)
print('extensionsUsed', gj.get('extensionsUsed'))
for a in gj.get('animations', []):
    tmax = max(acc[s['input']]['max'][0] for s in a['samplers'])
    tmin = min(acc[s['input']]['min'][0] for s in a['samplers'])
    print('CLIP %-10s %.3f s  (t %.3f..%.3f) channels %d' % (a['name'], tmax - tmin, tmin, tmax, len(a['channels'])))
tris = 0
for m in gj['meshes']:
    for p in m['primitives']:
        tris += acc[p['indices']]['count'] // 3
        print('MESH', m['name'], 'attrs', sorted(p['attributes'].keys()), 'mat', gj['materials'][p['material']]['name'])
print('TRIS', tris)
for s in gj.get('skins', []):
    print('SKIN joints', len(s['joints']))
print('NODES', [n.get('name') for n in gj['nodes']][:6], '...', len(gj['nodes']))
print('CAMERAS', len(gj.get('cameras', [])), 'IMAGES', [(i.get('mimeType'), i.get('name')) for i in gj.get('images', [])])
