#!/usr/bin/env python3
"""Lay out and route the v3 probe board (4 layers, 38 x 75.8 x 1.0 mm). Electrodes on the front, every part on the back.
    python3 hardware/v3-wired/tools/probe_pcb.py [--no-water-ground]

Electrode positions are v1's (board y = v1 y - 24). Layers behind the pads: In1 driven shield (v1's hatch), In2 electrode
lanes, back: driven strip over the lanes and ground everywhere else, so water behind the probe can't reach the lanes.
Pads 2-4 are gone (the FDC1004 has four inputs); their place holds E9, ground copper that ties the water to circuit ground."""
import math
import sys

import probe_sch  # noqa: F401  fills sch.PARTS
from pcb import *  # noqa: F401,F403
from islands import islands

W, H, RC = 38.0, 75.8, 5.5
V = "PROBE_3V3"
arc = lambda cx, cy, a0: [(cx + RC * math.cos(math.radians(a0 + 9 * i)), cy + RC * math.sin(math.radians(a0 + 9 * i))) for i in range(11)]
bd = Board("brim_probe", 4, 1.0)
bd.outline(arc(RC, RC, 180) + arc(W - RC, RC, 270) + arc(W - RC, H - RC, 0) + arc(RC, H - RC, 90))

for ref, y in (("E8", 11.0), ("E6", 22.5), ("E5", 32.5), ("E9", 52.5), ("E1", 71.5)):
    bd.place(ref, 19.0, y)
bd.place("E7", 1.5, 7.3)
if "--no-water-ground" in sys.argv:
    bd.b.Delete(bd.fps.pop("E9"))
bd.place("J1", 19.0, 8.6, 0, True)
bd.place("U5", 30.0, 9.2, 90, True); bd.place("C24", 30.0, 2.4, 0, True); bd.place("C25", 25.8, 2.4, 0, True)
bd.place("U7", 9.0, 4.0, 0, True); bd.place("C28", 9.0, 1.7, 0, True)
bd.place("U3", 19.0, 73.0, -90, True); bd.place("C20", 22.1, 70.3, 180, True)
pn = {n: bd.pad("U5", n) for n in range(1, 11)}
assert pn[1][1] > pn[10][1], "FDC1004 input pins must face down"
print("U5 pins", {k: (round(x, 2), round(y, 2)) for k, (x, y) in pn.items()})

# electrode lanes: electrode via -> In2 straight up -> via in the gap between REF and PAD6 -> back copper to the FDC1004
order = sorted((2, 3, 4), key=lambda n: pn[n][0])
XL = dict(zip(order, (28.4, 29.5, 30.6))); YV = dict(zip(order, (15.9, 16.7, 15.9)))
for n, (net, ye) in {2: ("PAD1", 71.5), 3: ("PAD5", 32.5), 4: ("PAD6", 22.5)}.items():
    x = XL[n]; yv = YV[n]; px, py = pn[n]
    bd.via(net, (x, ye), (x, yv)); bd.track(net, [(x, ye), (x, yv)], lay=I2)
    k = abs(x - px); bd.track(net, [(x, yv), (x, 14.6 if n == 3 else 14.4), (px, (14.6 if n == 3 else 14.4) - k), (px, py)])
px, py = pn[5]; s = 1 if px > 30 else -1
bd.track("PAD_REF", [(px, py), (px, 12.3), (px + s * 1.0, 13.3)]); bd.via("PAD_REF", (px + s * 1.0, 13.3))
px, py = pn[1]; s = 1 if px > 30 else -1
side = 32.6 if s > 0 else 27.2
bd.track("SHIELD", [(px, py), (px, 12.6), (side, 12.6 + abs(side - px))], 0.25)

box_ = lambda x0, y0, x1, y1: [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
# shield: front side strips, hatch behind the electrodes (and only a strip behind E9), back strip over the lanes
for x0, x1 in ((0.5, 2.5), (W - 2.5, W - 0.5)):
    bd.zone("SHIELD", F, box_(x0, 6.5, x1, H - 0.5))
bd.zone("SHIELD", I1, [(0.5, 6.5), (W - 0.5, 6.5), (W - 0.5, H - 0.5), (0.5, H - 0.5), (0.5, 66.5), (26.9, 66.5), (26.9, 39.0), (0.5, 39.0)], hatch=(0.3, 0.7))
bd.zone("SHIELD", B, box_(27.1, 13.6, 33.4, 73.2), prio=1, clr=0.2)
bd.via("SHIELD", (1.5, 38.0), (36.5, 7.3), (36.5, 38.0), (36.5, 66.0), (1.5, 68.0), (32.4, 16.4), (32.4, 38.5), (32.4, 66.3), (27.8, 38.5), (27.8, 66.3))
# ground: top band on every layer, the back, and behind E9
for l in (F, I1, I2):
    bd.zone("GND", l, box_(0.5, 0.5, W - 0.5, 5.8))
bd.zone("GND", B, box_(0.5, 0.5, W - 0.5, H - 0.5), clr=0.2)
bd.zone("GND", I1, box_(0.5, 39.6, 26.3, 65.9))
if "E9" in bd.fps:
    bd.via("GND", *[(x, y) for x in (6.0, 15.5, 21.0, 25.5) for y in (42, 47, 52, 57, 63)])
# ground pins that the bus would otherwise fence in: straight to a via, drawn before routing
x, y = bd.pad("U5", 7); bd.track("GND", [(x, y), (x, 2.6)], 0.25)
x, y = bd.pad("J1", 3); bd.track("GND", [(x, y), (x, 5.0)], 0.5); bd.via("GND", (x, 5.0), (x, 4.0))
x, y = bd.pad("U3", 2); bd.track("GND", [(x, y), (x, 63.6)], 0.3); bd.via("GND", (x, 63.6))
for q in bd.fps["J1"].Pads():
    if q.GetNumber() == "3":
        q.SetZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)   # soldered by hand
for k, w in ((1, "3V3"), (2, "SDA"), (3, "GND"), (4, "SCL")):
    x, y = bd.pad("J1", k); bd.text(w, x, y + 2.3, 0.8, True)
bd.text("brim v3 probe A", 12.0, 45.0, 1.2, True); bd.text("PROTOTYPE - NOT FOR SALE", 13.5, 48.5, 0.9, True)
bd.save()

R = Router(bd, [I2, B], {V: 0.3}, no_via=box(3, 6.2, 35, 14.4).union(box(3, 17.6, 35, 37.4)).union(box(3, 39.5, 35, 65.5)).union(box(3, 67.4, 35, 76)),
           no_track={B: box(27.0, 13.4, 33.5, 73.4), I2: box(27.4, 13.4, 33.5, 73.4)}, lcost=[1.3, 1.0])
R.run([V, "SDA", "SCL"])
bd.save()
# ground vias: beside every ground pad of a part, then the top band
spots = []
for f in bd.b.GetFootprints():
    if not f.GetReference().startswith("E"):
        for p in f.Pads():
            if p.GetNetname() == "GND":
                x, y = xy(p.GetPosition()); spots += [(x + dx, y + dy) for r in (0.9, 1.2, 1.5) for dx, dy in ((0, -r), (r, 0), (-r, 0), (0, r))]
top = [q for q in spots if q[1] < 5.7] + [(x, y) for y in (1.6, 3.4, 5.1) for x in np.arange(2, 37, 2.8)]
gaps = [(x, y) for y in (6.2, 15.0, 15.9, 17.0, 38.4, 66.5) for x in np.arange(4.0, 35.0, 0.5)]
print("ground vias:", stitch(bd, "GND", top, None), "+",
      sum(stitch(bd, "GND", gaps, None, near=lambda q, g=g: g.buffer(-0.35).contains(q)) and 1 for _, _, g in islands(bd.b)))
label_parts(bd)
bd.save()
finish_copper(bd)
