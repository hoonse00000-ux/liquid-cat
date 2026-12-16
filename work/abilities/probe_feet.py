# Footfall phases: for each locomotion action, sample the paw bones' world height per frame and report
# the phase (0..1) where each paw touches down (height minimum after descending).
# Usage: blender -b assets/cat.blend --factory-startup --python-exit-code 1 -P work/abilities/probe_feet.py -- RigName bone1,bone2,... Action1,Action2
import bpy, sys
args = sys.argv[sys.argv.index('--') + 1:]
rig = bpy.data.objects[args[0]]
bones = args[1].split(',')
acts = args[2].split(',')
sc = bpy.context.scene
if rig.animation_data is None:
    rig.animation_data_create()
for an in acts:
    act = bpy.data.actions.get(an)
    if act is None:
        print('NOACT', an, [a.name for a in bpy.data.actions]); continue
    rig.animation_data.action = act
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    n = f1 - f0
    H = {b: [] for b in bones}
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        for b in bones:
            pb = rig.pose.bones[b]
            H[b].append((rig.matrix_world @ pb.head).z)
    print('ACTION', an, 'frames', f0, f1)
    for b in bones:
        h = H[b][:-1]  # loop: last == first
        lo = min(h); hi = max(h)
        thr = lo + (hi - lo) * 0.15
        # touchdown = first frame where height enters the low band after being above it
        downs = []
        for i in range(len(h)):
            p = h[i - 1]
            if h[i] <= thr and p > thr:
                downs.append(round(i / len(h), 3))
        print('  ', b, 'lo %.4f hi %.4f' % (lo, hi), 'touch', downs, ' '.join('%.3f' % v for v in h))
