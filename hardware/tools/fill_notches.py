#!/usr/bin/env python3
"""Fill notches under 90 degrees in the copper outline (acid_traps.py) with a small solid zone of the same net.

For the places where a track edge meets a pad edge at a slant: the joint itself is fine, the outline is not. The fill is a
morphological closing of the net's own copper around the notch, so it ends in a round fillet and no tracks are added. The zones
share close_gaps.py's name ('gapfill') and are removed by it: run close_gaps.py first, then this.
    fill_notches.py board.kicad_pcb [rounds]
"""
import sys

import pcbnew
from shapely.geometry import Point
from shapely.ops import unary_union

import acid_traps

f = sys.argv[1]
b = pcbnew.LoadBoard(f)
lid = {b.GetLayerName(l): l for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)}
for r in (0.15, 0.2, 0.3)[:int(sys.argv[2]) if len(sys.argv) > 2 else 3]:
    traps = acid_traps.find(b)
    if not traps:
        break
    cop = acid_traps.copper(b)
    n = 0
    for net, ln, x, y, *_ in traps:
        near = cop[net, lid[ln]][0].intersection(Point(x, y).buffer(1.5))
        closed = near.buffer(r, 32).buffer(-r, 32)
        fill = closed.difference(near).intersection(Point(x, y).buffer(0.6)).buffer(-0.001).buffer(0.001)
        for p in getattr(fill, "geoms", [fill]):
            if p.is_empty or p.area < 1e-5 or p.distance(Point(x, y)) > 0.02:
                continue
            p = unary_union(p.buffer(0.08).intersection(closed))
            if p.geom_type != "Polygon":
                continue
            z = pcbnew.ZONE(b)
            z.SetLayer(lid[ln]); z.SetNet(b.FindNet(net)); z.SetZoneName("gapfill")
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
            z.SetMinThickness(pcbnew.FromMM(0.02)); z.SetAssignedPriority(50)
            z.SetLocalClearance(pcbnew.FromMM(0.15)); z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_NEVER)
            o = z.Outline(); o.NewOutline()
            for q in list(p.exterior.coords)[:-1]:
                o.Append(pcbnew.FromMM(q[0]), pcbnew.FromMM(q[1]))
            b.Add(z); n += 1
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    print(f"{len(traps)} notches, {n} fills (radius {r}), {len(acid_traps.find(b))} left")
pcbnew.SaveBoard(f, b)
