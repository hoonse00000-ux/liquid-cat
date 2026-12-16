# exploration: sit geometry (shoulder height vs pelvis tilt / flexion / scapula)
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_pose import *

HIP = Vector((-0.155, 0, 0.178))
P0 = new_pose()
co0 = None
res = []
for th in (-45, -55, -65, -75):
    for flex in ((10, 8, 4), (16, 12, 6), (22, 16, 8)):
        for sc in (0, 30, 60):
            P = copy_pose(P0)
            P['rot']['spine1'] = E(flex[0]); P['rot']['spine2'] = E(flex[1]); P['rot']['spine3'] = E(flex[2])
            for s in ('L', 'R'):
                P['rot']['scapula.' + s] = E(sc)
            place_body(P, E(th), HIP, Vector((-0.10, 0, 0.055)))
            apply_pose(P)
            S = head_of('upperarm.L'); Wt = head_of('scapula.L'); N = head_of('neck')
            co = body_points()
            back = co[co[:, 0] < -0.08]
            chest = th + sum(flex)
            res.append((th, flex, sc, round(S.x, 3), round(S.z, 3), round(Wt.z, 3), round(N.z, 3), round(float(back[:, 2].min()), 3), chest))
for r in res:
    print('EXP th %d flex %s sc %d | shoulder x %.3f z %.3f | withers z %.3f | neck z %.3f | rump minz %.3f | chest %d' % r)
