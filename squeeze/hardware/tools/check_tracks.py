#!/usr/bin/env python3
"""Track neatness: acute corners, odd angles, jogs, and how tracks enter pads. --list names every one."""
import itertools
import math
import os
import sys

import pcbnew

PCB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kicad", "squeeze.kicad_pcb")
b = pcbnew.LoadBoard(sys.argv[1] if len(sys.argv) > 1 and sys.argv[1].endswith("pcb") else PCB)
MM = 1e6
rel = lambda p: (round(p.x / MM - 100, 3), round(p.y / MM - 100, 3))  # noqa: E731
trk = [t for t in b.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetStart() != t.GetEnd()]
vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
pads = [(f"{f.GetReference()}.{p.GetNumber()}", p) for f in b.GetFootprints() for p in f.Pads()]
out = {k: [] for k in ("acute corner", "acute at a via or round pad", "not a multiple of 45 deg", "jog", "skewed pad entry")}
name = lambda t, p: f"{t.GetNetname()} {b.GetLayerName(t.GetLayer())} {rel(p)}"  # noqa: E731


def vec(t, p):
    q = t.GetEnd() if (t.GetStart() - p).EuclideanNorm() <= (t.GetEnd() - p).EuclideanNorm() else t.GetStart()
    return q.x - p.x, q.y - p.y


def ang(u, v):
    return math.degrees(math.acos(max(-1, min(1, (u[0] * v[0] + u[1] * v[1]) / math.hypot(*u) / math.hypot(*v)))))


def covered(p, t):
    """The joint is inside a pad (hidden) or on a via / round pad: 'pad', 'round' or ''."""
    for v in vias:
        if v.GetNetCode() == t.GetNetCode() and (v.GetPosition() - p).EuclideanNorm() < v.GetWidth() / 2:
            return "round"
    for _, q in pads:
        if q.GetNetCode() == t.GetNetCode() and q.IsOnLayer(t.GetLayer()) and q.HitTest(p):
            return "round" if q.GetShape() == pcbnew.PAD_SHAPE_CIRCLE else "pad"
    return ""


for t in trk:
    d = t.GetEnd() - t.GetStart()
    a = math.degrees(math.atan2(d.y, d.x)) % 45
    if min(a, 45 - a) > 0.6:
        out["not a multiple of 45 deg"].append(name(t, t.GetStart()))
seen = set()
for s, t in itertools.permutations(trk, 2):
    if s.GetNetCode() != t.GetNetCode() or s.GetLayer() != t.GetLayer():
        continue
    for p in (s.GetStart(), s.GetEnd()):
        u = vec(s, p)
        ends = min((t.GetStart() - p).EuclideanNorm(), (t.GetEnd() - p).EuclideanNorm())
        if ends < 20000:
            vs = [vec(t, p)]
        elif t.HitTest(p) and pcbnew.SEG(t.GetStart(), t.GetEnd()).Distance(p) < 20000:       # T-junction
            vs = [(t.GetStart().x - p.x, t.GetStart().y - p.y), (t.GetEnd().x - p.x, t.GetEnd().y - p.y)]
        else:
            continue
        for v in vs:
            if ang(u, v) < 89 and (k := (rel(p), t.GetNetname(), t.GetLayer())) not in seen:
                c = covered(p, t)
                if c != "pad":
                    seen.add(k); out["acute at a via or round pad" if c else "acute corner"].append(f"{name(t, p)} {ang(u, v):.0f} deg")
# jog: a segment shorter than 0.6 mm between two parallel ones
for m in trk:
    if m.GetLength() > 0.6 * MM:
        continue
    nb = []
    for p in (m.GetStart(), m.GetEnd()):
        c = [t for t in trk if t is not m and t.GetNetCode() == m.GetNetCode() and t.GetLayer() == m.GetLayer()
             and min((t.GetStart() - p).EuclideanNorm(), (t.GetEnd() - p).EuclideanNorm()) < 20000]
        nb.append(vec(c[0], p) if len(c) == 1 and not covered(p, m) else None)
    if all(nb) and ang(*nb) > 179 and ang(nb[0], vec(m, m.GetStart())) < 179:
        out["jog"].append(name(m, m.GetStart()))
for t in trk:
    for ref, p in pads:
        if p.GetNetCode() != t.GetNetCode() or not p.IsOnLayer(t.GetLayer()) or p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE:
            continue
        i, o = p.HitTest(t.GetStart()), p.HitTest(t.GetEnd())
        if i == o or any(q is not p and q.GetNetCode() == p.GetNetCode() and q.IsOnLayer(t.GetLayer())
                         and (q.HitTest(t.GetEnd()) if i else q.HitTest(t.GetStart())) and q.GetParent().GetReference() == p.GetParent().GetReference()
                         for _, q in pads):
            continue
        a, c = (t.GetStart(), t.GetEnd()) if i else (t.GetEnd(), t.GetStart())
        dx, dy = c.x - a.x, c.y - a.y
        e = math.degrees(math.atan2(dy, dx)) % 90
        if min(e, 90 - e) < 1:
            continue
        s, r, pc = p.GetSize(), round(p.GetOrientationDegrees()) % 180, p.GetPosition()
        w, h = (s.x, s.y) if r == 0 else (s.y, s.x)
        cor = (pc.x + math.copysign(w / 2, dx), pc.y + math.copysign(h / 2, dy))
        off = abs((cor[0] - a.x) * dy - (cor[1] - a.y) * dx) / math.hypot(dx, dy)
        if abs(e - 45) > 1 or off > 0.03 * MM:
            out["skewed pad entry"].append(f"{t.GetNetname()} {ref}")
for k, v in out.items():
    print(f"{len(v):4d}  {k}")
    if "--list" in sys.argv:
        for x in v:
            print("        ", x)
print(f"      {len(trk)} segments, {sum(t.GetLength() for t in trk) / MM:.0f} mm")
fine = len(trk) > 100 and not out["acute corner"] and not out["not a multiple of 45 deg"]
print("tracks:", "PASS" if fine else "FAIL")
sys.exit(not fine)
