#!/usr/bin/env python3
"""After the first fixroute run: close the ground return and shield lanes at the top of the electrode area by hand and bring the
water NTC lane to open space, so a second fixroute run only has that one left. Once only, on the routed board."""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402

b = pcbnew.LoadBoard(B.PCB)


def P(x, y):
    return pcbnew.VECTOR2I(pcbnew.FromMM(100 + x), pcbnew.FromMM(50 + y))


def track(n, pts, w=0.2, lay=pcbnew.B_Cu):
    for a, c in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetLayer(lay); t.SetWidth(pcbnew.FromMM(w)); t.SetNet(b.FindNet(n)); b.Add(t)


def via(n, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(P(x, y)); v.SetWidth(pcbnew.FromMM(0.6)); v.SetDrill(pcbnew.FromMM(0.3)); v.SetNet(b.FindNet(n)); b.Add(v)


dead = [("GND", 31.4, 31.3), ("GND", 31.4, 30.4), ("PAD_REF", 12.4, 35.0)]     # vias that reach no plane / a lane that is gone
for t in list(b.GetTracks()):
    if t.GetClass() == "PCB_VIA":
        p = t.GetPosition()
        if any(t.GetNetname() == n and abs(p.x / 1e6 - 100 - x) < .02 and abs(p.y / 1e6 - 50 - y) < .02 for n, x, y in dead):
            b.Delete(t)
via("GND", 32.3, 29.2)
track("GND", [(31.4, 29.5), (32.3, 29.2)], 0.5)
track("GND", [(18.6, 31.0), (18.6, 29.3)])
via("GND", 18.6, 29.3)
track("SHIELD", [(24.08, 22.67), (24.08, 30.0), (22.9, 30.0), (22.78, 30.95)])
via("SHIELD", 22.78, 30.95)
track("WATER_NTC", [(19.4, 31.0), (19.3, 30.9), (19.3, 30.2)])
via("WATER_NTC", 19.3, 30.2)
track("WATER_NTC", [(19.3, 30.2), (33.0, 30.2), (33.6, 29.6), (33.6, 25.0)], lay=pcbnew.In2_Cu)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(B.PCB)
