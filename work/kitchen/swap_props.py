# Swap the re-baked Props mesh + K_Props atlas into assets/kitchen_bake.blend and re-export game/kitchen.glb
# usage: blender -b assets/kitchen_bake.blend -P swap_props.py
import bpy, os, numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..'))
JPG = os.path.join(HERE, 'bake', 'K_Props.jpg')
src = os.path.join(HERE, 'props_new.blend')
with bpy.data.libraries.load(src, link=False) as (fr, to):
    to.objects = ['Props']
newob = to.objects[0]
old = bpy.data.objects['Props']
mat = old.data.materials[0]
assert mat.name == 'K_Props', mat.name
newme = newob.data
newme.materials.clear(); newme.materials.append(mat)
oldme = old.data
old.data = newme
# the appended object is not linked to a scene, so its matrix_world is never evaluated (identity): use the basis
old.parent = None
old.matrix_world = newob.matrix_basis.copy()
print('SWAP matrix loc', tuple(round(v, 4) for v in old.matrix_world.translation))
bpy.data.objects.remove(newob)
bpy.data.meshes.remove(oldme)
newme.name = 'Props'
a = np.empty(len(newme.loops) * 2, np.float32); newme.uv_layers[0].data.foreach_get('uv', a)
print('SWAP uv layers', [u.name for u in newme.uv_layers], 'uv bounds', a.min(), a.max())
img = [n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE'][0].image
if img.packed_file:
    img.unpack(method='REMOVE')
img.filepath = JPG
img.reload()
img.pack()
print('SWAP image', img.name, img.size[:])
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(ROOT, 'assets', 'kitchen_bake.blend'), compress=True)
bpy.ops.object.select_all(action='DESELECT')
for ob in bpy.context.scene.objects:
    if ob.type == 'MESH':
        ob.select_set(True)
props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
kw = dict(filepath=os.path.join(ROOT, 'game', 'kitchen.glb'), export_format='GLB', use_selection=True,
          export_apply=True, export_cameras=False, export_lights=False, export_texcoords=True, export_normals=True,
          export_materials='EXPORT', export_yup=True)
opt = dict(export_image_format='JPEG', export_draco_mesh_compression_enable=False, export_jpeg_quality=88,
           export_image_quality=88, export_extras=False, export_animations=False, export_tangents=False,
           export_vertex_color='NONE', export_all_vertex_colors=False)
for k, v in opt.items():
    if k in props:
        kw[k] = v
bpy.ops.export_scene.gltf(**kw)
print('SWAP exported', os.path.getsize(kw['filepath']) / 1e6, 'MB')
