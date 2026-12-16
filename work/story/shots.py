# Story shot configuration (Blender coordinates, metres; floor z=0, back wall +Y, sun enters through the back window).
import math

GLOBAL = dict(view='AgX', look='AgX - Punchy', exposure=-0.55, sun=(24, 158, 26), world=0.18, BounceFill=12, FillCeiling=3,
              sat=1.12, glare='BLOOM', glare_threshold=1.2, glare_strength=0.06, glare_size=0.6, vignette=0.22)

# sun travel direction (from the back window toward the front-left); reversed = toward the sun
SUN_EL, SUN_AZ = math.radians(24), math.radians(158)
TO_SUN = (math.sin(SUN_AZ) * math.cos(SUN_EL), -math.cos(SUN_AZ) * math.cos(SUN_EL), math.sin(SUN_EL))

C = (-1.72, -0.42)          # where the cat sleeps / sits (front gingham rug, in the sun patch)
M2 = (-1.66, 1.55)          # mouse peeking out from under the left counter (toe-kick)
F = (0.91, -0.42)           # cat -> mouse direction for the confrontation
N = (-0.42, -0.91)          # perpendicular to F, toward the front of the room (camera side, sun behind)
M4 = (C[0] + 0.55 * F[0], C[1] + 0.55 * F[1])


def p2(*terms):
    """sum of (scale, vec2) terms -> vec2"""
    x = sum(s * v[0] for s, v in terms); y = sum(s * v[1] for s, v in terms)
    return (x, y)


def p3(xy, z):
    return (xy[0], xy[1], z)


def sun_spot(target, dist, energy, spot=22, blend=0.35):
    """a 'sunbeam' spot that comes from exactly the sun direction"""
    pos = (target[0] + dist * TO_SUN[0], target[1] + dist * TO_SUN[1], target[2] + dist * TO_SUN[2])
    return dict(type='SPOT', pos=pos, target=target, energy=energy, color=(1.0, 0.55, 0.22), spot=spot, blend=blend, radius=0.01)


# ---- shot 2 camera ----
CAM2 = (-1.56, 1.76, 0.03)
# ---- shot 4 camera (perpendicular to the cat-mouse line, looking toward the sun) ----
P4 = p2((1, C), (0.275, F))
CAM4 = p2((1, P4), (0.45, N), (0.25, F))
AIM4 = p2((1, P4), (-0.6, N), (-0.21, F))
# ---- shot 5: camera on the front side looking back toward the kitchen; mouse in the foreground ----
_d = (F[0] + 1.2 * N[0], F[1] + 1.2 * N[1]); _l = math.hypot(*_d); D5 = (_d[0] / _l, _d[1] / _l)
L5 = (D5[1], -D5[0])                                 # lateral (screen-right when looking along -D5)
M5 = p2((1, C), (0.45, D5), (-0.07, L5))
CAM5 = p2((1, C), (0.78, D5))
# ---- shot 6: mouse looms close to the camera, tiny cat further away in the lower-left ----
M6 = p2((1, C), (0.17, F))
_a = math.radians(82); _r6 = 0.095
CAM6 = p2((1, M6), (_r6 * math.cos(_a), F), (_r6 * math.sin(_a), N))
_toCat = (-F[0], -F[1]); _toCam = ((CAM6[0] - M6[0]) / _r6, (CAM6[1] - M6[1]) / _r6)
MFACE6 = (M6[0] + _toCat[0] + _toCam[0], M6[1] + _toCat[1] + _toCam[1])   # mouse faces between cat and camera
AIM6 = p2((0.65, M6), (0.35, C))

SHOTS = {
    'top': dict(
        cat=dict(action='CurledUp', frame=45, pos=C, rot=60),
        mouse=dict(action='Sniff', frame=20, pos=M2, face_to=(-1.2, 1.0)),
        cam=dict(pos=(-1.3, 0.2, 2.5), target=(-1.3, 0.2, 0.0), lens=50, ortho=2.6),
    ),
    '1': dict(
        cat=dict(action='CurledUp', frame=45, pos=C, rot=60),
        mouse=None,
        cam=dict(pos=(-1.2, -1.35, 0.24), target=(-1.75, 0.9, 0.30), lens=28, fstop=2.8,
                 focus=(C[0], C[1], 0.08)),
    ),
    '1b': dict(
        cat=dict(action='CurledUp', frame=45, pos=C, rot=150),
        mouse=None,
        cam=dict(pos=(-1.15, -1.45, 0.14), target=(-1.8, 1.0, 0.36), lens=28, fstop=2.8,
                 focus=(C[0], C[1], 0.08)),
    ),
    '2': dict(
        cat=dict(action='CurledUp', frame=45, pos=C, rot=60),
        mouse=dict(action='Sniff', frame=20, pos=M2, face_to=(M2[0] + 0.6, M2[1] + 0.8)),
        cam=dict(pos=CAM2, target=(CAM2[0] - 0.225, CAM2[1] - 0.974, 0.07), lens=24, fstop=3.2,
                 focus=(M2[0], M2[1], 0.03)),
        lights=[sun_spot((M2[0] + 0.02, M2[1], 0.02), 0.6, 60)],
    ),
    '3': dict(
        cat=dict(action='Sit', frame=36, pos=C, face_to=M4),
        mouse=None,
        cam=dict(pos=(C[0] + 0.8 * 0.345, C[1] - 0.8 * 0.94, 0.12), target=(C[0] + 0.12 * 0.94, C[1] + 0.12 * 0.345, 0.16),
                 lens=35, fstop=2.2, focus=(C[0], C[1], 0.2)),
        lights=[dict(pos=p3(p2((1, C), (0.5, N), (0.3, F)), 0.25), target=(C[0], C[1], 0.2), energy=1.5, size=0.4, color=(1.0, 0.7, 0.45))],
    ),
    '4': dict(
        cat=dict(action='Sit', frame=36, pos=C, face_to=M4),
        mouse=dict(action='Idle', frame=10, pos=M4, face_to=C),
        cam=dict(pos=p3(CAM4, 0.03), target=p3(AIM4, 0.19), lens=18, fstop=2.8,
                 focus=p3(P4, 0.08)),
        lights=[dict(pos=p3(p2((1, P4), (-0.6, N)), 0.35), target=p3(P4, 0.1), energy=10, size=0.4, color=(1.0, 0.6, 0.3))],
    ),
    '5': dict(
        cat=dict(action='Shrink', frame=15, pos=C, face_to=CAM5, scale=0.5),
        mouse=dict(action='Idle', frame=30, pos=M5, face_to=C),
        cam=dict(pos=p3(CAM5, 0.06), target=p3(p2((1, C), (0.06, L5)), 0.11), lens=32, fstop=4.0, focus=(C[0], C[1], 0.07)),
        fx=dict(center=C, scale=0.16, minor=0.0011, rings=[(0.3, 0.95, 0, 8, -4), (0.75, 0.85, 1, -6, 7), (1.2, 0.55, 0, 5, 3)],
                ripples=[(0.95, 0), (1.35, 1), (1.8, 0)], ripple_minor=0.0009, ripple_z=0.0115, sparks=60, spark_rmin=1.1, spark_rmax=2.8,
                spark_size=0.7, gold_strength=9, violet_strength=10, glow=3.0),
        global_=None,
    ),
    '6': dict(
        cat=dict(action='LookUp', frame=36, pos=C, face_to=M6, scale=0.15),
        mouse=dict(action='Lunge', frame=7, pos=M6, face_to=MFACE6),
        cam=dict(pos=p3(CAM6, 0.02), target=p3(AIM6, 0.05), lens=14, fstop=6.3,
                 focus=p3(p2((1, M6), (0.045 / math.hypot(MFACE6[0] - M6[0], MFACE6[1] - M6[1]), (MFACE6[0] - M6[0], MFACE6[1] - M6[1]))), 0.045)),
    ),
}
# per-shot global overrides
SHOTS['5']['global'] = dict(glare_strength=0.25, glare_threshold=0.9)
for k in SHOTS:
    SHOTS[k].pop('global_', None)
