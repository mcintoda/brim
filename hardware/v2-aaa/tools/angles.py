#!/usr/bin/env python3
"""Every pair of same-net tracks on one layer that meet at less than 90 degrees, at any joint: end to end or end on mid-track.
    angles.py [board] [limit=89]   lists them, exit 1 if any"""
import collections
import math
import os
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))


def near(p, a, b):
    """distance from p to segment ab and the closest point's position 0..1"""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
    return math.hypot(p[0] - a[0] - t * dx, p[1] - a[1] - t * dy), t


def acute(b, limit=89.0):
    T = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.GetClass() == "PCB_VIA":
            continue
        s, e = t.GetStart(), t.GetEnd()
        a, c = (s.x / 1e6 - 100, s.y / 1e6 - 50), (e.x / 1e6 - 100, e.y / 1e6 - 50)
        if a != c:
            T[t.GetNetname(), b.GetLayerName(t.GetLayer())].append((a, c, t.GetWidth() / 1e6))
    out = {}
    for (n, l), S in T.items():
        for i, (a, c, w) in enumerate(S):
            for p, far in ((a, c), (c, a)):
                for j, (q, r, w2) in enumerate(S):
                    if i == j:
                        continue
                    d, t = near(p, q, r)
                    if d > 0.02:
                        continue
                    for o in (q, r):
                        if math.hypot(o[0] - p[0], o[1] - p[1]) < 0.02:
                            continue
                        u, v = (far[0] - p[0], far[1] - p[1]), (o[0] - p[0], o[1] - p[1])
                        k = (u[0] * v[0] + u[1] * v[1]) / math.hypot(*u) / math.hypot(*v)
                        ang = math.degrees(math.acos(max(-1, min(1, k))))
                        if ang < limit:
                            key = (n, l, round(p[0], 2), round(p[1], 2), min(i, j), max(i, j))
                            out[key] = min(ang, out.get(key, (999,))[0]), round(math.hypot(*u), 2), round(math.hypot(*v), 2), w, w2
    return out


if __name__ == "__main__":
    f = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(HERE), "kicad", "brim_aaa.kicad_pcb")
    A = acute(pcbnew.LoadBoard(f), float(sys.argv[2]) if len(sys.argv) > 2 else 89.0)
    for k, v in sorted(A.items(), key=lambda q: q[1][0]):
        print(f"{v[0]:5.1f} deg {k[0]:10s} {k[1]:7s} ({k[2]}, {k[3]})  lengths {v[1]}, {v[2]}  widths {v[3]}, {v[4]}")
    print(len(A), "acute joints")
    sys.exit(1 if A else 0)
