#!/usr/bin/env python3
"""Ground vias along the board edge and between far-apart ground areas (rev A). Run once, then drc.py and jlc_outputs.py.

Shorter return paths and no long unstitched pour edges near the 2.4 GHz module. A via is only placed where ground copper
exists on all three ground layers, 0.25 mm from any other net's copper, clear of every pad, hole and keep-out.
"""
import math

import pcbnew
from hand_fixes_revA import PCB, via

MM = 1e6
b = pcbnew.LoadBoard(PCB)
gnd = [z for z in b.Zones() if z.GetNetname() == "GND" and not z.GetIsRuleArea()]
rules = [z for z in b.Zones() if z.GetIsRuleArea()]
edge = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(edge)
R = int(0.225 * MM)                                        # via radius
have = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
have += [p.GetPosition() for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == "GND" and p.GetDrillSize().x]


def free(p):
    for lay in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu):
        z = next(z for z in gnd if z.IsOnLayer(lay))
        if not all(z.HitTestFilledArea(lay, pcbnew.VECTOR2I(p.x + int(0.3 * MM * math.cos(a)), p.y + int(0.3 * MM * math.sin(a))))
                   for a in [k * math.pi / 6 for k in range(12)]):
            return False
    if any(z.Outline().Collide(p, R) for z in rules) or edge.Outline(0).Distance(p, True) < 0.75 * MM:
        return False
    for t in b.GetTracks():
        lim = R + int((0.25 if t.GetNetname() != "GND" else 0.15) * MM)
        if t.GetEffectiveShape(t.GetLayer()).Collide(p, lim):
            return False
    for f in b.GetFootprints():
        for q in f.Pads():
            if any(q.IsOnLayer(k) and q.GetEffectiveShape(k).Collide(p, R + int(0.25 * MM)) for k in (pcbnew.F_Cu, pcbnew.B_Cu)):
                return False
            if q.GetDrillSize().x and math.dist(p, q.GetPosition()) < q.GetDrillSize().x / 2 + R + 0.3 * MM:
                return False
    return True


dist = lambda p: min(math.dist(p, q) for q in have) / MM     # noqa: E731
spots = [pcbnew.VECTOR2I(int((100 + x * 0.25) * MM), int((100 + y * 0.25) * MM)) for x in range(-86, 87) for y in range(-66, 67)]
spots = [p for p in spots if edge.Contains(p) and abs(p.y / MM - 100) < 16.6 and dist(p) > 3 and free(p)]
n = 0
while spots:                                               # the emptiest spot first, until nothing is over 3.5 mm away
    p = max(spots, key=dist)
    if dist(p) < 3.5:
        break
    via(b, "GND", p.x / MM - 100, p.y / MM - 100); have.append(p); n += 1
    spots = [q for q in spots if dist(q) > 3]
print("ground vias added:", n)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
