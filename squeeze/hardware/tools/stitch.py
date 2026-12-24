#!/usr/bin/env python3
"""Add ground vias until no point of the board's ground area is more than FAR mm from one. Run after widen.py, then drc.py.

    python3 squeeze/hardware/tools/stitch.py [FAR mm, default 5]
"""
import math
import os
import sys

import pcbnew

PCB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kicad", "squeeze.kicad_pcb")
CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
D, H, CLR, EDGE = 0.5, 0.25, 0.17, 0.45
MM = 1e6


def main(far):
    b = pcbnew.LoadBoard(PCB)
    gnd = b.FindNet("GND")
    fills = [z.GetFilledPolysList(l) for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu) for z in b.Zones()
             if not z.GetIsRuleArea() and z.GetNetname() == "GND" and z.GetLayerSet().Contains(l)]
    edge = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(edge)
    inner = pcbnew.SHAPE_POLY_SET(edge); inner.Deflate(int((EDGE + D / 2) * MM), 16)
    pads = [p for f in b.GetFootprints() for p in f.Pads()]
    rules = [z for z in list(b.Zones()) + [z for f in b.GetFootprints() for z in f.Zones()] if z.GetIsRuleArea()]
    have = [t.GetPosition() for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == "GND"]
    grid = [pcbnew.VECTOR2I(int((100 + i * 0.4) * MM), int((100 + j * 0.4) * MM)) for i in range(-54, 55) for j in range(-42, 35)]
    area = [p for p in grid if inner.Contains(p) and fills[1].Contains(p)]

    def ok(p):
        c = pcbnew.SHAPE_CIRCLE(p, int(D / 2 * MM))
        if not all(f.Contains(p) for f in fills):
            return False
        if any(z.Outline().Collide(p, int((D / 2 + 0.1) * MM)) for z in rules):
            return False
        for q in pads:                                      # also clear of ground pads: no hole near a solder joint
            if any(q.IsOnLayer(l) and q.GetEffectiveShape(l).Collide(c, int(CLR * MM)) for l in CU):
                return False
            if q.HasHole() and q.GetEffectiveHoleShape().Collide(c, int(0.3 * MM)):
                return False
        for t in b.GetTracks():
            same = t.GetNetname() == "GND"
            if t.GetClass() == "PCB_VIA":
                if (t.GetPosition() - p).EuclideanNorm() < (t.GetWidth() / 2 + (D / 2 + CLR) * MM):
                    return False
            elif not same and t.GetEffectiveShape(t.GetLayer()).Collide(c, int(CLR * MM)):
                return False
        return True

    free = [p for p in area if ok(p)]
    dist = {(p.x, p.y): min(math.dist((p.x, p.y), (h.x, h.y)) for h in have) for p in area}
    n, worst = 0, 0.0
    while dist:
        (wx, wy), w = max(dist.items(), key=lambda kv: kv[1])
        near = [p for p in free if math.dist((p.x, p.y), (wx, wy)) < min(w * 0.7, 2.5 * MM)]
        if w < far * MM:
            break
        if not near:                                        # no room here
            worst = max(worst, w); del dist[(wx, wy)]
            continue
        p = max(near, key=lambda p: dist[(p.x, p.y)] - 0.5 * math.dist((p.x, p.y), (wx, wy)))
        v = pcbnew.PCB_VIA(b); v.SetPosition(p); v.SetWidth(int(D * MM)); v.SetDrill(int(H * MM)); v.SetNet(gnd); b.Add(v); n += 1
        for k in dist:
            dist[k] = min(dist[k], math.dist(k, (p.x, p.y)))
        free = [f for f in free if math.dist((f.x, f.y), (p.x, p.y)) > (D + CLR) * MM]
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(PCB)
    print(f"{n} ground vias added; farthest point from one: {max(w, worst) / MM:.1f} mm")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 5.0)
