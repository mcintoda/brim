#!/usr/bin/env python3
"""Can JLCPCB make and assemble this board? Measures the board against the limits on jlcpcb.com/capabilities (read
2026-12-21: 4 layers, 1 oz). --stock also asks JLC's parts list for live stock of every BOM line.

    python3 squeeze/hardware/tools/check_dfm.py [--stock]
"""
import csv
import itertools
import json
import math
import os
import re
import subprocess
import sys
import zipfile

import pcbnew

HW = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
b = pcbnew.LoadBoard(os.path.join(HW, "kicad", "squeeze.kicad_pcb"))
MM = 1e6
fails = 0
LAYERS = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)


def check(what, ok, info=""):
    global fails
    fails += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {what:66} {info}")


tracks = [t for t in b.GetTracks() if t.GetClass() != "PCB_VIA"]
vias = [t for t in b.GetTracks() if t.GetClass() == "PCB_VIA"]
pads = [(f.GetReference(), p) for f in b.GetFootprints() for p in f.Pads()]
smd = [(r, p) for r, p in pads if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and (p.IsOnLayer(pcbnew.F_Cu) or p.IsOnLayer(pcbnew.B_Cu))]
side = lambda p: pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu  # noqa: E731
holes = [(r, p) for r, p in pads if p.GetDrillSize().x]


def hit(a, c, mm_):
    return pcbnew.SHAPE.Collide(a, c, int(mm_ * MM))


def gap(a, c, limit=2.0):
    """Distance between two shapes, mm (limit if farther)."""
    lo, hi = 0.0, limit
    if hit(a, c, 0):
        return 0.0
    if not hit(a, c, limit):
        return limit
    while hi - lo > 0.002:
        m = (lo + hi) / 2
        lo, hi = (lo, m) if hit(a, c, m) else (m, hi)
    return hi


def close(a, c, mm_):
    """Bounding boxes within mm_ of each other."""
    x, y = a.GetBoundingBox(), c.GetBoundingBox()
    g = int(mm_ * MM)
    return (x.GetLeft() - g < y.GetRight() and y.GetLeft() - g < x.GetRight()
            and x.GetTop() - g < y.GetBottom() and y.GetTop() - g < x.GetBottom())


def hole_shape(p):
    d, c = p.GetDrillSize(), p.GetPosition()
    if d.x == d.y:
        return pcbnew.SHAPE_CIRCLE(c, d.x // 2)
    half, w = abs(d.x - d.y) // 2, min(d.x, d.y)
    v = pcbnew.VECTOR2I(half, 0) if d.x > d.y else pcbnew.VECTOR2I(0, half)
    a = p.GetOrientation().AsRadians()
    v = pcbnew.VECTOR2I(int(v.x * math.cos(a) + v.y * math.sin(a)), int(-v.x * math.sin(a) + v.y * math.cos(a)))
    return pcbnew.SHAPE_SEGMENT(c - v, c + v, w)


# ---- copper and holes
w = min(t.GetWidth() for t in tracks) / MM
check("track width >= 0.10 mm", w >= 0.10, f"{w:.2f} mm (spacing 0.15 mm: drc.py)")
check("via hole >= 0.20 mm and via >= 0.45 mm (no surcharge)", all(v.GetDrillValue() >= 0.2 * MM and v.GetWidth() >= 0.45 * MM for v in vias),
      f"{len(vias)} vias, smallest {min(v.GetDrillValue() for v in vias) / MM:.2f} / {min(v.GetWidth() for v in vias) / MM:.2f} mm")
pth = [(r, p) for r, p in holes if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
ring = min(((min(p.GetSize().x - p.GetDrillSize().x, p.GetSize().y - p.GetDrillSize().y) / 2 / MM), r) for r, p in pth)
check("ring around plated pad holes >= 0.15 mm (0.20 recommended)", ring[0] >= 0.15, f"{ring[0]:.2f} mm at {ring[1]}")
vh = min((gap(pcbnew.SHAPE_CIRCLE(x.GetPosition(), x.GetDrillValue() // 2), pcbnew.SHAPE_CIRCLE(y.GetPosition(), y.GetDrillValue() // 2)))
         for x, y in itertools.combinations(vias, 2) if (x.GetPosition() - y.GetPosition()).EuclideanNorm() < 1.5 * MM)
check("via hole to via hole >= 0.20 mm", vh >= 0.2, f"{vh:.2f} mm")
for kind, lim, attr in (("plated", 0.28, pcbnew.PAD_ATTRIB_PTH), ("unplated", 0.20, pcbnew.PAD_ATTRIB_NPTH)):
    m = (9, "")
    for r, p in holes:
        if p.GetAttribute() != attr:
            continue
        for t in tracks + vias:
            if attr == pcbnew.PAD_ATTRIB_PTH and t.GetNetCode() == p.GetNetCode():
                continue
            for l in LAYERS:
                if t.IsOnLayer(l):
                    m = min(m, (gap(hole_shape(p), t.GetEffectiveShape(l)), f"{r}.{p.GetNumber()} - {t.GetNetname()}"))
    check(f"{kind} pad hole to other tracks >= {lim} mm", m[0] >= lim, f"{m[0]:.2f} mm ({m[1]})")

# ---- outline
# antenna on the module: nothing metal on any layer in its strip at the back edge
import gen_pcb as G  # noqa: E402
ax0, ay0, ax1, ay1 = (int((100 + v) * MM) for v in G.ANTENNA)
strip = pcbnew.SHAPE_POLY_SET(); strip.NewOutline()
for x, y in ((ax0, ay0), (ax1, ay0), (ax1, ay1), (ax0, ay1)):
    strip.Append(x, y)
metal = [t.GetNetname() for t in tracks + vias if t.GetEffectiveShape(t.GetLayer() if t in tracks else pcbnew.F_Cu).Collide(strip.Outline(0), 0)]
metal += [f"{f.GetReference()}.{p.GetNumber()}" for f in b.GetFootprints() for p in f.Pads()
          if p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH and p.GetEffectiveShape().Collide(strip.Outline(0), 0)]
for z in b.Zones():
    if not z.GetIsRuleArea():
        for lay in z.GetLayerSet().Seq():
            q = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(lay)); q.BooleanIntersection(strip, pcbnew.SHAPE_POLY_SET.PM_FAST)
            if q.Area() > 1e6:
                metal.append(f"{z.GetNetname()} pour {b.GetLayerName(lay)}")
u1 = b.FindFootprintByReference("U1").GetPosition()
check("antenna area of the module: no copper on any layer", not metal and abs(u1.y / MM - 100 - (ay1 / MM - 100 + 2.88)) < 0.05, " ".join(metal[:5]) or f"{(ax1 - ax0) / MM:.0f} x {(ay1 - ay0) / MM:.1f} mm")
edges = [d for d in b.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
e = min(gap(t.GetEffectiveShape(t.GetLayer() if t in tracks else pcbnew.F_Cu), d.GetEffectiveShape()) for t in tracks + vias for d in edges
        if close(t, d, 1))
check("copper to routed edge >= 0.20 mm", e >= 0.2, f"{e:.2f} mm")
ends = {}
for d in edges:
    for p in (d.GetStart(), d.GetEnd()):
        ends[(round(p.x / 2000), round(p.y / 2000))] = ends.get((round(p.x / 2000), round(p.y / 2000)), 0) + 1
check("outline is one closed line", all(n == 2 for n in ends.values()), f"{len(edges)} segments")
mb = sorted((p.GetPosition().x / MM, p.GetDrillSize().x / MM) for r, p in holes if r == "MB1")
neck = [d for d in edges if abs(d.GetStart().x - d.GetEnd().x) < 1000 and 82.5 < max(d.GetStart().y, d.GetEnd().y) / MM < 84]
xs = sorted({round(d.GetStart().x / MM, 2) for d in neck})
webs = [x1[0] - x0[0] - x0[1] for x0, x1 in zip(mb, mb[1:])]
check("LED tab neck >= 5 mm, holes 0.5-0.8 mm with 0.2-0.3 mm between", len(xs) == 2 and xs[1] - xs[0] >= 5
      and all(0.19 < x < 0.31 for x in webs) and all(0.5 <= d <= 0.8 for _, d in mb), f"neck {xs[-1] - xs[0]:.1f} mm, {len(mb)} holes, webs {min(webs):.2f}-{max(webs):.2f}")

wire = {"J2": (0.9, 1.5)}
small = [r for r, p in pads if r in wire and (p.GetDrillSize().x / MM < wire[r][0] - 1e-6 or p.GetSize().x / MM < wire[r][1] - 1e-6)]
check("wire holes: servo 0.9, LED 0.6 mm", not small, " ".join(small) or "pads 1.5 / 1.2 mm")

# ---- soldering
s = min((min(p.GetSize().x, p.GetSize().y) / MM, r) for r, p in smd)
check("SMD pads >= 0.25 mm", s[0] >= 0.25, f"{s[0]:.2f} mm at {s[1]}")
near = [(gap(p.GetEffectiveShape(side(p)), q.GetEffectiveShape(side(q))), f"{r}.{p.GetNumber()} - {s_}.{q.GetNumber()}")
        for (r, p), (s_, q) in itertools.combinations(smd, 2) if p.GetNetCode() != q.GetNetCode() and side(p) == side(q)
        and close(p, q, 0.4)]
m = min(near)
check("solder mask between pads >= 0.10 mm", m[0] >= 0.10, f"{m[0]:.2f} mm at {m[1]}")
bad = []
for v in vias:
    c = pcbnew.SHAPE_CIRCLE(v.GetPosition(), v.GetDrillValue() // 2)
    for r, p in smd:
        if (r, p.GetNumber()) != ("U3", "7") and p.GetSize().x * p.GetSize().y / MM ** 2 < 2.0 and hit(p.GetEffectiveShape(side(p)), c, 0):
            bad.append(f"{r}.{p.GetNumber()}")
check("no open via holes in solder pads (thermal pads excepted)", not bad, " ".join(bad))
fps = [f for f in b.GetFootprints() if any(r == f.GetReference() for r, _ in smd)]
m = (9, "")
for f, g in itertools.combinations(fps, 2):
    if f.IsFlipped() == g.IsFlipped() and close(f, g, 0.5):
        for p, q in itertools.product(f.Pads(), g.Pads()):
            if p.IsOnLayer(side(q)) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH != q.GetAttribute() and close(p, q, 1):
                m = min(m, (gap(p.GetEffectiveShape(side(q)), q.GetEffectiveShape(side(q))), f"{f.GetReference()} - {g.GetReference()}"))
check("parts >= 0.25 mm apart (pad to pad)", m[0] >= 0.25, f"{m[0]:.2f} mm at {m[1]}")
under = sorted(f.GetReference() for f in fps if f.IsFlipped())
check("underside: only the USB-C socket and the parts of its input", under == ["D2", "D3", "F1", "J1", "J5", "R12", "R13"], f"{len(fps) - len(under)} parts on top, {len(under)} below: two-sided assembly")
check("board is 1.6 mm thick", b.GetDesignSettings().GetBoardThickness() == 1.6 * MM)
txt = [t for t in b.GetDrawings() if t.GetClass() in ("PCB_TEXT", "PTEXT")]
check("board labels >= 0.8 mm high, strokes >= 0.15 mm", all(t.GetTextHeight() >= 0.8 * MM and t.GetTextThickness() >= 0.15 * MM for t in txt), f"{len(txt)} labels")

# Thermal relief: how much of the ring 0.12 mm outside each GND pad is copper (pour, tracks, vias), on every pour layer
import gen_pcb as G  # noqa: E402
gnd = {l: pcbnew.SHAPE_POLY_SET() for l in LAYERS}
for z in b.Zones():
    if not z.GetIsRuleArea() and z.GetNetname() == "GND":
        gnd[z.GetLayer()].BooleanAdd(z.GetFilledPolysList(z.GetLayer()), pcbnew.SHAPE_POLY_SET.PM_FAST)
gt = [t for t in b.GetTracks() if t.GetNetname() == "GND"]


def ring(p, l):
    """(share of the ring that is copper, number of separate bridges, their width together in mm)"""
    q = pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(q, l, int(0.12 * MM), 5000)
    o, on = q.Outline(0), []
    ts = [t for t in gt if t.IsOnLayer(l) and close(t, p, 0.2)]
    copper = lambda v: gnd[l].Contains(v) or any(t.HitTest(v) for t in ts)  # noqa: E731
    for i in range(o.PointCount()):
        a, c = o.CPoint(i), o.CPoint((i + 1) % o.PointCount())
        n = max(1, round(math.hypot(c.x - a.x, c.y - a.y) / 20000))
        on += [copper(pcbnew.VECTOR2I(int(a.x + (c.x - a.x) * k / n), int(a.y + (c.y - a.y) * k / n))) for k in range(n)]
    n = sum(x and not y for x, y in zip(on, on[1:] + on[:1])) or (1 if all(on) else 0)
    return sum(on) / len(on), n, o.Length() / MM * sum(on) / len(on)


full, loose, n, seen, least = [], [], 0, set(), 9
for r, p in pads:
    if p.GetNetname() != "GND" or (r, p.GetNumber()) in G.SOLID_PADS or p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
        continue
    key = (r, p.GetPosition().x, p.GetPosition().y)
    if key in seen:
        continue
    seen.add(key); n += 1
    ls = [l for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.B_Cu) if p.IsOnLayer(l)]
    got = [ring(p, l) for l in ls]
    if max(g[0] for g in got) > 0.7:
        full.append(f"{r}.{p.GetNumber()} {max(g[0] for g in got):.0%}")
    least = min(least, sum(g[2] for g in got))
    if sum(g[2] for g in got) < 0.19:
        loose.append(f"{r}.{p.GetNumber()}")
    if "-v" in sys.argv:
        print("     ", r, p.GetNumber(), [f"{g[0]:.0%} {g[1]}" for g in got])
check("thermal relief on every GND pad (heat and 2 A pads excepted)", not full, " ".join(full) or f"{n} pads")
check("relieved pads keep 0.2 mm or more of copper to ground", not loose, " ".join(loose) or f"least {least:.2f} mm")

# ---- the order files
z = zipfile.ZipFile(os.path.join(HW, "fab", "squeeze-gerbers.zip")); names = z.namelist()
want = ("F_Cu", "In1_Cu", "In2_Cu", "B_Cu", "F_Mask", "B_Mask", "F_Silkscreen", "F_Paste", "B_Paste", "Edge_Cuts", "-PTH.drl", "NPTH.drl")
check("gerber zip: all layers and both drill files", all(any(k in n and z.getinfo(n).file_size > 200 for n in names) for k in want), f"{len(names)} files")
hits = {n: len(re.findall(r"^X[-\d.]+Y[-\d.]+", z.read(n).decode(), re.M)) for n in names if n.endswith(".drl")}
exp = {"PTH": len(vias) + len(pth), "NPTH": len(holes) - len(pth)}
got = {k: next(v for n, v in hits.items() if n.endswith(f"-{k}.drl")) for k in exp}
check("drill files are up to date (hole count matches the board)", got == exp, f"plated {got['PTH']}/{exp['PTH']}, unplated {got['NPTH']}/{exp['NPTH']}")
bom = list(csv.DictReader(open(os.path.join(HW, "fab", "bom_jlc.csv"))))
cpl = list(csv.DictReader(open(os.path.join(HW, "fab", "cpl_jlc.csv"))))
empty = [f.GetReference() for f in fps if f.GetAttributes() & pcbnew.FP_EXCLUDE_FROM_BOM and not f.GetReference().startswith("TP")]
br = sorted(r for x in bom for r in x["Designator"].split(","))
pos = {f.GetReference(): f.GetPosition() for f in b.GetFootprints()}
off = [c["Designator"] for c in cpl if abs(float(c["Mid X"][:-2]) - pos[c["Designator"]].x / MM) > 0.01 or abs(-float(c["Mid Y"][:-2]) - pos[c["Designator"]].y / MM) > 0.01]
check("BOM, placement file and board list the same parts", br == sorted(c["Designator"] for c in cpl) == sorted(f.GetReference() for f in fps if not f.GetReference().startswith("TP") and f.GetReference() not in empty) and not off,
      f"{len(br)} parts, left empty: {' '.join(empty) or 'none'} {' '.join(off)}")
nol = [x["Designator"] for x in bom if not x["LCSC Part #"]]
check("every BOM line has a JLC part number", not nol, " ".join(nol) or f"{len(bom)} lines")

if "--stock" in sys.argv:
    print()
    for x in bom:
        code, need = x["LCSC Part #"], 2 * len(x["Designator"].split(","))
        r = subprocess.run(["curl", "-s", "-m", "30", "-X", "POST", "-H", "content-type: application/json", "-A", "Mozilla/5.0",
                            "https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList",
                            "-d", json.dumps({"keyword": code, "currentPage": 1, "pageSize": 5})], capture_output=True, text=True).stdout
        try:
            c = next(c for c in json.loads(r)["data"]["componentPageInfo"]["list"] if c["componentCode"] == code)
            check(f"stock {code} {x['Comment'][:34]}", c["stockCount"] > max(100, 10 * need),
                  f"{c['stockCount']:>9}  {c['componentModelEn']}  {'basic' if c['componentLibraryType'] == 'base' else 'extended'}")
        except Exception as err:  # noqa: BLE001
            check(f"stock {code} {x['Comment'][:34]}", False, f"no answer ({type(err).__name__})")
print(f"\n{fails} failure(s)" if fails else "\nall manufacturing checks pass")
sys.exit(1 if fails else 0)
