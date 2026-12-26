#!/usr/bin/env python3
"""Replace the water thermistor (TH2, R36) with a TMP117 (U3) between the bottom battery contacts, with C20 next to it and four
B.Cu lanes in the valley between the cells. Once only, on the routed board; `board.py fixroute` then joins the lanes to the bus."""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import board as B  # noqa: E402

b = pcbnew.LoadBoard(B.PCB)
mm = pcbnew.FromMM


def P(x, y):
    return pcbnew.VECTOR2I(mm(100 + x), mm(50 + y))


def xy(p):
    return p.x / 1e6 - 100, p.y / 1e6 - 50


def net(n):
    return b.FindNet(n)


def track(n, pts, w=0.2):
    for a, c in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetLayer(pcbnew.B_Cu); t.SetWidth(mm(w)); t.SetNet(net(n)); b.Add(t)


def via(n, x, y):
    v = pcbnew.PCB_VIA(b)
    v.SetPosition(P(x, y)); v.SetWidth(mm(0.6)); v.SetDrill(mm(0.3)); v.SetNet(net(n)); b.Add(v)


for t in list(b.GetTracks()):                     # the thermistor net, and its own ground lane
    if t.GetNetname() == "WATER_NTC" or t.GetNetname() == "GND" and t.GetClass() != "PCB_VIA" and t.IsOnLayer(pcbnew.B_Cu) \
            and all(abs(xy(q)[0] - 18.6) < 0.2 and xy(q)[1] > 29 for q in (t.GetStart(), t.GetEnd())):
        b.Delete(t)
for z in list(b.Zones()):                         # small gap fills on the thermistor net
    if z.GetNetname() == "WATER_NTC":
        b.Delete(z)
for f in list(b.GetFootprints()):
    if f.GetReference() in ("TH2", "R36"):
        b.Delete(f)
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname() == "WATER_NTC":
            p.SetNet(net("SENSE_3V3") if f.GetReference() == "C20" else b.FindNet(0))

u = pcbnew.FootprintLoad("/usr/share/kicad/footprints/Package_SON.pretty", "WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm")
u.SetFPID(pcbnew.LIB_ID("Package_SON", "WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm"))
u.SetReference("U3"); u.SetValue("TMP117AIDRVR"); b.Add(u)
u.SetPosition(P(19.0, 92.3)); u.Flip(u.GetPosition(), False); u.SetOrientationDegrees(90)
for p in u.Pads():
    n = {"1": "SCL", "2": "GND", "4": "GND", "5": "SENSE_3V3", "6": "SDA", "7": "GND"}.get(p.GetNumber())
    if n:
        p.SetNet(net(n))
u.Value().SetVisible(False)
c = next(f for f in b.GetFootprints() if f.GetReference() == "C20")
c.SetOrientationDegrees(90); c.SetPosition(P(18.2, 89.2))
if [xy(p.GetPosition())[1] for p in c.Pads() if p.GetNumber() == "1"][0] > 89.6:
    c.SetOrientationDegrees(270)                  # SENSE_3V3 end up, ground end next to U3 pin 4
for f in (u, c):
    print(f.GetReference(), [(p.GetNumber(), p.GetNetname(), tuple(round(k, 2) for k in xy(p.GetPosition()))) for p in f.Pads()])

track("GND", [(18.6, 29.3), (18.4, 29.3), (17.5, 30.2), (17.5, 33.6), (17.8, 33.9), (17.8, 87.4), (17.4, 87.8), (17.4, 89.9), (17.9, 90.4), (18.2, 90.4),
              (18.35, 91.41), (18.7, 91.95)])
via("SENSE_3V3", 18.2, 30.6)
track("SENSE_3V3", [(18.2, 30.6), (18.3, 31.2), (18.3, 87.8), (18.2, 88.8), (18.9, 89.2), (19.0, 89.4), (19.0, 91.41)])
via("SDA", 19.0, 30.1)
track("SDA", [(19.0, 30.1), (18.8, 30.6), (18.8, 87.4), (19.5, 88.1), (19.5, 91.0), (19.65, 91.41)])
via("SCL", 19.4, 31.3)
track("SCL", [(19.4, 31.3), (19.4, 87.0), (20.15, 87.75), (20.15, 92.9), (19.65, 93.19)])
track("GND", [(19.0, 93.19), (19.0, 92.7)])
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
b.Save(B.PCB)
