# Export game/realcat.glb from assets/realcat.blend and verify it by parsing the GLB JSON chunk.
# usage: blender -b assets/realcat.blend --factory-startup --python-exit-code 1 -P rc_export.py
import bpy, os, sys, json, struct, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import ROOT

out = os.path.join(ROOT, 'game', 'realcat.glb')
scn = bpy.context.scene
scn.render.fps = 30
rig = bpy.data.objects['RealCatRig']
objs = [rig] + [bpy.data.objects[n] for n in ('RealCatBody', 'RealCatEyes', 'RealCatWhiskers')]
if rig.animation_data:
    rig.animation_data.action = None
for pb in rig.pose.bones:
    pb.location = (0, 0, 0); pb.rotation_quaternion = (1, 0, 0, 0); pb.scale = (1, 1, 1)
for o in scn.objects:
    o.select_set(o in objs)
bpy.context.view_layer.objects.active = rig
scn.frame_set(0)

bpy.ops.export_scene.gltf(
    filepath=out, export_format='GLB', use_selection=True,
    export_apply=True, export_yup=True,
    export_texcoords=True, export_normals=True, export_tangents=False,
    export_materials='EXPORT', export_image_format='JPEG', export_jpeg_quality=92,
    export_cameras=False, export_lights=False, export_extras=False,
    export_skins=True, export_all_influences=False, export_def_bones=False,
    export_morph=False,
    export_animations=True, export_animation_mode='ACTIONS',
    export_force_sampling=True, export_frame_step=1, export_frame_range=False,
    export_anim_single_armature=True, export_reset_pose_bones=True,
    export_optimize_animation_size=True, export_anim_slide_to_zero=False,
    export_draco_mesh_compression_enable=False,
)

# ---------------------------------------------------------------- verify (parse GLB)
data = open(out, 'rb').read()
magic, ver, length = struct.unpack('<III', data[:12])
clen, ctype = struct.unpack('<II', data[12:20])
gj = json.loads(data[20:20 + clen])
bin_off = 20 + clen + 8
binary = data[bin_off:]
acc, bvs = gj['accessors'], gj['bufferViews']
print('GLB bytes', len(data), 'magic ok', magic == 0x46546C67, 'version', ver)
print('extensionsUsed', gj.get('extensionsUsed'))
print('NODES', [n.get('name') for n in gj['nodes'] if 'mesh' in n or 'skin' in n or n.get('name') == 'RealCatRig'])
tris = 0
for m in gj['meshes']:
    for p in m['primitives']:
        t = acc[p['indices']]['count'] // 3
        tris += t
        print('MESH %-16s tris %5d mat %-15s attrs %s' % (m['name'], t, gj['materials'][p['material']]['name'],
                                                       sorted(p['attributes'].keys())))
print('TRIS', tris)
for mt in gj['materials']:
    print('MATERIAL', json.dumps(mt)[:400])
print('IMAGES', [(i.get('name'), i.get('mimeType')) for i in gj.get('images', [])])
for s in gj.get('skins', []):
    print('SKIN joints', len(s['joints']))
print('CAMERAS', len(gj.get('cameras', [])), 'LIGHTS', gj.get('extensions', {}).get('KHR_lights_punctual'))


def read_acc(i):
    a = acc[i]
    bv = bvs[a['bufferView']]
    ncomp = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4}[a['type']]
    assert a['componentType'] == 5126, a['componentType']
    off = bv.get('byteOffset', 0) + a.get('byteOffset', 0)
    stride = bv.get('byteStride', 4 * ncomp)
    vals = []
    for k in range(a['count']):
        vals.append(struct.unpack_from('<%df' % ncomp, binary, off + k * stride))
    return vals


LOOPS = {'Idle', 'Walk', 'SleepCurl', 'SitIdle'}
for an in gj.get('animations', []):
    tmin = min(acc[s['input']]['min'][0] for s in an['samplers'])
    tmax = max(acc[s['input']]['max'][0] for s in an['samplers'])
    worst = 0.0
    if an['name'] in LOOPS:
        for s in an['samplers']:
            v = read_acc(s['output'])
            t = read_acc(s['input'])
            if len(v) >= 2 and abs(t[-1][0] - tmax) < 1e-4 and abs(t[0][0] - tmin) < 1e-4:
                a0, a1 = v[0], v[-1]
                if len(a0) == 4:     # quaternion: q and -q are the same rotation
                    d = min(max(abs(x - y) for x, y in zip(a0, a1)), max(abs(x + y) for x, y in zip(a0, a1)))
                else:
                    d = max(abs(x - y) for x, y in zip(a0, a1))
                worst = max(worst, d)
    print('CLIP %-12s %.3f s (t %.3f..%.3f) channels %3d %s' % (
        an['name'], tmax - tmin, tmin, tmax, len(an['channels']),
        ('loop first/last max diff %.2e' % worst) if an['name'] in LOOPS else ''))
print('BONES head/eyes/ears/tail present:', all(any(n.get('name') == b for n in gj['nodes']) for b in
      ('head', 'neck', 'eye.L', 'eye.R', 'pupil.L', 'pupil.R', 'ear.L', 'ear.R', 'tail1', 'tail6', 'chest')))
print('DONE')
