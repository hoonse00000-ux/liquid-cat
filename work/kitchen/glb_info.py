# Print a summary of a GLB (nodes, meshes, materials, images, triangle count) without importing it.
import json, struct, sys, os
p = sys.argv[sys.argv.index('--') + 1]
d = open(p, 'rb').read()
jl = struct.unpack('<I', d[12:16])[0]
J = json.loads(d[20:20 + jl])
tris = 0
for m in J['meshes']:
    for pr in m['primitives']:
        tris += J['accessors'][pr['indices']]['count'] // 3
print('GLB', os.path.getsize(p) / 1e6, 'MB')
print('nodes', [n.get('name') for n in J['nodes']])
print('materials', [(m.get('name'), 'tex' if 'baseColorTexture' in m.get('pbrMetallicRoughness', {}) else '-') for m in J['materials']])
print('images', [(i.get('name'), i.get('mimeType')) for i in J.get('images', [])])
print('extensionsUsed', J.get('extensionsUsed'))
print('triangles', tris)
print('cameras', len(J.get('cameras', [])), 'lights', 'KHR_lights_punctual' in json.dumps(J.get('extensions', {})))
