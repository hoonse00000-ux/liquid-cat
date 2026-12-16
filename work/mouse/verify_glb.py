# Verify game/mouse.glb: parse JSON chunk + re-import in a fresh Blender scene.
import bpy, sys, os, json, struct

argv = sys.argv[sys.argv.index('--') + 1:]
ROOT = argv[0]
GLB = os.path.join(ROOT, 'game', 'mouse.glb')
with open(GLB, 'rb') as fh:
    data = fh.read()
magic, ver, length = struct.unpack_from('<III', data, 0)
clen, ctype = struct.unpack_from('<II', data, 12)
js = json.loads(data[20:20 + clen].decode('utf-8'))
acc = js['accessors']
rep = {'bytes': len(data), 'version': ver, 'extensionsUsed': js.get('extensionsUsed', []),
       'cameras': len(js.get('cameras', [])),
       'lights': len(js.get('extensions', {}).get('KHR_lights_punctual', {}).get('lights', [])),
       'skins': [(s.get('name'), len(s['joints'])) for s in js.get('skins', [])],
       'materials': [m.get('name') for m in js.get('materials', [])]}
meshes = []
tris = 0
for m in js.get('meshes', []):
    for p in m['primitives']:
        n = acc[p['indices']]['count'] // 3 if 'indices' in p else acc[p['attributes']['POSITION']]['count'] // 3
        tris += n
        meshes.append((m.get('name'), js['materials'][p['material']]['name'] if 'material' in p else None, n,
                       sorted(p['attributes'].keys())))
rep['meshes'] = meshes
rep['tris'] = tris
nodes = js['nodes']
rep['mesh_nodes'] = [(n.get('name'), n.get('skin')) for n in nodes if 'mesh' in n]
anims = []
for a in js.get('animations', []):
    tmax = max(acc[s['input']]['max'][0] for s in a['samplers'])
    tmin = min(acc[s['input']]['min'][0] for s in a['samplers'])
    anims.append((a['name'], round(tmin, 4), round(tmax, 4), len(a['channels'])))
rep['animations'] = anims
pos = [acc[p['attributes']['POSITION']] for m in js['meshes'] for p in m['primitives']]
rep['pos_min'] = [round(min(a['min'][i] for a in pos), 4) for i in range(3)]
rep['pos_max'] = [round(max(a['max'][i] for a in pos), 4) for i in range(3)]
print('GLBJSON', json.dumps(rep))

# re-import
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
acts = [(a.name, tuple(round(x, 2) for x in a.frame_range)) for a in bpy.data.actions]
objs = [(o.name, o.type) for o in bpy.data.objects]
print('REIMPORT', json.dumps({'actions': acts, 'objects': objs}))
