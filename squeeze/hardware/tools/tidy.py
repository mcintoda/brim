#!/usr/bin/env python3
"""Redraw the tracks neatly (tidy.cpp does the work): 45 degree steps, no acute corners, no needless jogs, square or
corner entry into pads. Parts and connections stay; a via may shift up to 1.5 mm and a
small resistor or capacitor up to 0.4 mm per pass, if that saves bends. Then widen.py and drc.py; check_tracks.py measures the result.

    python3 squeeze/hardware/tools/tidy.py [passes]      TIDY_ONLY=NET,NET redraws only those nets
"""
import os
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(HERE, "..", "kicad", "squeeze.kicad_pcb")
LAY = [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu]
MM = 1e6
NO_TRACKS = [(-11.1, 7.6, -2.1, 13.5)]     # top layer, under the USB-C's metal shell (ground): only solder mask between them


def export(b):
    o, seen = [], set()
    mask = lambda it: sum(1 << i for i, l in enumerate(LAY) if it.IsOnLayer(l))  # noqa: E731
    for f in b.GetFootprints():
        for p in f.Pads():
            c, s, m = p.GetPosition(), p.GetSize(), mask(p)
            net = p.GetNetname() or "-"
            if (key := (c.x, c.y, s.x, net)) in seen:                    # USB-C: A and B contacts share a pad
                continue
            seen.add(key)
            d = p.GetDrillSize()
            if d.x and p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                o.append(f"SHAPE - 15 0.25 0 {d.x / 2 / MM} 1 {c.x / MM} {c.y / MM}")
                continue
            if not m:
                continue
            w, h = (s.x, s.y) if round(p.GetOrientationDegrees()) % 180 == 0 else (s.y, s.x)
            if p.GetShape() == pcbnew.PAD_SHAPE_CUSTOM:
                poly = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(poly, p.GetLayerSet().CuStack()[0], 0, 5000)
                q = poly.Outline(0)
                o.append(f"SHAPE {net} {m} 0.15 1 0 {q.PointCount()} " + " ".join(f"{q.CPoint(i).x / MM} {q.CPoint(i).y / MM}" for i in range(q.PointCount())))
            kind, r = "rect", 0.0
            if p.GetShape() == pcbnew.PAD_SHAPE_CIRCLE:
                kind, r = "round", w / 2
            elif p.GetShape() == pcbnew.PAD_SHAPE_ROUNDRECT:
                r = p.GetRoundRectCornerRadius()
            elif p.GetShape() == pcbnew.PAD_SHAPE_OVAL:
                r = min(w, h) / 2
            if not p.GetNetname():
                net = f"nc:{f.GetReference()}.{p.GetNumber()}"
            o.append(f"PAD {f.GetReference()}.{p.GetNumber() or 'x'} {net} {m} {kind} {c.x / MM} {c.y / MM} {w / MM} {h / MM} {r / MM}")
    for i, t in enumerate(b.GetTracks()):
        if t.GetClass() == "PCB_VIA":
            c = t.GetPosition()
            o.append(f"VIA via{i} {t.GetNetname()} {c.x / MM} {c.y / MM} {t.GetWidth() / MM}")
        else:
            a, c = t.GetStart(), t.GetEnd()
            if a != c:
                o.append(f"TRK {t.GetNetname()} {LAY.index(t.GetLayer())} {a.x / MM} {a.y / MM} {c.x / MM} {c.y / MM} {t.GetWidth() / MM}")
    for d in b.GetDrawings():
        if d.GetLayer() == pcbnew.Edge_Cuts:
            a, c = d.GetStart(), d.GetEnd()
            o.append(f"SHAPE - 15 -1 0 0 2 {a.x / MM} {a.y / MM} {c.x / MM} {c.y / MM}")
    for x0, y0, x1, y1 in NO_TRACKS:
        o.append(f"SHAPE - 1 0.0 1 0 4 {100 + x0} {100 + y0} {100 + x1} {100 + y0} {100 + x1} {100 + y1} {100 + x0} {100 + y1}")
    zones = list(b.Zones()) + [z for f in b.GetFootprints() for z in f.Zones()]
    for z in zones:
        if z.GetIsRuleArea() and (z.GetDoNotAllowTracks() or z.GetDoNotAllowCopperPour()):
            clr = 0.0 if z.GetDoNotAllowTracks() else -2          # -2: under the pressure sensor, only stubs straight out
            q = z.Outline().Outline(0)
            m = sum(1 << i for i, l in enumerate(LAY) if z.GetLayerSet().Contains(l))
            o.append(f"SHAPE - {m} {clr} 1 0 {q.PointCount()} " + " ".join(f"{q.CPoint(i).x / MM} {q.CPoint(i).y / MM}" for i in range(q.PointCount())))
    return "\n".join(o) + "\n"


def main():
    b = pcbnew.LoadBoard(PCB)
    exe = os.path.join(tempfile.gettempdir(), "squeeze_tidy")
    subprocess.run(["g++", "-O3", "-march=native", "-fopenmp", "-std=c++17", "-o", exe, os.path.join(HERE, "tidy.cpp")], check=True)
    r = subprocess.run([exe] + sys.argv[1:2], input=export(b), stdout=subprocess.PIPE, text=True, check=True)
    was = {f"via{i}": t for i, t in enumerate(b.GetTracks()) if t.GetClass() == "PCB_VIA"}
    for t in list(b.GetTracks()):
        if t.GetClass() != "PCB_VIA":
            b.Delete(t)
    for line in r.stdout.splitlines():
        n, l, *v = line.split()
        if n == "PART":
            f = b.FindFootprintByReference(l)
            f.SetPosition(f.GetPosition() + pcbnew.VECTOR2I(round(float(v[0]) * MM), round(float(v[1]) * MM)))
            q = f.GetPosition()
            print(f"moved {l} to ({q.x / MM - 100:.3f}, {q.y / MM - 100:.3f})")
            continue
        if n in was:
            was[n].SetPosition(pcbnew.VECTOR2I(round(float(l) * MM), round(float(v[0]) * MM)))
            continue
        x0, y0, x1, y1, w = map(float, v)
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(round(x0 * MM), round(y0 * MM))); t.SetEnd(pcbnew.VECTOR2I(round(x1 * MM), round(y1 * MM)))
        t.SetWidth(round(w * MM)); t.SetLayer(LAY[int(l)]); t.SetNet(b.FindNet(n)); b.Add(t)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(PCB)


if __name__ == "__main__":
    main()
