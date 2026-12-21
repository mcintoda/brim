#!/usr/bin/env python3
"""Manufacturability edit of the routed rev A board. Run once, then drc.py and check_dfm.py.

U4 BMP280 (discontinued) -> BMP581, L2 -> FNR4030S, U2 pads 0.24 -> 0.25 mm, U3's ground via out of its solder pad, the LED tab on one 5.9 mm neck,
silkscreen text at least 0.8 mm high with 0.15 mm strokes.
"""
import pcbnew
import gen_pcb as G
import parts as PT
from hand_fixes_revA import PCB, V, mm, track, via

b = pcbnew.LoadBoard(PCB)
rel = lambda p: (p.x / 1e6 - 100, p.y / 1e6 - 100)
near = lambda p, q: abs(p[0] - q[0]) < 0.03 and abs(p[1] - q[1]) < 0.03


def swap(ref, rot):
    old = b.FindFootprintByReference(ref); part = next(p for p in PT.PARTS if p["ref"] == ref)
    new = G.load(part["fp"]); new.SetReference(ref); new.SetValue(part["value"])
    b.Add(new); new.SetPosition(old.GetPosition()); new.SetOrientationDegrees(rot)
    new.Reference().SetVisible(False); new.Value().SetVisible(False)
    for p in new.Pads():
        if part["nets"].get(p.GetNumber()):
            p.SetNet(b.FindNet(part["nets"][p.GetNumber()]))
    b.Delete(old)
    return new


assert b.FindFootprintByReference("U4").GetValue() == "BMP280", "already done"
u4, l2 = b.FindFootprintByReference("U4"), b.FindFootprintByReference("L2")
swap("L2", l2.GetOrientationDegrees())
new = swap("U4", 270)
new.SetPosition(V(-11.0, -11.6))
print("U4 pads:", {p.GetNumber(): tuple(round(v, 2) for v in rel(p.GetPosition())) for p in new.Pads()})

# tracks of the old U4 (everything with an end in this box, except the module-side SCL/SDA and the CHG area)
ends = {"+3V3": [(-11.33, -12.4), (-11.33, -11.9), (-11.33, -12.9), (-10.67, -11.3), (-12.19, -10.8), (-12.19, -11.03), (-12.4, -10.8)],
        "GND": [(-11.33, -10.8), (-12.55, -12.88), (-10.03, -10.8), (-9.67, -10.14)],
        "SCL": [(-9.6, -12.4), (-9.52, -12.32)], "SDA": [(-10.67, -12.4), (-10.67, -12.9)]}
for t in list(b.GetTracks()):
    pts = [rel(t.GetPosition())] if t.GetClass() == "PCB_VIA" else [rel(t.GetStart()), rel(t.GetEnd())]
    if any(near(p, q) for p in pts for q in ends.get(t.GetNetname(), [])):
        b.Delete(t)
W = 0.2
# Nothing under the 2 x 2 mm sensor body: every pad is left straight outwards
track(b, "+3V3", [(-9.91, -14.32), (-10.575, -13.655), (-11.42, -13.655), (-12.75, -12.325), (-12.75, -10.45), (-13.28, -9.92)], W)
track(b, "+3V3", [(-12.75, -11.85), (-11.76, -11.85)], W)                                         # 6 CSB
track(b, "+3V3", [(-13.28, -9.92), (-12.92, -9.92), (-12.6, -9.6), (-10.9, -9.6), (-10.5, -10.0), (-10.5, -10.84)], W)  # 10 VDD
track(b, "+3V3", [(-10.5, -10.4), (-9.9, -10.4), (-9.8, -10.5), (-9.8, -11.3), (-9.01, -11.3)], W)
track(b, "+3V3", [(-10.24, -11.35), (-9.85, -11.35), (-9.8, -11.3)], W)                              # 1 VDDIO
track(b, "SDA", [(-11.0, -12.36), (-11.0, -13.055), (-10.75, -13.305), (-9.055, -13.305), (-8.65, -12.9)], W)
track(b, "SCL", [(-10.24, -11.85), (-9.75, -11.85), (-9.42, -12.18), (-9.42, -12.32)], W)
via(b, "GND", -11.5, -12.85); track(b, "GND", [(-11.5, -12.36), (-11.5, -12.85)], W)                 # 5 SDO
via(b, "GND", -10.35, -12.83); track(b, "GND", [(-10.5, -12.36), (-10.5, -12.65), (-10.35, -12.83)], W)     # 3 VSS
track(b, "GND", [(-11.76, -11.35), (-12.12, -11.35), (-12.12, -10.75), (-11.9, -10.4), (-11.61, -10.11)], W)  # 7 INT
track(b, "GND", [(-11.5, -10.84), (-11.5, -10.4), (-11.61, -10.11)], W)                            # 8 VSS
track(b, "GND", [(-11.0, -10.84), (-11.0, -10.4), (-11.5, -10.4)], W)                              # 9 VSS

G.widen_pads(b.FindFootprintByReference("U2"))

# U3 pad 2: the via sat in the pad's end and would drain its solder
for t in list(b.GetTracks()):
    if t.GetClass() == "PCB_VIA" and near(rel(t.GetPosition()), (-4.4, -10.71)):
        b.Delete(t)
via(b, "GND", -4.6, -10.4); track(b, "GND", [(-4.4, -11.2), (-4.5, -10.7), (-4.6, -10.4)], 0.3)

# LED tab on one neck
for d in list(b.GetDrawings()):
    if d.GetLayer() == pcbnew.Edge_Cuts or d.GetClass() in ("PCB_TEXT", "PTEXT"):
        b.Delete(d)
b.Delete(b.FindFootprintByReference("MB1"))
G.add_outline(b); G.add_mouse_bites(b)
for t, x, y, s in G.SILK:
    tx = pcbnew.PCB_TEXT(b)
    tx.SetText(t); tx.SetPosition(V(x, y)); tx.SetLayer(pcbnew.F_SilkS)
    tx.SetTextSize(pcbnew.VECTOR2I(mm(s), mm(s))); tx.SetTextThickness(mm(0.15)); b.Add(tx)
b.Save(PCB)
b = pcbnew.LoadBoard(PCB); b.BuildConnectivity(); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); b.Save(PCB)
