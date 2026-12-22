#!/usr/bin/env python3
"""Links changed by hand on the rev A board, before tidy.py redraws every track. Run once.

USB-C: board edge cut back to HRO's drawing; the link between the two VBUS pads goes from under the connector's metal
shell to the bottom layer. VBAT to the 3.3 V regulator: the 0.2 mm diagonal between other parts becomes a 0.4 mm track on
the bottom layer. U4: each ground pad has its own via, straight out.
"""
import pcbnew
import gen_pcb as G
from hand_fixes_revA import PCB, track, via

b = pcbnew.LoadBoard(PCB)
assert not any(t.GetNetname() == "VBUS" and t.GetClass() == "PCB_VIA" for t in b.GetTracks()), "already done"
for t in list(b.GetTracks()):
    if t.GetNetname() == "VBUS":
        b.Delete(t)
for x in (-9.05, -4.15):
    via(b, "VBUS", x, 4.6); track(b, "VBUS", [(x, 5.8), (x, 4.6)], 0.3)
r14 = next(p for p in b.FindFootprintByReference("R14").Pads() if p.GetNetname() == "VBUS").GetPosition()
rx, ry = r14.x / 1e6 - 100, r14.y / 1e6 - 100
via(b, "VBUS", rx, ry + 1.0); track(b, "VBUS", [(rx, ry), (rx, ry + 1.0)], 0.2)
track(b, "VBUS", [(-4.15, 4.6), (-9.05, 4.6), (-12.3, 4.6), (rx, ry + 1.0)], 0.2, pcbnew.B_Cu)      # tidy.py redraws this
near = lambda p, q: abs(p.x / 1e6 - 100 - q[0]) < 0.03 and abs(p.y / 1e6 - 100 - q[1]) < 0.03  # noqa: E731
drop = {"VBAT": [((-1.711, -10.675), (0.544, -8.421)), ((0.544, -8.421), (0.544, -7.794))],
        "GND": [((-11.76, -11.35), (-12.12, -11.35)), ((-12.12, -11.35), (-12.12, -10.75)), ((-12.12, -10.75), (-11.9, -10.4)),
                ((-11.9, -10.4), (-11.61, -10.11)), ((-11.5, -10.84), (-11.5, -10.4)), ((-11.5, -10.4), (-11.61, -10.11)),
                ((-11.0, -10.84), (-11.0, -10.4)), ((-11.0, -10.4), (-11.5, -10.4)), ((-11.61, -10.11),) * 2,
                ((-10.5, -12.36), (-10.5, -12.65)), ((-10.5, -12.65), (-10.35, -12.83)), ((-10.35, -12.83),) * 2]}
gone = 0
for t in list(b.GetTracks()):
    for p, q in drop.get(t.GetNetname(), []):
        if near(t.GetStart(), p) and near(t.GetEnd(), q) or near(t.GetStart(), q) and near(t.GetEnd(), p):
            b.Delete(t); gone += 1
            break
print("links removed:", gone, "of", sum(map(len, drop.values())))
track(b, "VBAT", [(-1.75, -10.65), (0.517, -7.767)], 0.4, pcbnew.B_Cu)
for pad, v in (((-11.76, -11.35), (-12.3, -11.35)), ((-11.5, -10.84), (-11.5, -10.35)), ((-11.0, -10.84), (-11.0, -10.0)),
               ((-10.5, -12.36), (-10.5, -12.9))):
    via(b, "GND", *v); track(b, "GND", [pad, v], 0.2)
for d in list(b.GetDrawings()):
    if d.GetLayer() == pcbnew.Edge_Cuts:
        b.Delete(d)
b.Delete(b.FindFootprintByReference("MB1"))
G.add_outline(b); G.add_mouse_bites(b)
b.Save(PCB)
