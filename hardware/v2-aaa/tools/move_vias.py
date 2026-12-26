#!/usr/bin/env python3
"""Move the electrode vias of PAD2-PAD6 away from the line where cell 1 presses on the board (x 13.4) to x 9.9, where the
round cell is ~1.4 mm above the board. The lanes reach them on In2. Idempotent."""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402
from make_board import LANES  # noqa: E402

X = 9.9
b = pcbnew.LoadBoard(B.PCB)
mm = pcbnew.FromMM
moves = []
for t in b.GetTracks():
    if t.GetClass() == "PCB_VIA" and t.GetNetname() in LANES and t.GetNetname() not in ("PAD1", "PAD_REF"):
        x, y = LANES[t.GetNetname()]
        p = t.GetPosition()
        if abs(p.x / 1e6 - 100 - x) < .05 and abs(p.y / 1e6 - 50 - y) < .05:
            moves.append((t, x, y))
for v, x, y in moves:
    yv = max(y, 47.0)
    v.SetPosition(pcbnew.VECTOR2I(mm(100 + X), mm(50 + yv)))
    pts = [(x, y), (x, y + (yv - y)), (X, yv)]
    for a, c in zip(pts, pts[1:]):
        if a != c:
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(mm(100 + a[0]), mm(50 + a[1]))); t.SetEnd(pcbnew.VECTOR2I(mm(100 + c[0]), mm(50 + c[1])))
            t.SetLayer(pcbnew.In2_Cu); t.SetWidth(mm(0.2)); t.SetNet(v.GetNet()); b.Add(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(B.PCB)
print("moved", len(moves), "vias")
