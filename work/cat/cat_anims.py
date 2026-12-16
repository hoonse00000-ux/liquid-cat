# Procedural / key-posed animation definitions for the jelly cat.
# A pose is {bone: {'r': (pitch, roll, yaw) deg about ARMATURE X/Y/Z in the parent's rest frame,
#                   'l': (x, y, z) metres armature space, 's': (sx, sy, sz) armature axes,
#                   'sw': deg sideways sway (tip toward +X) about (bone_dir x X)}}
# plus '_ik': {'fL','fR','bL','bR': 0..1} IK/FK blend for legs (default 1 = IK on paw controls).
# +pitch = nose-down / legs swing back / head nods down / tail swings forward.
# Paw controls: ik_fpaw_L/R, ik_bpaw_L/R (offset from rest, armature space). L = +X.
import math

TAIL = ['tail%d' % i for i in range(1, 7)]
TWO_PI = 2 * math.pi
DEF = {'r': (0, 0, 0), 'l': (0, 0, 0), 's': (1, 1, 1), 'sw': (0,), 'ik': (1,)}


def flat(pose):
    out = {}
    for b, chs in pose.items():
        if b == '_ik':
            for k, v in chs.items():
                out[('_ik', k, 0)] = v
            continue
        for ch, v in chs.items():
            if ch == 'sw':
                v = (v,)
            for i, x in enumerate(v):
                out[(b, ch, i)] = x
    return out


def unflat(fl):
    pose = {}
    for (b, ch, i), x in fl.items():
        if b == '_ik':
            pose.setdefault('_ik', {})[ch] = x
            continue
        d = pose.setdefault(b, {})
        if ch == 'sw':
            d['sw'] = x
        else:
            cur = list(d.get(ch, DEF[ch]))
            cur[i] = x
            d[ch] = tuple(cur)
    return pose


def default(key):
    b, ch, i = key
    if b == '_ik':
        return 0.12 if ch == 'st' else 1.0
    return DEF[ch][i]


def keyed(keys):
    """keys: [(frame, pose)] -> fn(frame) with cubic Hermite (Catmull-Rom tangents, zero at ends)."""
    fls = [(f, flat(p)) for f, p in keys]
    allk = set()
    for _, fl in fls:
        allk |= set(fl)
    frames = [f for f, _ in fls]
    vals = {k: [fl.get(k, default(k)) for _, fl in fls] for k in allk}

    def fn(f):
        if f <= frames[0]:
            j, t = 0, 0.0
        elif f >= frames[-1]:
            j, t = len(frames) - 2, 1.0
        else:
            j = max(i for i in range(len(frames) - 1) if frames[i] <= f)
            t = (f - frames[j]) / (frames[j + 1] - frames[j])
        h = frames[j + 1] - frames[j]
        out = {}
        for k, v in vals.items():
            def tan(i):
                if i == 0 or i == len(frames) - 1:
                    return 0.0
                return (v[i + 1] - v[i - 1]) / (frames[i + 1] - frames[i - 1])
            m0, m1 = tan(j), tan(j + 1)
            t2, t3 = t * t, t * t * t
            out[k] = ((2 * t3 - 3 * t2 + 1) * v[j] + (t3 - 2 * t2 + t) * h * m0
                      + (-2 * t3 + 3 * t2) * v[j + 1] + (t3 - t2) * h * m1)
        return unflat(out)
    return fn


def merge(*poses):
    """add poses channel-wise (r, l, sw add; s multiplies)"""
    out = {}
    for p in poses:
        for b, chs in p.items():
            d = out.setdefault(b, {})
            for ch, v in chs.items():
                if b == '_ik':
                    d[ch] = v
                elif ch == 'sw':
                    d['sw'] = d.get('sw', 0) + v
                elif ch == 's':
                    cur = d.get('s', (1, 1, 1)); d['s'] = tuple(a * c for a, c in zip(cur, v))
                else:
                    cur = d.get(ch, (0, 0, 0)); d[ch] = tuple(a + c for a, c in zip(cur, v))
    return out


def blink(f, f0, dur=6):
    u = (f - f0) / dur
    if 0 <= u <= 1:
        return 1 - 0.9 * math.sin(math.pi * u)
    return 1.0


# ------------------------------------------------------------------ Idle (loop, 60 f = 2 s)
def idle(f):
    w = TWO_PI * f / 60.0
    b = math.sin(w)
    p = {
        'hips': {'l': (0, 0, 0.0018 * b), 's': (1 + 0.012 * b, 1, 1 - 0.008 * b)},
        'spine': {'r': (-1.2 * b, 0, 0)},
        'chest': {'r': (-0.8 * math.sin(w + 0.4), 0, 0)},
        'neck': {'r': (1.0 * math.sin(w + 0.8), 0, 0)},
        'head': {'r': (1.5 * math.sin(w + 1.0), 3.0 * math.sin(w), 2.0 * math.sin(w + 1.5))},
    }
    for i, t in enumerate(TAIL):
        p[t] = {'sw': 9.0 * math.sin(w - 0.55 * i), 'r': (2.5 * math.sin(w - 0.6 * i - 1.0), 0, 0)}
    # ear twitch around frames 18-24 (left), eye blink at 40
    tw = max(0.0, math.sin(math.pi * (f - 18) / 6)) if 18 <= f <= 24 else 0.0
    p['ear_L'] = {'r': (-12 * tw, -10 * tw, 0)}
    p['ear_R'] = {'r': (0, 0, 0)}
    bl = blink(f, 40)
    p['eye_L'] = {'s': (1, 1, bl)}
    p['eye_R'] = {'s': (1, 1, bl)}
    return p


# ------------------------------------------------------------------ gait helpers
def step(ph, S, h, duty, lift_pitch=30):
    ph %= 1.0
    if ph < duty:
        u = ph / duty
        return -S / 2 + S * u, 0.0, 0.0
    u = (ph - duty) / (1 - duty)
    e = 0.5 - 0.5 * math.cos(math.pi * u)
    return S / 2 - S * e, h * math.sin(math.pi * u) ** 0.9, lift_pitch * math.sin(math.pi * u) * (1 - 0.5 * u)


# ------------------------------------------------------------------ Walk (loop, 24 f = 0.8 s)
WALK_S = 0.060
def walk(f):
    ph = f / 24.0
    w = TWO_PI * ph
    p = {}
    for ctl, off, h in (('ik_fpaw_L', 0.0, 0.022), ('ik_bpaw_R', 0.05, 0.020),
                        ('ik_fpaw_R', 0.5, 0.022), ('ik_bpaw_L', 0.55, 0.020)):
        y, z, pt = step(ph + off, WALK_S, h, 0.6)
        p[ctl] = {'l': (0, y, z), 'r': (pt, 0, 0)}
    p['hips'] = {'l': (0, 0, -0.0035 * math.cos(2 * w) - 0.002), 'r': (0, 2.5 * math.sin(w), 2.0 * math.sin(w + 0.3))}
    p['spine'] = {'r': (0, -1.0 * math.sin(w), -1.5 * math.sin(w + 0.3))}
    p['chest'] = {'r': (0, -1.5 * math.sin(w), -1.0 * math.sin(w))}
    p['neck'] = {'r': (1.5 * math.cos(2 * w - 0.6), 0, 0)}
    p['head'] = {'r': (1.5 * math.cos(2 * w - 1.0), -1.5 * math.sin(w), 1.5 * math.sin(w))}
    for i, t in enumerate(TAIL):
        p[t] = {'sw': 10.0 * math.sin(w - 0.6 * i), 'r': (3.0 * math.cos(2 * w - 0.7 * i), 0, 0)}
    for e in ('ear_L', 'ear_R'):
        p[e] = {'r': (4.0 * math.cos(2 * w - 1.4), 0, 0)}
    return p


# ------------------------------------------------------------------ Run (loop, 14 f ~ 0.47 s, bounding)
RUN_S = 0.085
def run(f):
    ph = f / 14.0
    w = TWO_PI * ph
    p = {}
    for ctl, off, h in (('ik_fpaw_L', 0.0, 0.034), ('ik_fpaw_R', 0.07, 0.034),
                        ('ik_bpaw_L', 0.5, 0.030), ('ik_bpaw_R', 0.57, 0.030)):
        y, z, pt = step(ph + off, RUN_S, h, 0.42, lift_pitch=45)
        p[ctl] = {'l': (0, y, z), 'r': (pt, 0, 0)}
    e = math.cos(w)                      # +1 extended, -1 gathered
    hp = 7.0 * math.sin(TWO_PI * (ph + 0.05))
    p['hips'] = {'l': (0, 0, 0.008 * math.cos(2 * TWO_PI * (ph - 0.45)) + 0.001), 'r': (hp, 0, 0),
                 's': (1 - 0.03 * e, 1 + 0.05 * e, 1 - 0.03 * e)}
    p['spine'] = {'r': (-4.0 * e, 0, 0)}
    p['chest'] = {'l': (0, -0.008 * e, 0), 'r': (2.0 * e, 0, 0)}
    p['neck'] = {'r': (-0.4 * hp + 4, 0, 0)}
    p['head'] = {'r': (-0.5 * hp - 2, 0, 0)}
    for i, t in enumerate(TAIL):
        p[t] = {'r': ((-12.0 if i == 0 else 0) + 8.0 * math.sin(w - 0.8 * i), 0, 0), 'sw': 4.0 * math.sin(w - 0.6 * i)}
    for ea in ('ear_L', 'ear_R'):
        p[ea] = {'r': (-18 + 5.0 * math.cos(2 * w - 1.5), 0, 0)}
    return p


# ------------------------------------------------------------------ key poses
def tail_pose(r1, rest_r=0, sw=0, sw_rest=0):
    p = {}
    for i, t in enumerate(TAIL):
        p[t] = {'r': (r1 if i == 0 else rest_r, 0, 0), 'sw': sw if i == 0 else sw_rest}
    return p


IKOFF = {'fL': 0.0, 'fR': 0.0, 'bL': 0.0, 'bR': 0.0}
IKON = {'fL': 1.0, 'fR': 1.0, 'bL': 1.0, 'bR': 1.0}

CROUCH = merge({
    'hips': {'l': (0, 0.006, -0.026), 'r': (3, 0, 0), 's': (1.06, 1.02, 0.92)},
    'neck': {'r': (6, 0, 0)}, 'head': {'r': (6, 0, 0)},
    'ear_L': {'r': (-15, 0, 0)}, 'ear_R': {'r': (-15, 0, 0)},
}, tail_pose(-18, 4))

JUMP = keyed([
    (0, {}),
    (5, CROUCH),
    (8, merge({
        'hips': {'l': (0, 0, 0.035), 'r': (-12, 0, 0), 's': (0.95, 1.06, 1.06)},
        'head': {'r': (-6, 0, 0)},
        'ik_fpaw_L': {'l': (0, -0.012, 0.035), 'r': (25, 0, 0)}, 'ik_fpaw_R': {'l': (0, -0.012, 0.035), 'r': (25, 0, 0)},
        'ik_bpaw_L': {'l': (0, 0.012, 0), 'r': (35, 0, 0)}, 'ik_bpaw_R': {'l': (0, 0.012, 0), 'r': (35, 0, 0)},
        'ear_L': {'r': (-10, 0, 0)}, 'ear_R': {'r': (-10, 0, 0)},
    }, tail_pose(-25, 6))),
    (12, merge({
        'hips': {'l': (0, 0, 0.100), 'r': (-3, 0, 0)},
        'ik_fpaw_L': {'l': (0, 0.0, 0.115), 'r': (40, 0, 0)}, 'ik_fpaw_R': {'l': (0, 0.0, 0.115), 'r': (40, 0, 0)},
        'ik_bpaw_L': {'l': (0, -0.006, 0.108), 'r': (30, 0, 0)}, 'ik_bpaw_R': {'l': (0, -0.006, 0.108), 'r': (30, 0, 0)},
        'ear_L': {'r': (5, 0, 0)}, 'ear_R': {'r': (5, 0, 0)},
    }, tail_pose(5, -4))),
    (16, merge({
        'hips': {'l': (0, 0, 0.055), 'r': (7, 0, 0), 's': (0.97, 1.03, 1.03)},
        'head': {'r': (-4, 0, 0)},
        'ik_fpaw_L': {'l': (0, -0.014, 0.040), 'r': (-10, 0, 0)}, 'ik_fpaw_R': {'l': (0, -0.014, 0.040), 'r': (-10, 0, 0)},
        'ik_bpaw_L': {'l': (0, 0.006, 0.075), 'r': (25, 0, 0)}, 'ik_bpaw_R': {'l': (0, 0.006, 0.075), 'r': (25, 0, 0)},
        'ear_L': {'r': (8, 0, 0)}, 'ear_R': {'r': (8, 0, 0)},
    }, tail_pose(12, 3))),
    (19, merge({
        'hips': {'l': (0, 0, -0.024), 'r': (2, 0, 0), 's': (1.08, 1.03, 0.89)},
        'head': {'r': (7, 0, 0)}, 'neck': {'r': (4, 0, 0)},
        'ear_L': {'r': (-12, 0, 0)}, 'ear_R': {'r': (-12, 0, 0)},
    }, tail_pose(-10, 4))),
    (22, {'hips': {'l': (0, 0, 0.004), 's': (0.98, 0.99, 1.03)}, 'ear_L': {'r': (4, 0, 0)}, 'ear_R': {'r': (4, 0, 0)}}),
    (24, {}),
])

# Dive: crouch, spring, stretch long nose-first, end stretched pointing down (airborne, FK legs)
DIVE_LEGS = lambda fa, fb, pa, pb: {
    'upperarm_L': {'r': (fa, 0, 0)}, 'upperarm_R': {'r': (fa, 0, 0)},
    'forearm_L': {'r': (fb, 0, 0)}, 'forearm_R': {'r': (fb, 0, 0)},
    'thigh_L': {'r': (pa, 0, 0)}, 'thigh_R': {'r': (pa, 0, 0)},
    'shin_L': {'r': (pb, 0, 0)}, 'shin_R': {'r': (pb, 0, 0)},
}
DIVE_STRAIGHT_TAIL = {'tail1': {'r': (-38, 0, 0)}, 'tail2': {'r': (-14, 0, 0)}, 'tail3': {'r': (-6, 0, 0)},
                      'tail4': {'r': (4, 0, 0)}, 'tail5': {'r': (10, 0, 0)}, 'tail6': {'r': (16, 0, 0)}}
DIVE = keyed([
    (0, {}),
    (5, merge(CROUCH, {'hips': {'l': (0, 0.004, -0.006), 'r': (-6, 0, 0)}, 'head': {'r': (-8, 0, 0)},
                       'ear_L': {'r': (-15, 0, 0)}, 'ear_R': {'r': (-15, 0, 0)}})),
    (8, merge({
        'hips': {'l': (0, 0, 0.045), 'r': (-22, 0, 0)},
        'chest': {'l': (0, -0.008, 0)},
        'ik_fpaw_L': {'l': (0, -0.035, 0.065), 'r': (-25, 0, 0)}, 'ik_fpaw_R': {'l': (0, -0.035, 0.065), 'r': (-25, 0, 0)},
        'ik_bpaw_L': {'l': (0, 0.015, 0), 'r': (40, 0, 0)}, 'ik_bpaw_R': {'l': (0, 0.015, 0), 'r': (40, 0, 0)},
        'ear_L': {'r': (-35, 0, 0)}, 'ear_R': {'r': (-35, 0, 0)},
        '_ik': IKON,
    }, tail_pose(-30, 2), DIVE_LEGS(-30, -10, 30, 20))),
    (12, merge({
        'hips': {'l': (0, 0, 0.105), 'r': (12, 0, 0)},
        'chest': {'l': (0, -0.018, 0)}, 'spine': {'l': (0, -0.006, 0)}, 'neck': {'r': (-4, 0, 0)},
        'ear_L': {'r': (-50, 0, 0)}, 'ear_R': {'r': (-50, 0, 0)},
        'ik_fpaw_L': {'l': (0, -0.05, 0.13)}, 'ik_fpaw_R': {'l': (0, -0.05, 0.13)},
        'ik_bpaw_L': {'l': (0, 0.06, 0.12)}, 'ik_bpaw_R': {'l': (0, 0.06, 0.12)},
        'fpaw_L': {'r': (-30, 0, 0)}, 'fpaw_R': {'r': (-30, 0, 0)}, 'bpaw_L': {'r': (60, 0, 0)}, 'bpaw_R': {'r': (60, 0, 0)},
        '_ik': IKOFF,
    }, DIVE_STRAIGHT_TAIL, DIVE_LEGS(-80, -10, 45, 15))),
    (21, merge({
        'hips': {'l': (0, 0, 0.140), 'r': (62, 0, 0)},
        'chest': {'l': (0, -0.020, 0)}, 'spine': {'l': (0, -0.008, 0)}, 'neck': {'r': (-2, 0, 0)}, 'head': {'r': (4, 0, 0)},
        'ear_L': {'r': (-55, 0, 0)}, 'ear_R': {'r': (-55, 0, 0)},
        'ik_fpaw_L': {'l': (0, 0.07, 0.03)}, 'ik_fpaw_R': {'l': (0, 0.07, 0.03)},
        'ik_bpaw_L': {'l': (0, 0.03, 0.28)}, 'ik_bpaw_R': {'l': (0, 0.03, 0.28)},
        'fpaw_L': {'r': (-35, 0, 0)}, 'fpaw_R': {'r': (-35, 0, 0)}, 'bpaw_L': {'r': (65, 0, 0)}, 'bpaw_R': {'r': (65, 0, 0)},
        '_ik': IKOFF,
    }, DIVE_STRAIGHT_TAIL, DIVE_LEGS(-85, -5, 48, 10))),
])

SIT = merge({
    # upright sit: rear rotated up-right onto the floor, chest raised, front legs straight (IK stretch)
    'hips': {'l': (0, 0.010, -0.008), 'r': (-55, 0, 0), 's': (1.05, 0.94, 0.94)},
    'spine': {'r': (30, 0, 0)},
    'chest': {'r': (15, 0, 0)},
    'neck': {'r': (4, 0, 0)},
    'head': {'r': (6, 3, 0)},
    'ik_fpaw_L': {'l': (0.003, 0.021, 0)}, 'ik_fpaw_R': {'l': (-0.003, 0.021, 0)},
    'ik_bpaw_L': {'l': (0.016, -0.066, 0)}, 'ik_bpaw_R': {'l': (-0.016, -0.066, 0)},
    'tail1': {'r': (-27, 0, 0), 'sw': 15}, 'tail2': {'r': (-20, 0, 0), 'sw': 40}, 'tail3': {'r': (-12, 0, 0), 'sw': 40},
    'tail4': {'r': (10, 0, 0), 'sw': 30}, 'tail5': {'r': (20, 0, 0), 'sw': 15}, 'tail6': {'r': (20, 0, 0)},
    '_ik': {'st': 1.0},
})
LOOKUP = merge(SIT, {
    'neck': {'r': (-12, 0, 0)}, 'head': {'r': (-26, 4, 0)},
    'ear_L': {'r': (-14, 0, 0)}, 'ear_R': {'r': (-14, 0, 0)},
    'tail1': {'sw': -10}, 'tail2': {'r': (6, 0, 0)},
})
LIE = merge({
    'hips': {'l': (0, 0.0, -0.040), 's': (1.12, 1.06, 0.76)},
    'neck': {'r': (14, 0, 0)},
    'head': {'l': (0, -0.004, -0.010), 'r': (-4, 0, 0), 's': (0.95, 1.0, 1.12)},
    'ik_fpaw_L': {'l': (0.030, -0.032, 0)}, 'ik_fpaw_R': {'l': (-0.030, -0.032, 0)},
    'ik_bpaw_L': {'l': (0.032, 0.030, 0)}, 'ik_bpaw_R': {'l': (-0.032, 0.030, 0)},
    'ear_L': {'r': (-6, 0, 0)}, 'ear_R': {'r': (-6, 0, 0)},
    'tail1': {'r': (-6, 0, 0)}, 'tail2': {'r': (4, 0, 0)},
})
STRETCH = merge({
    'hips': {'l': (0, 0.008, 0.010), 'r': (16, 0, 0)},
    'spine': {'r': (14, 0, 0)},
    'chest': {'r': (6, 0, 0), 'l': (0, -0.008, 0)},
    'neck': {'r': (-22, 0, 0)},
    'head': {'r': (-18, 0, 0)},
    'ik_fpaw_L': {'l': (0, -0.045, 0)}, 'ik_fpaw_R': {'l': (0, -0.045, 0)},
    'ik_bpaw_L': {'l': (0, 0.006, 0)}, 'ik_bpaw_R': {'l': (0, 0.006, 0)},
    'ear_L': {'r': (-12, 0, 0)}, 'ear_R': {'r': (-12, 0, 0)},
    'tail1': {'r': (12, 0, 0)}, 'tail2': {'r': (-6, 0, 0)},
})
CURL = merge({
    'hips': {'l': (0, 0.0, -0.040), 's': (1.13, 1.04, 0.72)},
    'spine': {'r': (0, 0, 5)},
    'chest': {'r': (2, 0, 5)},
    'neck': {'r': (6, 0, 6)},
    'head': {'l': (0, 0.004, -0.012), 'r': (2, -4, 10), 's': (0.97, 0.97, 1.12)},
    'eye_L': {'s': (1, 1, 0.12)}, 'eye_R': {'s': (1, 1, 0.12)},
    'ear_L': {'r': (-26, 0, 0)}, 'ear_R': {'r': (-26, 0, 0)},
    'ik_fpaw_L': {'l': (0.010, -0.004, 0)}, 'ik_fpaw_R': {'l': (-0.010, -0.004, 0)},
    'ik_bpaw_L': {'l': (0.014, -0.006, 0)}, 'ik_bpaw_R': {'l': (-0.014, -0.006, 0)},
    'tail1': {'r': (-70, 0, 0), 'sw': 20}, 'tail2': {'r': (-15, 0, 0), 'sw': 30}, 'tail3': {'r': (-5, 0, 0), 'sw': 30},
    'tail4': {'sw': 30}, 'tail5': {'sw': 25}, 'tail6': {'sw': 15},
})


def hold(target, n, settle=True):
    """ease from Idle into a held pose with a little squash anticipation and overshoot."""
    i0 = idle(0)
    mid = {}
    keys = [(0, i0)]
    # anticipation: small squash
    keys.append((int(n * 0.18), merge(i0, {'hips': {'l': (0, 0, -0.006), 's': (1.03, 1.0, 0.96)}})))
    # overshoot = target + 12% of (target - idle) on rotations
    over = {}
    for b, chs in target.items():
        if b == '_ik':
            continue
        d = {}
        for ch, v in chs.items():
            if ch == 'r':
                d['r'] = tuple(x * 0.12 for x in v)
            elif ch == 'sw':
                d['sw'] = v * 0.12
        if d:
            over[b] = d
    keys.append((int(n * 0.62), merge(target, over)))
    keys.append((n, target))
    return keyed(keys)


SHRINK = keyed([
    (0, {}),
    (4, {'hips': {'l': (0, 0, 0.022), 's': (0.90, 0.92, 1.16)}, 'head': {'r': (-6, 0, 0)},
         'ear_L': {'r': (0, -12, 0)}, 'ear_R': {'r': (0, 12, 0)},
         'eye_L': {'s': (1.15, 1, 1.15)}, 'eye_R': {'s': (1.15, 1, 1.15)},
         'tail1': {'r': (-6, 0, 0)}, 'tail2': {'r': (-8, 0, 0)}, 'tail3': {'r': (-8, 0, 0)}}),
    (9, {'hips': {'l': (0, 0, -0.024), 's': (1.20, 1.12, 0.74)}, 'head': {'r': (8, 0, 0), 's': (1.05, 1, 0.95)},
         'ear_L': {'r': (-30, 0, 0)}, 'ear_R': {'r': (-30, 0, 0)},
         'eye_L': {'s': (1.1, 1, 0.9)}, 'eye_R': {'s': (1.1, 1, 0.9)}}),
    (13, {'hips': {'l': (0, 0, 0.010), 's': (0.92, 0.95, 1.10)}, 'head': {'r': (-4, 0, 0)},
          'ear_L': {'r': (-10, 0, 0)}, 'ear_R': {'r': (-10, 0, 0)}}),
    (17, {'hips': {'l': (0, 0, -0.008), 's': (1.08, 1.04, 0.90)}, 'head': {'r': (3, 0, 0)},
          'ear_L': {'r': (-16, 0, 0)}, 'ear_R': {'r': (-16, 0, 0)}}),
    (22, {'hips': {'l': (0, 0, 0.003), 's': (0.97, 0.98, 1.04)}, 'ear_L': {'r': (-12, 0, 0)}, 'ear_R': {'r': (-12, 0, 0)}}),
    (30, {'ear_L': {'r': (-10, 0, 0)}, 'ear_R': {'r': (-10, 0, 0)}}),
])

ACTIONS = {
    'Idle': (idle, 0, 60),
    'Walk': (walk, 0, 24),
    'Run': (run, 0, 14),
    'Jump': (JUMP, 0, 24),
    'Dive': (DIVE, 0, 21),
    'Sit': (hold(SIT, 36), 0, 36),
    'LieDown': (hold(LIE, 36), 0, 36),
    'Stretch': (hold(STRETCH, 40), 0, 40),
    'LookUp': (hold(LOOKUP, 36), 0, 36),
    'CurledUp': (hold(CURL, 45), 0, 45),
    'Shrink': (SHRINK, 0, 30),
}
# key pose frame shown in previews
PREVIEW = {'Idle': 0, 'Walk': 4, 'Run': 2, 'Jump': 12, 'Dive': 21, 'Sit': 36, 'LieDown': 36,
           'Stretch': 40, 'LookUp': 36, 'CurledUp': 45, 'Shrink': 9}
