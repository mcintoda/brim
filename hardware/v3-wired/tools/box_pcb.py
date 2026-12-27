#!/usr/bin/env python3
"""Lay out and route the v3 box board (2 layers, 34 x 62 x 1.6 mm, every part on the front).
    python3 hardware/v3-wired/tools/box_pcb.py [--place]      --place: placement only, print the pads

Module on top with its antenna over bare board, away from the cells; power down the left, cable and cell wires at the bottom."""
import math
import sys

import box_sch  # noqa: F401  fills sch.PARTS
from pcb import *  # noqa: F401,F403
from islands import islands

W, H, RC = 34.0, 62.0, 2.0
arc = lambda cx, cy, a0: [(cx + RC * math.cos(math.radians(a0 + 15 * i)), cy + RC * math.sin(math.radians(a0 + 15 * i))) for i in range(7)]
bd = Board("brim_box", 2, 1.6)
bd.outline(arc(RC, RC, 180) + arc(W - RC, RC, 270) + arc(W - RC, H - RC, 0) + arc(RC, H - RC, 90))
for i, (x, y) in enumerate(((3.5, 3.5), (30.5, 3.5), (3.5, 58.5), (30.5, 58.5))):
    bd.hole(x, y, 2.2, f"H{i + 1}")
PLACE = {
    "U1": (20, 10.25, 0), "C17": (7.5, 10.7, 270), "C18": (10, 10.5, 270), "R9": (30, 8, 0), "C19": (30, 10, 0),
    "TP3": (31.5, 13, 0), "TP5": (31.5, 16, 0), "TP6": (31.5, 19, 0), "TP2": (31.5, 22, 0), "TP4": (2.3, 17, 0), "TP1": (2.3, 24, 0),
    "SW1": (17, 27, 0), "C23": (17, 31.5, 0), "R44": (21, 31.5, 0), "D1": (22.7, 27, 0),
    "R33": (26.5, 25.4, 0), "R34": (26.5, 27, 0), "R35": (26.5, 28.6, 0), "BZ1": (30, 36, 0), "R31": (26.5, 34.5, 0), "R32": (26.5, 37.5, 0),
    "U8": (8.5, 33, 180), "L2": (4.3, 33, 90), "R40": (12, 31.5, 0), "C15": (8.2, 28.9, 0), "C13": (8.2, 26.5, 0),
    "C14": (8.2, 37.5, 0), "C22": (8.2, 39.6, 0), "R7": (13, 36.5, 0), "R8": (13, 38, 0), "C16": (13, 39.5, 0), "TP7": (2.3, 40.5, 0),
    "Q2": (6.5, 43.3, 270), "BT1": (4, 51.9, 90), "R18": (22, 41, 0), "R19": (22, 42.6, 0),
    "R41": (13, 45.5, 270), "R42": (17, 45.5, 270), "R43": (21, 45.5, 270), "D2": (17, 48.9, 90), "J2": (17, 55, 0),
}
for r, (x, y, a) in PLACE.items():
    bd.place(r, x, y, a)
assert set(PLACE) == {p["ref"] for p in sch.PARTS if not p["ref"].startswith("#")}, "every part placed"
if "--place" in sys.argv:
    bd.save()
    for r, f in sorted(bd.fps.items()):
        if r in PLACE:
            print(r, " ".join(f"{p.GetNumber()}:{p.GetNetname()}({xy(p.GetPosition())[0]:.1f},{xy(p.GetPosition())[1]:.1f})" for p in f.Pads() if p.GetNumber() and (r != "U1" or p.GetNetname() not in ("", "GND")) and p.GetNetname())[:700])
    sys.exit()

for f in bd.b.GetFootprints():                             # the two pegs near the antenna are plastic: bare holes are fine there
    for z in f.Zones():
        z.SetDoNotAllowPads(False)
    for g in f.GraphicalItems():
        if g.GetClass() == "MTEXT" and g.GetLayer() == pcbnew.F_SilkS:
            g.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8))); g.SetTextThickness(mm(0.12))
V3, VB = "+3V3", "VBAT"
# power copper on the front: cells -> Q2 -> VBAT -> converter -> +3V3 -> module
bd.zone(V3, F, [(4.4, 8.1), (13.3, 8.1), (13.3, 8.9), (10.6, 8.9), (10.6, 10.3), (6.5, 10.3), (6.5, 13.0), (8.2, 14.7), (8.2, 30.6), (7.75, 31.05), (7.75, 32.12), (6.85, 32.12), (6.85, 30.9), (4.4, 30.9)], prio=2)
bd.zone(VB, F, [(6.85, 33.88), (7.75, 33.88), (7.75, 35.1), (9.25, 35.1), (9.25, 33.88), (10.15, 33.88), (10.15, 35.6), (9.75, 36.0), (8.1, 36.0), (8.1, 40.8), (6.4, 40.8), (6.4, 43.0), (4.4, 43.0), (4.4, 35.2), (6.85, 35.2)], prio=2)
for n, pin, pad in (("LX1", 9, 1), ("LX2", 7, 2)):
    x, y = bd.pad("U8", pin); bd.track(n, [(x, y), (4.3, y)], 0.3, F)
a, c = bd.pad("BT1", 2), bd.pad("Q2", 3)
bd.track("BATT_IN", [a, (a[0], c[1] + c[0] - a[0]), c], 0.8, F)
bd.via("GND", (8.5, 32.5), (8.5, 33.5))
x, y = max((xy(q.GetPosition()) for q in bd.fps["U1"].Pads()), key=lambda q: q[1] - q[0])     # corner ground pad that the signals fence in
bd.track("GND", [(x, y), (x, 21.5)], 0.3, F); bd.via("GND", (x, 21.5))
for l in (F, B):
    z = bd.zone("GND", l, [(0.5, 5.8), (W - 0.5, 5.8), (W - 0.5, H - 0.5), (0.5, H - 0.5)], clr=0.2)
for q in bd.fps["BT1"].Pads():
    if q.GetNumber() == "1":
        q.SetZoneConnection(pcbnew.ZONE_CONNECTION_THERMAL)
bd.text("brim v3 box A", 24.5, 48.0, 1.0); bd.text("+ RED", 4.9, 49.6, 0.8); bd.text("- BLACK", 4.6, 54.2, 0.8); bd.text("2 x AA", 4.6, 55.7, 0.8)
for (x, y), w in zip([bd.pad("J2", k) for k in (1, 2, 3, 4)], ("3V3", "SDA", "GND", "SCL")):
    bd.text(w, x, y + 4.5, 0.8, rot=90)
for k, w in (("TP3", "EN"), ("TP4", "IO0"), ("TP5", "D+"), ("TP6", "D-"), ("TP2", "GND"), ("TP1", "3V3"), ("TP7", "VBAT")):
    x, y = bd.pad(k, 1); bd.text(w, x + 0.3 if x < 9 else x - 1.5 - 0.35 * len(w), y + (1.6 if x < 9 else 0), 0.8)
bd.text("PROTOTYPE", 28.2, 50.4, 0.8); bd.text("NOT FOR SALE", 28.2, 51.8, 0.8)
bd.save()

ant = box(0, 0, W, 5.9)
nets = ["CFG3", "PROBE_3V3", "SDA_C", "SCL_C", "SENSE_3V3", "SDA", "SCL", "VBAT_SENSE", "PIEZO_A", "PIEZO_B", "BUZ_A", "BUZ_B", "LED_R", "LED_G", "LED_B",
        "LED_R_IO", "LED_G_IO", "LED_B_IO", "BTN_N", "EN", "IO0", "USB_DP", "USB_DN", V3, VB]
R = Router(bd, [F, B], {V3: 0.3, VB: 0.3, "PROBE_3V3": 0.3}, hub_zones=(V3, VB), no_via=ant, no_track={F: ant, B: ant}, lcost=[1.0, 1.4])
R.run(nets)
bd.save()
spots = []
for f in bd.b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname() == "GND" and f.GetReference() != "U1":
            x, y = xy(p.GetPosition()); spots += [(x + dx, y + dy) for r in (0.8, 1.1, 1.4) for dx, dy in ((0, -r), (r, 0), (-r, 0), (0, r))]
spots += [(20 + dx, 11.6 + dy) for dx in (-0.8, 0.8) for dy in (-0.8, 0.8)]
power = unary_union([poly_of(z.Outline()) for z in bd.b.Zones() if z.GetNetname() in (V3, VB)]).buffer(0.2)
grid = [(x, y) for y in np.arange(7.0, 61.5, 4.0) for x in np.arange(1.2, 33.5, 4.5)]
print("ground vias:", stitch(bd, "GND", [q for q in spots + grid if not power.contains(Point(*q))], None))
fine = [(x, y) for y in np.arange(6.6, 61.3, 0.2) for x in np.arange(1.0, 33.0, 0.2)]
for _, _, g in islands(bd.b):
    stitch(bd, "GND", [q for q in fine if g.buffer(-0.25).contains(Point(*q))], None, clr=0.16, limit=2)
label_parts(bd, hide=("TP1", "TP2", "TP3", "TP4", "TP5", "TP6", "TP7", "BT1"))
bd.save()
finish_copper(bd)
