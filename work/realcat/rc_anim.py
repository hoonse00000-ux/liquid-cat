# Stage 2: author the 9 clips on the stage model, then turn the asset to face -Y at real size
# and save assets/realcat.blend.
# usage: blender -b work/realcat/stage_model.blend --factory-startup --python-exit-code 1 -P rc_anim.py -- [nosave]
import bpy, math, os, sys
import numpy as np
from mathutils import Vector, Matrix, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rc_common import *
from rc_pose import *

argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
SCALE = 1.05            # final uniform scale (cat_build cat -> ~0.245 m shoulder, ~0.48 m nose-rump)
FPS = 30
sin, cos, pi = math.sin, math.cos, math.pi
TAU = 2 * pi
HIP = Vector((-0.155, 0, 0.178))      # hip joint (rest, centre line)
SHO = Vector((0.12, 0, 0.175))        # shoulder joint (rest, centre line)
scn = bpy.context.scene
scn.render.fps = FPS


def lift_arc(P, f, h, s):
    """raise foot f's paw+joint by a sine arc during a step with progress s (0..1)"""
    if 0.0 < s < 1.0:
        dz = h * sin(pi * s)
        P['feet'][f][0].z += dz
        P['feet'][f][2].z += dz


def leg_targets_front(P, s, paw, th_deg, paw_q=None):
    th = D(th_deg)
    wr = paw + L_CARP * Vector((-sin(th), 0, cos(th)))
    P['feet']['fpaw.' + s] = [paw, paw_q or Quaternion(), wr]


def leg_targets_hind(P, s, paw, th_deg, paw_q=None):
    th = D(th_deg)
    hk = paw + L_META * Vector((-sin(th), 0, cos(th)))
    P['feet']['hpaw.' + s] = [paw, paw_q or Quaternion(), hk]


def floor_tail(P, c, r, turn, z=0.013, lead=1.0):
    """lay the tail on the floor along a circle (centre c, radius r), turning +1 (ccw) / -1 (cw)"""
    apply_pose(P)
    p = head_of('tail1')
    ang = math.atan2(p.y - c[1], p.x - c[0])
    dirs = []
    for i, b in enumerate(TAILS):
        Lb = (RESTT[b] - RESTH[b]).length
        ang += turn * Lb / r * (lead if i == 0 else 1.0)
        tgt = Vector((c[0] + r * cos(ang), c[1] + r * sin(ang), z))
        d = (tgt - p).normalized()
        p = p + d * Lb
        dirs.append(d)
    set_tail_dirs(P, dirs)


def floor_tail_to(P, target, bulge, z=0.016, z_end=None):
    """lay the tail along a floor-level quadratic curve from below the tail root (leaving along the tail's
    natural backward direction) to `target`"""
    apply_pose(P)
    base = head_of('tail1')
    t0 = world_delta(P, 'spine1') @ bone_dir_rest('tail1')
    t0.z = 0
    t0.normalize()
    p0 = Vector((base.x, base.y, z))
    z_end = z if z_end is None else z_end
    p2 = Vector((target[0], target[1], z_end))
    p1 = p0 + t0 * bulge
    pts = [p0 * ((1 - u) ** 2) + p1 * (2 * (1 - u) * u) + p2 * (u * u) for u in (i / 399.0 for i in range(400))]
    acc = [0.0]
    for a, b in zip(pts, pts[1:]):
        acc.append(acc[-1] + (b - a).length)
    p = base.copy()
    dirs = []
    s_goal = 0.0
    for b in TAILS:
        Lb = (RESTT[b] - RESTH[b]).length
        s_goal += Lb
        if s_goal <= acc[-1]:
            k = int(np.searchsorted(acc, s_goal))
            tgt = pts[min(k, len(pts) - 1)]
        else:
            tang = (pts[-1] - pts[-2]).normalized()
            tgt = pts[-1] + tang * (s_goal - acc[-1])
        d = (tgt - p).normalized()
        p = p + d * Lb
        dirs.append(d)
    set_tail_dirs(P, dirs)
    return acc[-1]


# =============================================================================== key poses
def pose_stand():
    P = new_pose()
    P['rot']['neck'] = E(4)
    P['rot']['head'] = E(-3)
    for b, a in zip(TAILS, (-40, -14, 4, 14, 18, 14)):
        P['rot'][b] = E(a)
    return P


STAND = pose_stand()


def pose_sit():
    """upright sit: pelvis steeply tilted (rump on the floor), lumbar flexion, scapulae hanging so the
    shoulder joints sit right above the straight fore legs, neck up, head level, tail round the paws"""
    P = pose_stand()
    P['rot']['spine1'] = E(10)
    P['rot']['spine2'] = E(9)
    P['rot']['spine3'] = E(5)
    for s, sg in SIDES:
        P['rot']['scapula.' + s] = E(36)
    P['rot']['neck'] = E(2)
    hip_t = Vector((-0.100, 0, 0.056))
    th = -58.0
    for it in range(4):
        lo, hi = -85.0, -30.0          # pelvis pitch search: shoulder joint at SHO_Z
        for _ in range(18):
            th = (lo + hi) / 2
            place_body(P, E(th), HIP, hip_t)
            apply_pose(P)
            sz = (head_of('upperarm.L').z + head_of('upperarm.R').z) / 2
            if sz > 0.181:
                lo = th
            else:
                hi = th
        co = body_points()
        rz = float(co[RUMP_MASK, 2].min())
        hip_t.z += (-0.003 - rz)
    print('SIT pelvis pitch %.1f  hip z %.3f  rump minz %.4f' % (th, hip_t.z, rz))
    set_world(P, 'head', E(6))
    apply_pose(P)
    for s, sg in SIDES:
        S = head_of('upperarm.' + s)
        H = head_of('thigh.' + s)
        leg_targets_front(P, s, Vector((S.x + 0.012, 0.030 * sg, 0.012)), 8)
        P['poles']['pole_elbow.' + s] = Vector((S.x - 0.25, 0.034 * sg, S.z - 0.02))
        hk = Vector((H.x - 0.030, 0.048 * sg, 0.020))
        paw = Vector((hk.x + math.sqrt(L_META ** 2 - 0.008 ** 2), 0.052 * sg, 0.012))
        P['feet']['hpaw.' + s] = [paw, Quaternion(), hk]
        P['poles']['pole_knee.' + s] = Vector((H.x + 0.30, 0.10 * sg, H.z + 0.06))
    apply_pose(P)
    hc = (head_of('thigh.L') + head_of('thigh.R')) / 2
    floor_tail(P, (hc.x + 0.035, 0.0), 0.088, +1)
    return P


def pose_alert(base):
    P = copy_pose(base)
    P['rot']['neck'] = E(20)
    set_world(P, 'head', E(14))
    P['rot']['ear.L'] = E(16, -14, 10)
    P['rot']['ear.R'] = E(16, 14, -10)
    for s in ('L', 'R'):
        P['scale']['eye.' + s] = Vector((1.0, 1.0, 1.10))
        P['scale']['pupil.' + s] = Vector((1.9, 1.0, 1.04))
    P['spine_off'] = Vector((0.004, 0, 0.0))
    return P


def pose_startle(base):
    P = copy_pose(base)
    hip_w = root_mat(P) @ HIP
    place_body(P, E(-8) @ P['root_rot'], HIP, hip_w + Vector((-0.012, 0, 0.0)))
    P['spine_off'] = Vector((-0.004, 0, -0.006))
    P['rot']['spine3'] = P['rot']['spine3'] @ E(8)
    P['rot']['neck'] = E(-14)
    set_world(P, 'head', E(22))
    P['rot']['ear.L'] = E(-58, 42, -38)
    P['rot']['ear.R'] = E(-58, -42, 38)
    for s in ('L', 'R'):
        P['scale']['eye.' + s] = Vector((1.0, 1.0, 1.16))
        P['scale']['pupil.' + s] = Vector((2.7, 1.0, 1.06))
    apply_pose(P)
    # right fore paw lifts defensively
    S = head_of('upperarm.R')
    paw = Vector((S.x + 0.035, -0.030, 0.060))
    q = Quaternion((0, 1, 0), D(55))
    P['feet']['fpaw.R'] = [paw, q, paw + L_CARP * Vector((-sin(D(-35)), 0, cos(D(-35))))]
    apply_pose(P)
    hc = (head_of('thigh.L') + head_of('thigh.R')) / 2
    floor_tail(P, (hc.x + 0.02, 0.0), 0.080, +1)
    return P


def pose_crouch():
    P = pose_stand()
    place_body(P, E(-6), HIP, HIP + Vector((0.0, 0, -0.062)))
    P['rot']['spine2'] = E(-4)
    P['rot']['neck'] = E(-12)
    set_world(P, 'head', E(-16))
    for s, sg in SIDES:
        f, h = 'fpaw.' + s, 'hpaw.' + s
        leg_targets_front(P, s, P['feet'][f][0].copy(), 34)
        leg_targets_hind(P, s, P['feet'][h][0].copy(), 62)
    P['rot']['ear.L'] = E(12, -12, 6)
    P['rot']['ear.R'] = E(12, 12, -6)
    for b, a in zip(TAILS, (-14, -2, 2, 5, 8, 10)):
        P['rot'][b] = E(a)
    for s in ('L', 'R'):
        P['scale']['pupil.' + s] = Vector((2.0, 1.0, 1.04))
    return P


def pose_takeoff():
    P = pose_stand()
    place_body(P, E(-26), HIP, Vector((-0.150, 0, 0.215)))
    P['rot']['spine2'] = E(-6)
    P['rot']['spine3'] = E(-4)
    P['rot']['neck'] = E(4)
    set_world(P, 'head', E(-12))
    apply_pose(P)
    for s, sg in SIDES:
        S = head_of('upperarm.' + s)
        paw = S + Vector((0.075, 0.0, -0.075))
        paw.y = 0.032 * sg
        q = Quaternion((0, 1, 0), D(40))
        P['feet']['fpaw.' + s] = [paw, q, paw + L_CARP * Vector((-0.90, 0, 0.44)).normalized()]
        hp = Vector((-0.182, 0.036 * sg, 0.014))
        q = Quaternion((0, 1, 0), D(55))
        P['feet']['hpaw.' + s] = [hp, q, hp + L_META * Vector((-sin(D(14)), 0, cos(D(14))))]
    for b, a in zip(TAILS, (10, -4, -6, -4, 2, 6)):
        P['rot'][b] = E(a)
    P['rot']['ear.L'] = E(10, -10, 6)
    P['rot']['ear.R'] = E(10, 10, -6)
    for s in ('L', 'R'):
        P['scale']['pupil.' + s] = Vector((2.0, 1.0, 1.04))
    return P


def pose_tuck():
    P = pose_stand()
    place_body(P, E(-10), HIP, Vector((-0.150, 0, 0.190)))
    P['rot']['spine1'] = E(6)
    P['rot']['spine2'] = E(6)
    P['rot']['neck'] = E(2)
    set_world(P, 'head', E(6))
    apply_pose(P)
    for s, sg in SIDES:
        S = head_of('upperarm.' + s)
        paw = S + Vector((0.040, 0, -0.075))
        paw.y = 0.030 * sg
        q = Quaternion((0, 1, 0), D(70))
        P['feet']['fpaw.' + s] = [paw, q, paw + L_CARP * Vector((-0.2, 0, 1.0)).normalized()]
        H = head_of('thigh.' + s)
        hp = H + Vector((0.078, 0, -0.092))
        hp.y = 0.040 * sg
        q = Quaternion((0, 1, 0), D(20))
        P['feet']['hpaw.' + s] = [hp, q, hp + L_META * Vector((-0.92, 0, 0.40)).normalized()]
        P['poles']['pole_knee.' + s] = H + Vector((0.30, 0.03 * sg, 0.0))
    for b, a in zip(TAILS, (14, -8, -6, -2, 4, 8)):
        P['rot'][b] = E(a)
    P['rot']['ear.L'] = E(6, -8, 4)
    P['rot']['ear.R'] = E(6, 8, -4)
    for s in ('L', 'R'):
        P['scale']['pupil.' + s] = Vector((1.8, 1.0, 1.04))
    return P


def pose_sphinx():
    """lying on the belly, fore paws forward, hind legs folded under, head up"""
    P = pose_stand()
    place_body(P, E(-2), HIP, HIP + Vector((0.0, 0, -0.112)))
    P['rot']['neck'] = E(-14)
    set_world(P, 'head', E(4))
    apply_pose(P)
    for s, sg in SIDES:
        S = head_of('upperarm.' + s)
        H = head_of('thigh.' + s)
        paw = Vector((S.x + 0.105, 0.034 * sg, 0.010))
        P['feet']['fpaw.' + s] = [paw, Quaternion(), Vector((paw.x - L_CARP * 0.97, 0.034 * sg, 0.016))]
        P['poles']['pole_elbow.' + s] = Vector((S.x - 0.25, 0.05 * sg, S.z + 0.05))
        hk = Vector((H.x - 0.045, 0.062 * sg, 0.016))
        P['feet']['hpaw.' + s] = [Vector((hk.x + L_META * 0.99, 0.066 * sg, 0.010)), Quaternion(), hk]
        P['poles']['pole_knee.' + s] = Vector((H.x + 0.30, 0.13 * sg, H.z + 0.04))
    floor_tail(P, (HIP.x + 0.04, 0.0), 0.10, +1, lead=0.6)
    return P


def circumcenter(a, b, c):
    ax, ay, bx, by, cx, cy = a.x, a.y, b.x, b.y, c.x, c.y
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return Vector((ux, uy, 0))


SLEEP_RHO = 68.0
SLEEP_CURL = (40, 46, 44)


def pose_sleep():
    """curled-up ring: lying half on its right side, spine curled (left + ventral), head resting at the
    end of the curl near the hind paws, legs tucked inside, tail wrapped round to the nose, eyes closed"""
    P = pose_stand()
    rho = SLEEP_RHO
    ax = Vector((0, sin(D(rho)), cos(D(rho))))           # local axis whose rotation bends left+ventral
    Q = lambda a: Quaternion(ax, D(a))
    P['rot']['spine1'] = Q(SLEEP_CURL[0])
    P['rot']['spine2'] = Q(SLEEP_CURL[1])
    P['rot']['spine3'] = Q(SLEEP_CURL[2])
    P['rot']['neck'] = Q(42) @ E(44)
    place_body(P, E(0, 0, rho), Vector((-0.03, 0, 0.175)), Vector((0, 0, 0.06)))
    apply_pose(P)
    # head: continue the curl, nose a little down, resting on its cheek
    nd = tail_of('neck') - head_of('neck')
    yaw = math.atan2(nd.y, nd.x) + D(34)
    set_world(P, 'head', Quaternion((0, 0, 1), yaw) @ E(14, 0, -22))
    P['rot']['ear.L'] = E(-14, 16, -14)
    P['rot']['ear.R'] = E(-14, -16, 14)
    for s in ('L', 'R'):
        P['scale']['eye.' + s] = Vector((1.0, 1.0, 0.08))
        P['loc']['eye.' + s] = Vector((0, -0.0035, 0))
        P['scale']['pupil.' + s] = Vector((0.7, 1.0, 1.0))
    apply_pose(P)
    W3 = world_delta(P, 'spine3')
    W1 = world_delta(P, 'spine1')
    for s, sg in SIDES:
        S = head_of('upperarm.' + s)
        H = head_of('thigh.' + s)
        # fore legs folded forward along the curl, paws tucked under the chin
        wr = S + W3 @ Vector((0.045, 0.012 * sg, -0.066))
        paw = wr + W3 @ Vector((0.004, 0.0, -0.024))
        P['feet']['fpaw.' + s] = [paw, W3 @ E(95), wr]
        P['poles']['pole_elbow.' + s] = S + W3 @ Vector((-0.25, 0.02 * sg, -0.04))
        # hind legs drawn forward (hips flexed) and folded
        hk = H + W1 @ Vector((-0.004, 0.010 * sg, -0.060))
        hp = hk + W1 @ Vector((L_META * 0.92, 0.0, -0.022))
        P['feet']['hpaw.' + s] = [hp, W1 @ E(4), hk]
        P['poles']['pole_knee.' + s] = H + W1 @ Vector((0.30, 0.04 * sg, -0.06))
    apply_pose(P)
    # tail closes the ring: from the rump round the far side of the hind paws to the nose
    hip = (head_of('thigh.L') + head_of('thigh.R')) / 2
    sho = (head_of('upperarm.L') + head_of('upperarm.R')) / 2
    hd = head_of('head')
    c = circumcenter(hip, sho, hd)
    base = head_of('tail1')
    r = math.hypot(base.x - c.x, base.y - c.y)
    a_b = math.atan2(base.y - c.y, base.x - c.x)
    a_s = math.atan2(sho.y - c.y, sho.x - c.x)
    ccw = ((a_s - a_b) % (2 * pi)) < pi                  # body runs ccw from rump to shoulders
    hf = (tail_of('head') - head_of('head'))
    hf.z = 0
    nose = tail_of('head') + hf.normalized() * 0.03
    # aim just outside the nose (away from the ring centre) so the tip lies across the front of the face
    out = Vector((nose.x - c.x, nose.y - c.y, 0)).normalized()
    tgt = nose + out * 0.015
    span = floor_tail_to(P, (tgt.x, tgt.y), 0.10, z=0.017, z_end=0.03)
    print('SLEEP ring centre (%.3f, %.3f) r %.3f %s tail-curve %.3f' % (c.x, c.y, r, 'ccw' if ccw else 'cw', span))
    ground_pose(P, target=-0.002, center_xy=True)
    return P


def pose_stretch():
    """front stretch: fore legs reaching far forward, chest low, rump high, tail up, eyes squinting"""
    P = pose_stand()
    place_body(P, E(24), HIP, Vector((-0.150, 0, 0.196)))
    P['rot']['spine2'] = E(-8)
    P['rot']['spine3'] = E(-10)
    P['rot']['neck'] = E(-26)
    set_world(P, 'head', E(-6))
    apply_pose(P)
    for s, sg in SIDES:
        S = head_of('upperarm.' + s)
        paw = Vector((S.x + 0.165, 0.034 * sg, 0.010))
        P['feet']['fpaw.' + s] = [paw, Quaternion(), Vector((paw.x - L_CARP * 0.96, 0.034 * sg, 0.017))]
        P['poles']['pole_elbow.' + s] = Vector((S.x - 0.25, 0.04 * sg, S.z + 0.10))
        hp = Vector((-0.178, 0.038 * sg, 0.012))
        leg_targets_hind(P, s, hp, 12)
    for b, a in zip(TAILS, (52, -6, -10, -12, -10, -6)):
        P['rot'][b] = E(a)
    P['rot']['ear.L'] = E(-24, 18, -14)
    P['rot']['ear.R'] = E(-24, -18, 14)
    for s in ('L', 'R'):
        P['scale']['eye.' + s] = Vector((1.0, 1.0, 0.42))
    return P


SIT = pose_sit()
SLEEP = pose_sleep()
SPHINX = pose_sphinx()
STRETCH = pose_stretch()
ALERT = pose_alert(SIT)
STARTLE = pose_startle(SIT)
CROUCH = pose_crouch()
TAKEOFF = pose_takeoff()
TUCK = pose_tuck()


# =============================================================================== overlays
def breathe(P, ph, chest=0.03, rise=0.0012):
    b = sin(ph)
    P['scale']['chest'] = Vector((1 + chest * b, 1 + chest * 0.3 * b, 1 + chest * b))
    P['spine_off'] = P['spine_off'] + Vector((0, 0, rise * b))


def tail_sway(P, ph, amp, lag=0.6, grow=0.12):
    for i, b in enumerate(TAILS):
        P['rot'][b] = P['rot'][b] @ E(0, amp * (0.55 + grow * i) * sin(ph - lag * i), 0)


def pulse(f, f0, f1):
    """0 -> 1 -> 0 bump over [f0, f1]"""
    if f <= f0 or f >= f1:
        return 0.0
    return sin(pi * (f - f0) / (f1 - f0)) ** 2


# =============================================================================== clips  (frame -> pose)
def clip_idle(f, N=75):
    P = copy_pose(STAND)
    ph = TAU * f / N
    breathe(P, ph, 0.03, 0.0012)
    tail_sway(P, ph, 6)
    P['rot']['neck'] = P['rot']['neck'] @ E(1.2 * sin(2 * ph), 0, 0)
    P['rot']['head'] = P['rot']['head'] @ E(0, 5 * sin(ph + 1.0), 1.5 * sin(ph))
    P['rot']['ear.L'] = E(0, 7 * pulse(f, 30, 42), 0)
    return P


STRIDE, DUTY = 0.27, 0.58
cb.STRIDE, cb.DUTY = STRIDE, DUTY


def clip_walk(f, N=30):
    q = f / N
    xr = cb.X_START + q * STRIDE
    P = copy_pose(STAND)
    w = TAU * q
    P['root_loc'] = Vector((0, 0, 0.003 * cos(2 * w) - 0.004))
    P['rot']['spine1'] = E(0, 2.5 * sin(w), 2 * sin(w + 0.5))
    P['rot']['spine2'] = E(0, -1.5 * sin(w), 0)
    P['rot']['spine3'] = E(0, -1.5 * sin(w), -1.5 * sin(w + 0.5))
    nb = 2 * cos(2 * w + 1.0)
    P['rot']['neck'] = E(10 + nb, 1.2 * sin(w), 0)
    P['rot']['head'] = E(-6 - nb * 1.4, 1.2 * sin(w) - 1.5 * sin(w), 2 * sin(w))
    for i, b in enumerate(TAILS):
        P['rot'][b] = E(28 if i == 0 else -8, 8 * sin(w - 0.7 * i))
    for name in FEET:
        n, off, front = cb.FEET[name]
        gp, gpitch, gus = cb.gait_foot(name, xr)
        paw = Vector((gp.x - xr, gp.y, gp.z))
        rel = gp.x - (xr + n.x)
        s = name[-1]
        if front:
            th = D(23) - D(75) * sin(pi * gus) if gus is not None else D(20) + D(40) * min(max(-rel / 0.07, -0.4), 1.0)
            wr = paw + L_CARP * Vector((-sin(th), 0, cos(th)))
            P['rot']['scapula.' + s] = E(18 * min(max(-rel / 0.07, -1.0), 1.0))
            P['feet'][name] = [paw, Quaternion((0, 1, 0), gpitch), wr]
        else:
            th = D(30) + D(16) * sin(pi * gus) if gus is not None else D(16) + D(14) * min(max(-rel / 0.09, -0.8), 1.0)
            hk = paw + L_META * Vector((-sin(th), 0, cos(th)))
            P['feet'][name] = [paw, Quaternion((0, 1, 0), gpitch), hk]
    breathe(P, w, 0.015, 0.0)
    return P


def clip_sleep(f, N=90):
    P = copy_pose(SLEEP)
    ph = TAU * f / N * 2          # two slow breaths per loop (1.5 s each)
    breathe(P, ph, 0.075, 0.0016)
    P['rot']['spine3'] = P['rot']['spine3'] @ E(0.8 * sin(ph), 0, 0)
    tw = pulse(f, 44, 50) + 0.8 * pulse(f, 51, 56)          # ear twitch (outer/right ear)
    P['rot']['ear.R'] = P['rot']['ear.R'] @ E(-6 * tw, -18 * tw, 10 * tw)
    fl = pulse(f, 18, 30)                                     # tail-tip flick
    P['rot']['tail5'] = P['rot']['tail5'] @ E(4 * fl, 10 * fl, 0)
    P['rot']['tail6'] = P['rot']['tail6'] @ E(6 * fl, 16 * fl, 0)
    P['rot']['head'] = P['rot']['head'] @ E(0.6 * sin(ph + 0.4), 0, 0)
    return P


def clip_sit(f, N=30):
    t = f
    w = {'root': smoother(3, 24, t), 'spine': smoother(4, 25, t), 'head': smoother(2, 22, t),
         'tail': smoother(10, 30, t), 'ears': smoother(0, 20, t), 'eyes': 0.0, 'chest': 0.0, 'scap': smoother(4, 24, t),
         'poles': smoother(3, 24, t),
         'fpaw.L': smoother(3, 10, t), 'fpaw.R': smoother(9, 16, t),
         'hpaw.L': smoother(7, 15, t), 'hpaw.R': smoother(12, 20, t)}
    P = blend(STAND, SIT, smoother(3, 24, t), w)
    lift_arc(P, 'fpaw.L', 0.016, (t - 3) / 7)
    lift_arc(P, 'fpaw.R', 0.016, (t - 9) / 7)
    lift_arc(P, 'hpaw.L', 0.012, (t - 7) / 8)
    lift_arc(P, 'hpaw.R', 0.012, (t - 12) / 8)
    # weight shift back at the start, settle at the end
    P['spine_off'] = P['spine_off'] + Vector((-0.008 * pulse(t, 0, 12), 0, -0.006 * pulse(t, 0, 12)))
    return P


def sit_idle_overlay(P, f, N=75):
    ph = TAU * f / N
    breathe(P, ph, 0.03, 0.0012)
    fl = pulse(f, 14, 24) + pulse(f, 40, 47) * 0.7
    for i, b in enumerate(TAILS[3:]):
        P['rot'][b] = P['rot'][b] @ E(5 * fl * (i + 1) / 3, 10 * fl * (i + 1) / 3, 0)
    P['rot']['head'] = P['rot']['head'] @ E(1.5 * sin(ph), 4 * sin(ph + 0.8), 0)
    P['rot']['ear.L'] = P['rot']['ear.L'] @ E(0, 10 * pulse(f, 55, 66), 0)
    P['rot']['ear.R'] = P['rot']['ear.R'] @ E(0, -8 * pulse(f, 28, 37), 0)


def clip_sit_idle(f, N=75):
    P = copy_pose(SIT)
    sit_idle_overlay(P, f, N)
    return P


def clip_alert(f, N=24):
    t = f
    w = {'head': smoother(0, 9, t), 'ears': smoother(0, 5, t), 'eyes': smoother(1, 7, t), 'spine': smoother(1, 11, t)}
    P = blend(SIT, ALERT, smoother(0, 10, t), w)
    # small overshoot of the head, then held
    P['rot']['neck'] = P['rot']['neck'] @ E(3 * pulse(t, 6, 16), 0, 0)
    return P


def clip_startle(f, N=18):
    t = f
    w = {'root': smoother(0, 4, t), 'spine': smoother(0, 4, t), 'head': smoother(0, 3.5, t),
         'ears': smoother(0, 3, t), 'eyes': smoother(0, 2, t), 'tail': smoother(1, 8, t),
         'fpaw.R': smoother(1, 6, t), 'poles': smoother(0, 4, t)}
    P = blend(ALERT, STARTLE, smoother(0, 4, t), w)
    # recoil overshoot then held
    k = pulse(t, 2, 10)
    P['root_loc'] = P['root_loc'] + Vector((-0.006 * k, 0, 0))
    P['rot']['neck'] = P['rot']['neck'] @ E(-5 * k, 0, 0)
    return P


def clip_hop(f, N=27):
    t = f
    if t <= 11:
        P = blend(STAND, CROUCH, smoother(0, 9, t))
        wig = pulse(t, 4, 11)
        P['rot']['spine1'] = P['rot']['spine1'] @ E(0, 5 * wig * sin(TAU * (t - 4) / 3.5), 0)
        for b in TAILS[3:]:
            P['rot'][b] = P['rot'][b] @ E(0, 8 * wig * sin(TAU * (t - 4) / 3.5 - 1), 0)
    elif t <= 13:
        s = (t - 11) / 2.0
        w = {'fpaw.L': smoother(0, 0.5, s), 'fpaw.R': smoother(0, 0.5, s)}
        P = blend(CROUCH, TAKEOFF, smooth(0, 1, s), w)
    else:
        s = smoother(13, 21, t)
        P = blend(TAKEOFF, TUCK, s)
        P['root_loc'] = P['root_loc'] + Vector((0, 0, 0.006 * sin(pi * min((t - 13) / 14, 1.0))))
    return P


SLEEP_WAKE = copy_pose(SLEEP)
SLEEP_WAKE['rot']['neck'] = SLEEP['rot']['neck'] @ E(-14, 0, 0)
for s in ('L', 'R'):
    SLEEP_WAKE['scale']['eye.' + s] = Vector((1, 1, 0.75))
    SLEEP_WAKE['loc']['eye.' + s] = Vector((0, 0, 0))
    SLEEP_WAKE['scale']['pupil.' + s] = Vector((1, 1, 1))
SLEEP_WAKE['rot']['ear.L'] = E(4, -6, 2)
SLEEP_WAKE['rot']['ear.R'] = E(4, 6, -2)


def clip_wake(f, N=75):
    t = f
    if t <= 12:
        P = blend(SLEEP, SLEEP_WAKE, smoother(0, 12, t), {'eyes': smoother(3, 11, t)})
    elif t <= 32:
        s = smoother(12, 32, t)
        w = {'head': smoother(12, 26, t), 'tail': smoother(16, 32, t), 'eyes': smoother(12, 20, t)}
        P = blend(SLEEP_WAKE, SPHINX, s, w, feet_local=True)
    elif t <= 44:
        s = smoother(32, 44, t)
        w = {'tail': smoother(32, 42, t), 'fpaw.L': smoother(32, 41, t), 'fpaw.R': smoother(34, 43, t),
             'hpaw.L': smoother(33, 44, t), 'hpaw.R': smoother(33, 44, t)}
        P = blend(SPHINX, STRETCH, s, w)
    elif t <= 56:
        P = copy_pose(STRETCH)
        k = pulse(t, 43, 57)
        P['root_loc'] = P['root_loc'] + Vector((0.004 * k, 0, -0.004 * k))
        P['rot']['neck'] = P['rot']['neck'] @ E(-4 * k, 0, 0)
        P['rot']['tail2'] = P['rot']['tail2'] @ E(0, 3 * sin(t * 1.7) * k, 0)
    else:
        s = smoother(56, 75, t)
        w = {'eyes': smoother(56, 66, t), 'fpaw.L': smoother(58, 66, t), 'fpaw.R': smoother(63, 71, t),
             'tail': smoother(58, 75, t), 'ears': smoother(56, 64, t)}
        P = blend(STRETCH, STAND, s, w)
        lift_arc(P, 'fpaw.L', 0.020, (t - 58) / 8)
        lift_arc(P, 'fpaw.R', 0.020, (t - 63) / 8)
    return P


CLIPS = [  # name, frames (duration*fps), loop, fn
    ('Idle', 75, True, clip_idle),
    ('Walk', 30, True, clip_walk),
    ('SleepCurl', 90, True, clip_sleep),
    ('WakeStretch', 75, False, clip_wake),
    ('Sit', 30, False, clip_sit),
    ('SitIdle', 75, True, clip_sit_idle),
    ('Alert', 24, False, clip_alert),
    ('Startle', 18, False, clip_startle),
    ('HopUp', 27, False, clip_hop),
]


# =============================================================================== action writing
def write_action(name, frames):
    act = bpy.data.actions.get(name)
    if act:
        bpy.data.actions.remove(act)
    act = bpy.data.actions.new(name)
    act.use_fake_user = True
    RIG.animation_data_create()
    RIG.animation_data.action = act
    N = len(frames)
    for key in frames[0]:
        b, path = key
        vals = [frames[i][key] for i in range(N)]
        if path == 'rotation_quaternion':
            for i in range(1, N):
                if vals[i].dot(vals[i - 1]) < 0:
                    vals[i] = -vals[i]
        for comp in range(len(vals[0])):
            dp = 'pose.bones["%s"].%s' % (b, path)
            fc = act.fcurve_ensure_for_datablock(RIG, dp, index=comp)
            kp = fc.keyframe_points
            kp.add(N)
            co = []
            for i in range(N):
                co += [float(i), float(vals[i][comp])]
            kp.foreach_set('co', co)
            for k in kp:
                k.interpolation = 'LINEAR'
            fc.update()
    act.use_frame_range = True
    act.frame_start = 0
    act.frame_end = N - 1
    return act


for nm, n, loop, fn in CLIPS:
    frames = []
    for f in range(n + 1):
        P = fn(f % n if loop else f)
        tail_guard(P)
        frames.append(channels(P))
    write_action(nm, frames)
    print('ACTION', nm, n, 'frames', '%.3fs' % (n / FPS), 'loop' if loop else '')

# report: HopUp take-off (first frame the hind paws rise above the floor)
for f in range(28):
    P = clip_hop(f)
    if min(P['feet']['hpaw.L'][0].z, P['feet']['hpaw.R'][0].z) > 0.0145:
        print('HOPUP last ground-contact frame', f - 1, '(airborne from frame %d)' % f)
        break
print('WALK speed %.4f m/s (cat frame), %.4f m/s final' % (STRIDE * FPS / 30, STRIDE * FPS / 30 * SCALE))


# =============================================================================== final orientation + size
def sample_points(action, frame):
    RIG.animation_data.action = action
    scn.frame_set(frame)
    return body_points().copy()


test_act = bpy.data.actions['Sit']
before = sample_points(test_act, 30)
RIG.animation_data.action = None
reset_pose()

M = Matrix.Scale(SCALE, 4) @ Matrix.Rotation(-pi / 2, 4, 'Z')
RIG.data.transform(M)
for ob in (bpy.data.objects['RealCatBody'], bpy.data.objects['RealCatEyes'], bpy.data.objects['RealCatWhiskers']):
    ob.data.transform(M)
for act in bpy.data.actions:
    for fc in iter_fcurves(act):
        if fc.data_path.endswith('.location'):
            for k in fc.keyframe_points:
                k.co.y *= SCALE
                k.handle_left.y *= SCALE
                k.handle_right.y *= SCALE
            fc.update()
bpy.context.view_layer.update()
after = sample_points(test_act, 30)
exp = (np.array(M.to_3x3()) @ before.T).T
print('TRANSFORM CHECK max err %.6f m' % float(np.abs(after - exp).max()))
RIG.animation_data.action = bpy.data.actions['Idle']
scn.frame_set(0)
co = body_points()
print('FINAL Idle f0 bbox min', co.min(0).round(4), 'max', co.max(0).round(4))
scn.frame_start, scn.frame_end = 0, 90

if 'nosave' not in argv:
    os.makedirs(os.path.join(ROOT, 'assets'), exist_ok=True)
    out = os.path.join(ROOT, 'assets', 'realcat.blend')
    bpy.ops.wm.save_as_mainfile(filepath=out, compress=True)
    print('SAVED', out)
