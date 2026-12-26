#!/usr/bin/env python3
"""Does the real board fit the real case? Takes the outline and the parts from the KiCad board (not the simplified ellipse in
squeeze_unit.py) and measures them against the base and the chassis. Exits 1 on any failure.

    python3 squeeze/hardware/mech/check_board_fit.py [board.kicad_pcb]
"""
import math
import os
import sys

import cadquery as cq
import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import squeeze_unit as U  # noqa: E402

GAP = 0.3                                                      # prints and the routed edge are each +-0.2 mm
HIGH = {"U1": 2.4, "J4": 3.0}                                             # everything else: LOW. J1 (USB-C) sits in its pocket: check_build.py
LOW = 1.5
b = pcbnew.LoadBoard(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "kicad", "squeeze.kicad_pcb"))
bad = 0


def prism(grow, z0, z1):
    """The board without its LED tab (snapped off), grown on every side."""
    o = pcbnew.SHAPE_POLY_SET(); b.GetBoardPolygonOutlines(o)
    line = o.Outline(0)
    pts = [(line.CPoint(i).x / 1e6 - 100, line.CPoint(i).y / 1e6 - 100) for i in range(line.PointCount())]
    pts = [p for p in pts if p[1] > -U.PCB_B - 1e-3]
    poly = pcbnew.SHAPE_POLY_SET(); poly.NewOutline()
    for x, y in pts:
        poly.Append(int(x * 1e6), int(y * 1e6))
    if grow:
        poly.Inflate(int(grow * 1e6), 32)
    line, keep = poly.Outline(0), []
    for i in range(line.PointCount()):                           # a point every 0.4 mm or at a corner is enough
        p = (line.CPoint(i).x / 1e6, -line.CPoint(i).y / 1e6)
        if not keep or abs(p[0] - keep[-1][0]) + abs(p[1] - keep[-1][1]) > 0.4:
            keep.append(p)
    return cq.Workplane("XY").polyline(keep).close().extrude(z1 - z0).translate((0, 0, z0))


def check(what, ok, info):
    global bad
    bad += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {what:58s} {info}", flush=True)


def common(a, c):
    return sum(s.Volume() for s in a.intersect(c).vals() if hasattr(s, "Volume"))


case = {"base": U.base(), "chassis": U.chassis()}
z0, z1 = U.Z_PCB, U.Z_PCB + U.PCB_T
for n, s in case.items():
    near = common(s.intersect(U.slab(z0 - 1, z1 + 1)), prism(GAP, z0, z1))
    check(f"board outline {GAP} mm clear of the {n}", near < 0.01, f"overlap {common(s, prism(0, z0, z1)):.1f} mm3 as drawn" if near >= 0.01 else "")
hit, n = [], 0
for f in b.GetFootprints():
    r = f.GetReference()
    if r in ("D1", "J5", "J2", "J1") or r.startswith("TP") or f.GetCourtyard(pcbnew.B_Cu if f.IsFlipped() else 0).OutlineCount() == 0:
        continue
    n += 1
    q = f.GetCourtyard(pcbnew.B_Cu if f.IsFlipped() else 0).BBox(); g = 0.25 - GAP                 # courtyard margin -> part + GAP
    x0, x1, y0, y1 = q.GetLeft() / 1e6 - 100 + g, q.GetRight() / 1e6 - 100 - g, q.GetTop() / 1e6 - 100 + g, q.GetBottom() / 1e6 - 100 - g
    h = HIGH.get(r, LOW)
    part = cq.Workplane("XY").box(x1 - x0, y1 - y0, h + GAP, centered=(True, True, False)).translate(((x0 + x1) / 2, -(y0 + y1) / 2, z0 - h - GAP if f.IsFlipped() else z1))
    for k, s in case.items():
        if common(s, part) > 0.001:
            hit.append(f"{r} at the {k}")
check(f"{n} parts {GAP} mm clear of the case", not hit, ", ".join(hit))
# the ledges under the board's edge: no solder joint or underside pad on them
near = []
for f in b.GetFootprints():
    for p in f.Pads():
        q = p.GetPosition(); x, y = q.x / 1e6 - 100, 100 - q.y / 1e6
        if not (p.GetDrillSize().x or p.IsOnLayer(pcbnew.B_Cu)) or y > U.PCB_B:                  # the LED tab is snapped off
            continue
        r = max(p.GetSize().x, p.GetSize().y) / 2e6 + 0.3
        dot = cq.Workplane("XY").center(x, y).circle(r).extrude(U.SOLDER).translate((0, 0, z0 - U.SOLDER))
        if common(case["base"], dot) > 0.001:
            near.append(f"{f.GetReference()}.{p.GetNumber()}")
j1 = b.FindFootprintByReference("J1").GetPosition()
check("USB-C socket is in the middle, over its pocket", abs(j1.x / 1e6 - 100) < 0.005 and abs(j1.y / 1e6 - 100) < 0.005, "")
want = {"F1": 0, "R12": 1, "R13": 2, "D2": 3, "D3": 4, "R20": 5, "R21": 6}
off = [r for r, i in want.items() if math.hypot(b.FindFootprintByReference(r).GetPosition().x / 1e6 - 100 - U.UNDER[i][0],
                                                100 - b.FindFootprintByReference(r).GetPosition().y / 1e6 - U.UNDER[i][1]) > 0.15]
check("parts under the board are where the case design has them", not off, " ".join(off))
check("solder under the board clear of the base", not near, ", ".join(near))
print("\nthe board fits" if not bad else f"\n{bad} failure(s)")
sys.exit(1 if bad else 0)
