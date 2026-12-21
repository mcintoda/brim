#!/usr/bin/env python3
"""Board edit: the LED's common anode (J4 pad 1) moves from +3V3 to VBAT. Run once on the routed board, then drc.py.

J4 pad 1 was also the +3V3 layer change between F.Cu and In2: that gets its own via beside the pad. VBAT reaches the
pad on B.Cu from a via beside U3.
"""
import pcbnew
from hand_fixes_revA import PCB, track, via

b = pcbnew.LoadBoard(PCB)
j4 = next(p for p in b.FindFootprintByReference("J4").Pads() if p.GetNumber() == "1")
assert j4.GetNetname() == "+3V3", "already done"


def at(p, x, y):
    return abs(p.x / 1e6 - 100 - x) < 0.02 and abs(p.y / 1e6 - 100 - y) < 0.02


for t in list(b.GetTracks()):
    if t.GetNetname() != "+3V3" or t.GetClass() != "PCB_TRACK":
        continue
    ends = (t.GetStart(), t.GetEnd())
    if any(at(p, -1.8, -14.6) or at(p, -1.8, -13.8) for p in ends):
        b.Delete(t)
    elif any(at(p, -2.66, -14.65) for p in ends):
        t.SetWidth(200000)                       # the pad beside it is now another net
j4.SetNet(b.FindNet("VBAT"))
via(b, "+3V3", -2.6, -13.6)
track(b, "+3V3", [(-2.6, -13.6), (-1.61, -13.6), (0.01, -11.99)], 0.3, pcbnew.In2_Cu)
via(b, "VBAT", -1.75, -10.65)
track(b, "VBAT", [(-1.75, -10.65), (-1.75, -12.4), (-1.4, -12.75), (-1.4, -13.6), (-1.8, -14.0), (-1.8, -14.6)],
      0.25, pcbnew.B_Cu)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
