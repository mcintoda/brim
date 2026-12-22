#!/usr/bin/env python3
"""Rev A board: charge current monitor. The charger's output (net VCHG: U2 pin 4, C13, C22) now reaches the battery (VBAT)
through R19 (0.1 ohm), and U6 (INA226) measures it over I2C. The VBAT trunk on In2 is redrawn round the VCHG tracks, with a
shorter way to the servo supply. Run once, then drc.py.
"""
import pcbnew
import gen_pcb as G
import parts as PT
from hand_fixes_revA import PCB, V, mm, track, via

b = pcbnew.LoadBoard(PCB)
assert b.FindFootprintByReference("U6") is None, "already done"
F, IN2, B = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu
b.Add(pcbnew.NETINFO_ITEM(b, "VCHG"))
near = lambda p, x, y: abs(p.x / 1e6 - 100 - x) < 0.03 and abs(p.y / 1e6 - 100 - y) < 0.03  # noqa: E731


def seg(lay, p, q):
    t = [t for t in b.GetTracks() if t.GetClass() != "PCB_VIA" and t.GetNetname() == "VBAT" and t.GetLayer() == lay
         and (near(t.GetStart(), *p) and near(t.GetEnd(), *q) or near(t.GetStart(), *q) and near(t.GetEnd(), *p))]
    assert len(t) == 1, (p, q, len(t))
    return t[0]


def hole(x, y):
    return next(t for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and near(t.GetPosition(), x, y))


gone = [seg(IN2, *s) for s in (((12.72, 5.3), (6.92, -0.5)), ((6.92, -0.5), (5.2, -0.5)), ((5.2, -0.5), (3.42, -2.28)),
                               ((3.5, -2.2), (6.25, -4.95)), ((4.79, -3.49), (0.52, -7.77)))] + [seg(F, (4.52, -1.2), (4.52, 4.07))]
moved = [seg(F, (6.95, -4.95), (6.25, -4.95)), seg(F, (4.52, -2.26), (3.42, -2.26)), seg(F, (4.52, -1.2), (4.52, -2.2)),
         hole(6.25, -4.95), hole(3.42, -2.28)]
VCHG = b.FindNet("VCHG")
for t in gone:
    b.Delete(t)
for t in moved:
    t.SetNet(VCHG)
for part in PT.PARTS:                                       # new parts, and the three pads that change net
    if part["ref"] in ("U6", "R19", "C26"):
        f = G.load(part["fp"]); f.SetReference(part["ref"]); f.SetValue(part["value"]); b.Add(f)
        x, y, r = G.PLACE[part["ref"]]
        f.SetPosition(V(x, y)); f.SetOrientationDegrees(r); f.Reference().SetVisible(False); f.Value().SetVisible(False)
    elif part["ref"] not in ("U2", "C13", "C22"):
        continue
    for p in b.FindFootprintByReference(part["ref"]).Pads():
        n = part["nets"].get(p.GetNumber())
        if n and p.GetNetname() != n:
            p.SetNet(b.FindNet(n))

track(b, "VCHG", [(6.25, -4.95), (3.5, -2.2), (3.42, -2.28)], 0.5, B)
track(b, "VCHG", [(4.52, -1.2), (4.52, 1.6)], 0.5)
track(b, "VCHG", [(4.52, 1.525), (5.245, 2.25), (6.3, 2.25), (6.3, 2.75)])                  # Kelvin: IN- and VBUS
track(b, "VBAT", [(4.52, 3.25), (6.3, 3.25)])                                               # Kelvin: IN+
track(b, "VBAT", [(4.52, 3.25), (4.52, 4.07)], 0.5)
track(b, "VBAT", [(4.52, 4.0), (5.55, 4.0), (6.15, 4.0)], 0.5)
via(b, "VBAT", 5.55, 4.0, 0.5, 0.3); via(b, "VBAT", 6.15, 4.0, 0.5, 0.3)
track(b, "VBAT", [(12.72, 5.3), (10.82, 3.4), (7.0, 3.4), (6.4, 4.0), (6.15, 4.0), (5.55, 4.0), (4.5, 2.95), (4.5, -3.79),
                  (0.52, -7.77)], 0.5, IN2)

via(b, "+3V3", 0.6, -1.2)
track(b, "+3V3", [(0.6, -1.2), (3.05, 1.25), (7.4, 1.25)], 0.3, B)
via(b, "+3V3", 7.4, 1.25)
track(b, "+3V3", [(7.4, 1.25), (6.3, 1.25)]); track(b, "+3V3", [(6.18, 0.0), (6.18, 1.25)])
track(b, "GND", [(5.22, 0.0), (5.22, -0.55)]); via(b, "GND", 5.22, -0.55)
track(b, "GND", [(6.3, 1.75), (7.95, 1.75)]); via(b, "GND", 7.95, 1.75)
track(b, "GND", [(10.7, 2.75), (10.7, 3.25), (12.05, 3.25), (12.2, 3.1)])

track(b, "SCL", [(-11.8, -9.03), (-10.77, -8.0), (-4.25, -8.0), (-3.0, -6.75), (4.0, -6.75), (5.2, -5.55), (9.4, -5.55),
                 (9.9, -5.05), (9.9, 1.0), (9.65, 1.25)], 0.2, B)
via(b, "SCL", 9.65, 1.25); track(b, "SCL", [(9.65, 1.25), (10.7, 1.25)])
via(b, "SDA", -9.55, -9.55)
track(b, "SDA", [(-9.55, -9.55), (-8.35, -8.35), (-4.1, -8.35), (-2.85, -7.1), (4.15, -7.1), (5.35, -5.9), (9.65, -5.9),
                 (10.4, -5.15), (10.4, 1.35), (10.0, 1.75), (9.1, 1.75)], 0.2, B)
via(b, "SDA", 9.1, 1.75); track(b, "SDA", [(9.1, 1.75), (10.7, 1.75)])
for p in b.FindFootprintByReference("C26").Pads():
    if p.GetNetname() == "GND":
        p.SetZoneConnection(pcbnew.ZONE_CONNECTION_NONE)       # joined by its own track and via
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(PCB)
