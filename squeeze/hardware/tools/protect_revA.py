#!/usr/bin/env python3
"""USB static protection (D2, D3) and thermal reliefs on the rev A board. Run once, then tidy.py and widen.py."""
import pcbnew
import gen_pcb as G
import parts as PT
from hand_fixes_revA import PCB, V, track, via

b = pcbnew.LoadBoard(PCB)
assert not b.FindFootprintByReference("D2"), "already done"
for ref in ("D2", "D3"):
    part = next(p for p in PT.PARTS if p["ref"] == ref)
    f = G.load(part["fp"]); f.SetReference(ref); f.SetValue(part["value"])
    b.Add(f)
    x, y, r = G.PLACE[ref]
    f.SetPosition(V(x, y)); f.SetOrientationDegrees(r)
    G.no_outline(f)
    f.Reference().SetVisible(False); f.Value().SetVisible(False)
    for p in f.Pads():
        if part["nets"].get(p.GetNumber()):
            p.SetNet(b.FindNet(part["nets"][p.GetNumber()]))
near = lambda p, x, y: abs(p.x / 1e6 - 100 - x) < 0.05 and abs(p.y / 1e6 - 100 - y) < 0.05  # noqa: E731
CUT = {"USB_DN": [((-16.22, 5.08), (-13.2, 8.1))],
       "VBUS_SENSE": [((-14.55, 4.72), (-14.55, 4.72)), ((-14.55, 4.72), (-14.55, 6.51)), ((-14.55, 4.72), (-5.81, -4.01))],
       "GND": [((-15.2, 5.34), (-15.2, 5.34)), ((-15.2, 5.34), (-15.2, 6.09))]}
gone = 0
for t in list(b.GetTracks()):
    for p, q in CUT.get(t.GetNetname(), []):
        if near(t.GetStart(), *p) and near(t.GetEnd(), *q) or near(t.GetStart(), *q) and near(t.GetEnd(), *p):
            b.Delete(t); gone += 1
            break
assert gone == 6, gone
IN2 = pcbnew.In2_Cu                                                                   # tidy.py redraws all of these
track(b, "USB_DN", [(-13.2, 8.1), (-13.6, 7.5), (-13.6, 5.3), (-15.0, 5.8), (-16.22, 5.08)], 0.2, IN2)
via(b, "USB_DN", -13.6, 5.3); track(b, "USB_DN", [(-13.6, 5.3), (-13.61, 4.47)], 0.2)
track(b, "USB_DP", [(-12.53, 2.92), (-12.53, 4.31)], 0.2)
via(b, "VBUS_SENSE", -14.95, 4.8); track(b, "VBUS_SENSE", [(-14.95, 4.8), (-14.95, 5.0), (-14.55, 5.4), (-14.55, 6.51)], 0.2)
track(b, "VBUS_SENSE", [(-14.95, 4.8), (-14.63, 4.8), (-5.81, -4.01)], 0.2, IN2)
track(b, "GND", [(-12.53, 5.01), (-12.53, 5.07), (-12.8, 5.34)], 0.3)             # R12's via
via(b, "GND", -14.3, 3.6); track(b, "GND", [(-14.31, 4.47), (-14.3, 3.6)], 0.3)
via(b, "GND", -15.95, 6.09); track(b, "GND", [(-15.2, 6.09), (-15.95, 6.09)], 0.2)                      # R15, out of the way
G.set_reliefs(b)
b.Save(PCB)
