from mathutils import Vector


def catmull(pts, n):
    P = [Vector(p) for p in pts]
    P = [P[0] * 2 - P[1]] + P + [P[-1] * 2 - P[-2]]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                              + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(P[-2])
    return out


def resample(pts, n):
    """n points evenly spaced by arc length along a Catmull-Rom through pts"""
    dense = catmull(pts, 40)
    L = [0.0]
    for a, b in zip(dense, dense[1:]):
        L.append(L[-1] + (b - a).length)
    out = []
    j = 0
    for i in range(n):
        target = L[-1] * i / (n - 1)
        while j < len(L) - 2 and L[j + 1] < target:
            j += 1
        seg = L[j + 1] - L[j]
        f = 0 if seg == 0 else (target - L[j]) / seg
        out.append(tuple(dense[j].lerp(dense[j + 1], min(1, max(0, f)))))
    return out
