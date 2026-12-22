#!/usr/bin/env python3
"""Rev A board: the 5 V supply (U5 TPS61023) laid out like TI's example (SLVSF14B figure 10-1). C16 at VIN, C17 and C18 with
+5V beside VOUT and ground beside GND, a 3 mm SW track straight down to L2, wide copper on VBAT and +5V. C19 is gone.
Run once, then drc.py.
"""
import pcbnew
import gen_pcb as G
from hand_fixes_revA import PCB, V, mm, track, via

b = pcbnew.LoadBoard(PCB)
assert b.FindFootprintByReference("C19") is not None, "already done"
F, IN2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
xy = lambda p: (p.x / 1e6 - 100, p.y / 1e6 - 100)  # noqa: E731
at = lambda p, *q: any(abs(p[0] - x) < 0.04 and abs(p[1] - y) < 0.04 for x, y in q)  # noqa: E731
for t in list(b.GetTracks()):
    n, s, e, v = t.GetNetname(), xy(t.GetStart()), xy(t.GetEnd()), t.GetClass() == "PCB_VIA"
    low = min(s[1], e[1])
    if (n in ("+5V", "FB", "SW") or n == "SERVO_EN" and t.GetLayer() == F and s[0] > 6
            or n == "SERVO_EN" and v and at(s, (7.1, 6.325))
            or n == "VBAT" and s[0] > 4.3 and t.GetLayer() == F and low > 4.05
            or n == "VBAT" and (at(s, (10.125, 8.475)) or at(e, (10.125, 8.475)))
            or n == "VBAT" and t.GetLayer() == IN2 and at(s, (12.6, 6), (12.725, 6)) and at(e, (12.6, 6), (12.725, 6))
            or n == "GND" and s[0] > 7 and low > 3.16 and not at(s, (10.7, 3.25), (12.05, 3.25)) and not at(e, (12.05, 3.25))):
        b.Delete(t)
b.Delete(b.FindFootprintByReference("C19"))
for r in ("U5", "L2", "C16", "C17", "C18", "R8", "R9", "R10"):
    f = b.FindFootprintByReference(r); x, y, a = G.PLACE[r]
    f.SetOrientationDegrees(a); f.SetPosition(V(x, y))
    if r in ("C16", "C17", "C18"):
        for p in f.Pads():
            if p.GetNetname() == "GND":
                p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)


def pour(net, layer, pts, solid=True):
    z = G.zone(b, b.FindNet(net), layer, pts, prio=2)
    z.SetLocalClearance(mm(0.2))
    if solid:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    else:
        z.SetThermalReliefSpokeWidth(mm(0.8))


# switching node, 3 mm
track(b, "SW", [(10.25, 7.4), (9.7, 7.4)], 0.3); track(b, "SW", [(9.7, 7.4), (9.5, 7.6), (9.5, 9.4)], 0.4)
# +5V: pour over VOUT and both capacitors, on the bottom layer to the servo wires, F.Cu to the test pad
pour("+5V", F, [(9.0, 4.5), (14.9, 4.5), (14.9, 7.0), (9.85, 7.0), (9.85, 5.3), (9.0, 5.3)])
track(b, "+5V", [(10.25, 6.9), (11.85, 6.9)], 0.3); track(b, "+5V", [(9.3, 4.84), (10.4, 4.84)], 0.3)
for x in (10.4, 11.05, 11.7):
    via(b, "+5V", x, 5.3, 0.5, 0.3)
track(b, "+5V", [(11.7, 5.3), (6.9, 5.3), (0.2, 12.0)], 0.5, B)
track(b, "+5V", [(13.85, 6.45), (14.9, 6.45), (15.2, 6.75), (15.2, 9.275), (15.5, 9.575), (16.25, 9.575)], 0.3)
# input: battery pour on In2, vias beside the coil's input pad, and on to C16 and VIN
pour("VBAT", IN2, [(4.9, 9.2), (7.6, 7.2), (12.4, 7.2), (12.4, 5.75), (18.3, 5.75), (18.3, 8.0), (16.0, 10.6), (13.6, 12.3),
                   (4.9, 11.2)], solid=False)
pour("VBAT", F, [(6.95, 7.32), (7.8, 7.32), (7.8, 7.72), (9.05, 7.72), (9.05, 8.35), (7.4, 8.35), (7.05, 8.7), (7.05, 12.6),
                 (5.95, 12.6), (5.95, 11.3), (5.05, 11.3), (5.05, 9.35), (6.5, 8.95), (6.5, 7.9), (6.95, 7.9)])
track(b, "VBAT", [(8.75, 7.9), (7.4, 7.9)], 0.3); track(b, "VBAT", [(7.0, 7.9), (7.0, 9.4)], 0.5)
for y in (9.65, 10.3, 10.95):
    via(b, "VBAT", 5.4, y, 0.5, 0.3); track(b, "VBAT", [(5.4, y), (6.5, y)], 0.5)
# ground: the switching loop closes on F.Cu, with vias right at the capacitors
track(b, "GND", [(10.25, 7.9), (11.85, 7.9)], 0.3)
track(b, "GND", [(10.25, 7.9), (10.4, 8.05), (10.4, 8.5)], 0.3); via(b, "GND", 10.4, 8.5)
for x in (11.3, 11.9, 12.5, 13.3, 13.9, 14.5):
    track(b, "GND", [(x, 8.4), (x, 9.2)], 0.4); via(b, "GND", x, 9.2)
track(b, "GND", [(5.8, 8.1), (5.1, 8.1)], 0.4); via(b, "GND", 5.1, 8.1)
track(b, "GND", [(5.7, 7.8), (5.7, 8.6)], 0.4); via(b, "GND", 5.7, 8.6)
for x in (7.35, 8.3):
    track(b, "GND", [(x, 4.84), (x, 4.14)], 0.4); via(b, "GND", x, 4.14)
# feedback and enable
track(b, "FB", [(8.3, 5.86), (8.75, 5.86), (9.3, 5.86)]); track(b, "FB", [(8.75, 5.86), (8.75, 6.9)])
track(b, "SERVO_EN", [(7.1, 6.325), (7.35, 6.575)], 0.2, IN2); via(b, "SERVO_EN", 7.35, 6.575, 0.5, 0.3)
track(b, "SERVO_EN", [(7.35, 5.86), (7.35, 6.575), (7.475, 6.575), (8.3, 7.4), (8.75, 7.4)])
for d in list(b.GetDrawings()):
    if d.GetClass() in ("PCB_TEXT", "PTEXT") and d.GetText() in ("SERVO", "SIG", "GND"):
        x, y = next((x, y) for t, x, y, s in G.SILK if t == d.GetText()); d.SetPosition(V(x, y))
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
