#!/usr/bin/env python3
"""brim v2 AAA: the lower-cost case for 2 x AAA lithium cells (no Qi). See README.md in this folder.

Same outline, board size, O-ring and screws as v1 (hardware/mech/enclosure.py); deeper, with a lighter bracket.

    python3 hardware/v2-aaa/build.py   ->  out/{cup,plug,bracket}.step, .stl, out/cover.{step,dxf}, out/section.png, and the fit check
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mech"))
import cadquery as cq  # noqa: E402
import brand  # noqa: E402
import enclosure as E  # noqa: E402
import fit_and_render as F  # noqa: E402

# ---------------- cells and contacts (mm; PCB coordinates, y down from the antenna edge) ----------------
CELL_D, CELL_L = 10.5, 44.5                       # largest AAA / FR03 (Energizer L92: 9.5-10.5 x 43.3-44.5)
CELL_X = (13.4, 24.6)                             # side by side, 0.7 mm apart
CELL_Y0 = 46.5                                    # top end of the cells; bottom end at 91.0
CONTACT_L = 6.5                                   # room for a leaf contact at each end (part not chosen; board pads 8 x 5.8 mm)
FILM_T = 0.2                                      # insulating film between the cells and the board
FOAM_FREE, FOAM_NOM = 1.6, 1.25                   # same soft 1/16" foam as v1, one strip per cell
FOAM_W, FOAM_L = 6.0, 36.0
RIB_T = 1.2

# ---------------- insulating cover: flat clear film over the electronics, so a hand changing the cells can't touch them ----------------
COVER_T, COVER_TAPE = 0.25, 0.1                   # polycarbonate film, taped to the module's metal can; clear, so the LED still shows
COVER_X, COVER_Y, COVER_R = (1.0, 37.0), (0.8, 38.5), 4.7   # PCB mm; ends 1.5 mm short of the contact zone (y 40)
COVER_WIRE = (25.3, 27.9, 4.0, 5.5)               # opening for the buzzer wires at BZ1 (x, y, w, l)
COVER_TAPE_BOX = (19.0, 13.5, 13.0, 12.0)         # tape on the can only, clear of the antenna (y < 6)

E.STACK = E.PCB_T + FILM_T + CELL_D + FOAM_NOM
E.DEPTH = E.T_FRONT + E.STACK + E.T_BACK
# weak spots and leak path found in the 2026-12-27 check of the ordered v1 parts
E.PLUG_CLR, E.GLAND_DEPTH = 0.20, 0.95            # v1: 0.10, 1.05. More room for print error, same O-ring squeeze when centered
E.SKIRT_Z0 = E.DEPTH - 7.9
E.GROOVE_Z0 = E.SKIRT_Z0 + 1.0                    # lip under the O-ring: v1 0.6
E.SCREW_Z, E.SCREW_Y = E.DEPTH - 3.0, (-40.0, 30.0)   # v1's screw head recess stopped 0.1 mm from the edge
E.SCREW_BOSS = 5.0                                # screw holes end in solid plastic (v1: open into the case)
BACK_DEBOSS = 0.5                                 # lettering depth on the back (v1: 0.35)
brand.FONT_SMALL = brand.FONT_LOGO                # bold small text

# ---------------- gas vent: a hole through the plug covered by a bought stick-on waterproof membrane ----------------
VENT_Y, VENT_HOLE, VENT_PATCH, VENT_RECESS = 36.0, 3.0, 10.4, 0.4    # patch 10 mm across; above the full line

# ---------------- bracket ----------------
BR_PLATE, BR_BOSS, BR_WEB = 2.5, 5.0, 1.5         # thin plate, thicker only around the two keyholes
KEY_Y, KEY_SIDE = (11.0, 61.0), (1, -1)           # as the Qi v2: 40 mm cups, sideways slots
FINGER_L, FINGER_W, FINGER_Y = 22.0, 8.0, 46.0    # spring finger in each side wall (tip height above the bracket bottom)
BUMP, DIMPLE = 0.7, 0.55                          # bump sticks in past the wall; 0.3 mm of it is clearance
CUP_PRESSED = 47.0                                # estimate for a pressed 40 mm cup


def y_dev(y):
    return E.pcb_to_dev(19.0, y)[1]


def back_dev(x, y):
    """PCB x, y (seen from the front) -> device X, Y with the parts side toward the plug: left and right swap. E.pcb_to_dev does
    not swap them, which is fine only for things on or symmetric about the center line (x = 19), as everything in v1's case is."""
    return -E.pcb_to_dev(x, y)[0], E.pcb_to_dev(x, y)[1]


def br_y0():
    return -E.OUT_L / 2 - 2.0


def bump_pos():
    """Device Y, Z of the snap (on the bracket finger and in the cup's side)."""
    return br_y0() + FINGER_Y - 3.0, 6.5


def back_features(_):
    z, f = E.DEPTH, []
    mark, word = brand.logo_feats(10.0, 6.0)
    f.append(brand.back(mark, 0, y_dev(9.0), z))
    f.append(brand.back(word, 0, y_dev(19.0), z))
    for y, s, t in ((25.0, 2.6, brand.TAGLINE), (62.0, 3.4, "2 × AAA lithium"), (67.5, 2.4, "FR03 / L92 only, both new"),
                    (72.5, 2.4, "no alkaline or rechargeable")):
        f.append(brand.back(brand.text_solid(t, s, brand.DEBOSS, brand.FONT_SMALL), 0, y_dev(y), z))
    return f


brand.back_features = back_features


def cone(x, y, z, r0, r1, h):
    """Cone along X from radius r0 at x to r1 at x + h."""
    d = 1 if h > 0 else -1
    return cq.Workplane(obj=cq.Solid.makeCone(r0, r1, abs(h), cq.Vector(x, y, z), cq.Vector(d, 0, 0)))


def make_cup():
    cup = E.make_cup()
    by, bz = bump_pos()
    for side in (-1, 1):                          # shallow dimple that the bracket finger snaps into
        cup = cup.cut(cone(side * (E.OUT_W / 2 - DIMPLE), by, bz, 1.0, 1.0 + 2 * (DIMPLE + 0.5), side * (DIMPLE + 0.5)))
    return cup


def make_plug():
    old, brand.DEBOSS = brand.DEBOSS, BACK_DEBOSS
    plug = E.make_plug()
    brand.DEBOSS = old
    vy = y_dev(VENT_Y)
    wp = cq.Workplane("XY").workplane(offset=E.DEPTH - E.T_BACK - 0.5).center(0, vy)
    plug = plug.cut(wp.circle(VENT_HOLE / 2).extrude(E.T_BACK + 1))
    px, py = E.pcb_to_dev(19.0, 12.0)             # shorten the two module posts to make room for the cover
    plug = plug.cut(F.box(px, py, 14.0, 4.0, F.Z_BACK_PCB + 2.4, 0.2 + COVER_TAPE + COVER_T))
    for side in (-1, 1):                          # ribs outside the cells, so they can't roll sideways
        x = side * (E.pcb_to_dev(CELL_X[1], 0)[0] + CELL_D / 2 + 0.2 + RIB_T / 2)
        z0 = F.Z_BACK_PCB + FILM_T + CELL_D / 2
        plug = plug.union(F.box(x, y_dev(CELL_Y0 + CELL_L / 2), RIB_T, 30.0, z0, E.DEPTH - E.T_BACK - z0 + 0.1))
    plug = plug.cut(cq.Workplane("XY").workplane(offset=E.DEPTH - VENT_RECESS).center(0, vy).circle(VENT_PATCH / 2).extrude(1))
    return plug


def make_cover():
    """Flat film, lying on the module can. Also exported as a DXF outline for cutting."""
    (x0, x1), (y0, y1) = COVER_X, COVER_Y
    cx, cy = E.pcb_to_dev((x0 + x1) / 2, (y0 + y1) / 2)
    c = F.box(cx, cy, x1 - x0, y1 - y0, F.Z_BACK_PCB + 2.4 + COVER_TAPE, COVER_T).edges("|Z").fillet(COVER_R)
    x, y, w, l = COVER_WIRE
    hx, hy = back_dev(x, y)
    return c.cut(F.box(hx, hy, w, l, F.Z_BACK_PCB, 10).edges("|Z").fillet(1.0))


def make_bracket():
    iw, zb, y0 = E.OUT_W + 2 * E.BR_GAP, E.DEPTH + E.BR_GAP, br_y0()
    ow, L = iw + 2 * E.BR_WALL, E.BR_L
    b = cq.Workplane("XY").workplane(offset=zb).center(0, y0 + L / 2).rect(ow, L).extrude(BR_PLATE)
    for ky, side in zip(KEY_Y, KEY_SIDE):         # raised pads on the tub side around the keyholes
        boss = (cq.Workplane("XY").workplane(offset=zb).center(side * E.KEY_SLIDE / 2, y0 + ky)
                .slot2D(E.KEY_SLIDE + E.KEY_HEAD_D + 7.0, E.KEY_HEAD_D + 7.0, 0).extrude(BR_BOSS))
        b = b.union(boss)
    for side in (-1, 1):
        b = b.union(cq.Workplane("XY").workplane(offset=-1.2).center(side * (iw / 2 + E.BR_WALL / 2), y0 + L / 2)
                    .rect(E.BR_WALL, L).extrude(zb + 1.2))
        b = b.union(cq.Workplane("XY").workplane(offset=-1.2).center(side * (iw / 2 - E.BR_LIP / 2 + E.BR_WALL / 2), y0 + L / 2)
                    .rect(E.BR_LIP + E.BR_WALL, L).extrude(1.2))
        b = b.union(cq.Workplane("XY").workplane(offset=-1.2).center(side * (iw / 2 - 4.0), y0 + 1.0)
                    .rect(8.0, 2.0).extrude(zb + 1.2))
    b = b.intersect(cq.Workplane("XY").workplane(offset=-5).center(0, y0 + L / 2).rect(ow, L).extrude(60)
                    .edges("|Z").fillet(1.0))
    for ky, side in zip(KEY_Y, KEY_SIDE):         # keyholes: seat on the center line, entry to one side
        wp = cq.Workplane("XY").workplane(offset=zb - 1)
        b = b.cut(wp.center(side * E.KEY_SLIDE, y0 + ky).circle(E.KEY_HEAD_D / 2).extrude(BR_BOSS + 2))
        b = b.cut(wp.center(side * E.KEY_SLIDE / 2, y0 + ky).slot2D(E.KEY_SLIDE + E.KEY_NECK_W, E.KEY_NECK_W, 0).extrude(BR_BOSS + 2))
        b = b.cut(wp.center(side * E.KEY_SLIDE / 2, y0 + ky)
                  .slot2D(E.KEY_SLIDE + E.KEY_HEAD_D + 1, E.KEY_HEAD_D + 1, 0).extrude(1 + BR_BOSS - BR_WEB))
    # one large rounded drain window between the keyholes
    b = b.cut(cq.Workplane("XY").workplane(offset=zb - 1).center(0, y0 + sum(KEY_Y) / 2).rect(34.0, 21.0).extrude(12)
              .edges("|Z").fillet(4.0))
    by, bz = bump_pos()
    for side in (-1, 1):                          # spring finger: a U-shaped slot in the wall, fixed at the bottom
        xc = side * (iw / 2 + E.BR_WALL / 2)
        ftop, fbot = y0 + FINGER_Y, y0 + FINGER_Y - FINGER_L
        for z in (bz - FINGER_W / 2 - 0.6, bz + FINGER_W / 2 + 0.6):
            b = b.cut(cq.Workplane("XY").box(E.BR_WALL + 1, FINGER_L + 1.2, 1.2).translate((xc, (ftop + fbot) / 2 + 0.6, z)))
        b = b.cut(cq.Workplane("XY").box(E.BR_WALL + 1, 1.2, FINGER_W + 2.4).translate((xc, ftop + 0.6, bz)))
        b = b.union(cone(side * (iw / 2 - BUMP), by, bz, 0.8, 0.8 + 2 * (BUMP + 0.2), side * (BUMP + 0.2)))
    return b


def inner_parts():
    zb = F.Z_BACK_PCB
    p = {"pcb": F.pcb()}
    mx, my = E.pcb_to_dev(19.0, 20.65 / 2)
    p["module"] = F.box(mx, my, 15.5, 20.65, zb, 2.4)
    ex, ey = E.pcb_to_dev(19.0, (4.6 + 30.5) / 2)                      # everything else on the board: y 4.6..30.5
    comps = F.box(ex, ey, E.PCB_W - 0.2, 30.5 - 4.6, zb, 1.35).cut(F.box(mx, my, 15.7, 20.85, zb - 0.1, 2))
    p["parts"] = comps
    for x, y, w, l, h in ((19.0, 92.3, 2.0, 2.0, 0.8), (18.2, 89.2, 0.9, 1.7, 0.95)):      # M117Z and its capacitor, between the cells
        p["parts"] = p["parts"].union(F.box(*back_dev(x, y), w, l, zb, h))
    cy = y_dev(CELL_Y0 + CELL_L / 2)
    cells = film = foam = cont = None
    for x in CELL_X:
        X = E.pcb_to_dev(x, 0)[0]
        c = (cq.Workplane("XZ").center(X, zb + FILM_T + CELL_D / 2).circle(CELL_D / 2 - 0.005).extrude(CELL_L / 2, both=True)
             .translate((0, cy, 0)))
        f = F.box(X, cy, 4.5, CELL_L, zb, FILM_T - 0.01)
        m = F.box(X, cy, FOAM_W, FOAM_L, zb + FILM_T + CELL_D, FOAM_NOM - 0.01)
        k = F.box(X, y_dev(CELL_Y0 - CONTACT_L / 2), 9.0, CONTACT_L - 0.1, zb, CELL_D - 1).union(
            F.box(X, y_dev(CELL_Y0 + CELL_L + CONTACT_L / 2), 9.0, CONTACT_L - 0.1, zb, CELL_D - 1))
        cells, film, foam, cont = (a if b is None else b.union(a) for a, b in ((c, cells), (f, film), (m, foam), (k, cont)))
    p.update(cells=cells, film=film, foam=foam, contacts=cont)
    x, y, w, l = COVER_TAPE_BOX
    p["cover"] = make_cover()
    p["tape"] = F.box(*back_dev(x, y), w, l, zb + 2.4, COVER_TAPE)
    p["piezo"] = (cq.Workplane("XY").workplane(offset=E.DEPTH - E.T_BACK - 0.46).center(0, y_dev(23.5)).circle(10.0).extrude(0.45))
    p["screws"] = F.parts()["screws"]
    return p


def section(made, inner, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    col = {"cup": "#b8c7cf", "plug": "#61798a", "bracket": "#d8dfdc", "pcb": "#2e7d32", "cells": "#d4a017", "foam": "#efe7da",
           "contacts": "#8b8f94", "module": "#666", "parts": "#a3a3a3", "piezo": "#eab308", "film": "#7dd3fc", "cover": "#38bdf8", "tape": "#f472b6", "screws": "#475569"}
    fig, ax = plt.subplots(2, 1, figsize=(10, 9), gridspec_kw={"height_ratios": [1, 1]})
    cx = E.pcb_to_dev(CELL_X[0], 0)[0]
    for a, org, nrm, i, t in ((ax[0], [0, y_dev(75), 0], [0, 1, 0], 0, "Across the cells"),
                              (ax[1], [cx, 0, 0], [1, 0, 0], 1, "Lengthwise through one cell")):
        for n, w in list(made.items()) + list(inner.items()):
            s = F.mesh(w).section(plane_origin=org, plane_normal=nrm)
            if s is None:
                continue
            polys = [e for e in s.discrete]
            from matplotlib.path import Path
            from matplotlib.patches import PathPatch
            v, c = [], []
            for e in polys:
                v += [(q[i], q[2]) for q in e]
                c += [Path.MOVETO] + [Path.LINETO] * (len(e) - 2) + [Path.CLOSEPOLY]
            a.add_patch(PathPatch(Path(v, c), fc=col[n], ec="k", lw=0.5, label=n))
        a.set_aspect("equal"); a.autoscale_view(); a.invert_yaxis(); a.set_title(t); a.set_ylabel("depth from the water side, mm")
    h = {}
    for a in ax:
        h.update(dict(zip(*reversed(a.get_legend_handles_labels()))))
    fig.legend(h.values(), h.keys(), ncol=6, loc="lower center", frameon=False)
    fig.tight_layout(rect=(0, 0.06, 1, 1)); fig.savefig(path, dpi=130); plt.close(fig)


def main():
    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    made = {"cup": make_cup(), "plug": make_plug(), "bracket": make_bracket()}
    bad, plastic = False, 0
    for n, w in made.items():
        cq.exporters.export(w, os.path.join(out, f"{n}.step"))
        cq.exporters.export(w, os.path.join(out, f"{n}.stl"), tolerance=0.02, angularTolerance=0.1)
        bb, v = w.val().BoundingBox(), w.val().Volume() / 1000
        plastic += v if n != "bracket" else 0
        ok = w.solids().size() == 1 and w.val().isValid()
        bad |= not ok
        print(f"{n}: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.2f} mm, {v:.2f} cm3, {'one valid solid' if ok else 'NOT ONE VALID SOLID'}")
    inner = inner_parts()
    cover = inner["cover"]
    bad |= cover.solids().size() != 1 or not cover.val().isValid()
    cq.exporters.export(cover, os.path.join(out, "cover.step"))
    cq.exporters.export(cover.faces(">Z").wires(), os.path.join(out, "cover.dxf"))
    bb = cover.val().BoundingBox()
    print(f"cover: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.2f} mm flat film")
    pairs = [(a, b, made[a], made[b]) for a, b in (("cup", "plug"), ("cup", "bracket"), ("plug", "bracket"))]
    pairs += [(n, s, p, made[s]) for n, p in inner.items() if n != "screws" for s in ("cup", "plug")]
    names = [n for n in inner]
    pairs += [(a, b, inner[a], inner[b]) for i, a in enumerate(names) for b in names[i + 1:]]
    for a, b, pa, pb in pairs:
        v = F.vol(pa, pb)
        if v > 1e-3:
            bad = True
            print(f"OVERLAP {a} vs {b}: {v:.3f} mm3")
    bad |= not F.plug_checks(made["plug"])
    # buoyancy: does it float out of the bracket?
    solid = (cq.Workplane("XY").placeSketch(E.rrect(E.OUT_W, E.OUT_L, E.OUT_R)).extrude(E.DEPTH).faces("<Z").edges().fillet(E.EDGE_FILLET))
    vol = solid.val().Volume() / 1000
    mass = plastic * 1.15 + E.PCB_W * E.PCB_L * E.PCB_T / 1000 * 1.9 + 5 + 2 * 7.6 + 2     # resin, board, parts, cells, foam + ring + screws
    lift = (vol - mass) * 9.81 / 1000
    d = BUMP - E.BR_GAP
    k = 3 * 2000 * (FINGER_W * E.BR_WALL ** 3 / 12) / (FINGER_L - 3) ** 3
    strain = 1.5 * E.BR_WALL * d / (FINGER_L - 3) ** 2
    print(f"displaces {vol:.0f} cm3, weighs about {mass:.0f} g: floats up with {lift:.2f} N when fully under")
    print(f"snap fingers: {d:.1f} mm bend, about {k * d:.1f} N each (E 2 GPa), strain {strain:.2%}")
    print(f"gap between pressed 40 mm cups {KEY_Y[1] - KEY_Y[0] - CUP_PRESSED:.1f} mm")
    section(made, inner, os.path.join(out, "section.png"))
    print("FIT CHECK", "FAILED" if bad else "ok: no overlaps")
    return not bad


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
