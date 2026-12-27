#!/usr/bin/env python3
"""brim v3 wired: a potted probe in the water, joined by a cable to a dry box that holds the cells and electronics. See README.md.

    python3 hardware/v3-wired/build.py    ->  out/{probe_tray,probe_back,box_base,box_lid}.step/.stl and the fit check

Probe frame: X right, Y up, Z from the water side (0) toward the tub wall. Box frame: X right, Y up, Z from its mounting face (0) outward.
Both are drawn around their own origin.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mech"))
import cadquery as cq  # noqa: E402
import brand  # noqa: E402
import enclosure as E  # noqa: E402  only its keyhole sizes (same suction cups as v2)

box = lambda cx, cy, w, l, z0, h: cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(w, l).extrude(h)
rbox = lambda w, l, r, z0, h: cq.Workplane("XY").workplane(offset=z0).placeSketch(E.rrect(w, l, r)).extrude(h)
cyl_y = lambda x, z, r, y0, y1: cq.Workplane("XZ", origin=(0, y0, 0)).center(x, z).circle(r).extrude(-(y1 - y0))

# ---------------- probe: v1's electrodes at v1's size, so its measurements and level code carry over ----------------
Y0 = 24.0                                         # v1 board y that is the top of the probe board (REF starts at 32, PAD1 ends at 99)
P_W, P_L, P_T, P_R = 38.0, 75.8, 1.0, 5.5         # board
P_CLR, P_FRONT, P_SIDE = 0.3, 1.2, 1.6            # same 1.2 mm front wall as v1
P_RIB = 0.3                                       # small feet hold the board off the front wall, so potting fills in front of it (no trapped air)
P_CAV = 6.3                                       # feet + board + parts + 4 mm cable, all filled with potting
P_BACK = 1.5
P_OW, P_OL = P_W + 2 * (P_CLR + P_SIDE), P_L + 2 * (P_CLR + P_SIDE)
P_Z1 = P_FRONT + P_CAV                            # back of the potting
P_DEPTH = P_Z1 + P_BACK
CABLE_D, CABLE_Z = 4.0, 4.55
NOSE_D, NOSE_L, NOSE_BORE, NOSE_NECK = 8.6, 10.0, 5.8, 1.5     # collar around the cable: 0.9 mm of potting all round it; the tight neck at the
                                                  # end centers the cable and dams the potting
LIP_H, LIP_T, LIP_GAP = 1.0, 1.0, 0.2             # rim on the back plate that sinks into the potting
VENTS = ((-15.5, 33.5), (15.5, -33.5))            # 2 mm holes in the back plate: let air and extra potting out
BACK_DEBOSS = 0.5
brand.FONT_SMALL = brand.FONT_LOGO                # bold small text
MOUNT_Y, BOSS, WEB = (25.0, -25.0), 5.0, 1.5      # two 40 mm suction cups as v2, 50 mm apart, sideways keyholes


def py(y):                                        # v1 board y -> probe Y
    return P_L / 2 - (y - Y0)


def make_tray():
    t = rbox(P_OW, P_OL, P_R + 1.9, 0, P_Z1).faces("<Z").edges().fillet(1.0)
    t = t.union(cyl_y(0, CABLE_Z, NOSE_D / 2, P_OL / 2, P_OL / 2 + NOSE_L))
    t = t.union(cyl_y(0, CABLE_Z, NOSE_D / 2, P_OL / 2 - 1.0, P_OL / 2 + 0.1).intersect(box(0, P_OL / 2, 20, 40, 0, P_Z1)))
    t = t.cut(rbox(P_W + 2 * P_CLR, P_L + 2 * P_CLR, P_R + P_CLR, P_FRONT, P_CAV + 1))
    t = t.cut(cyl_y(0, CABLE_Z, CABLE_D / 2 + 0.1, P_OL / 2 - 3, P_OL / 2 + NOSE_L + 1))
    t = t.cut(cyl_y(0, CABLE_Z, NOSE_BORE / 2, P_OL / 2 - 3, P_OL / 2 + NOSE_L - NOSE_NECK))
    for s in (-1, 1):                             # feet, beside the electrodes (which end 4 mm from the board's edge)
        for y in (-30.0, -15.0, 0.0, 15.0, 30.0):
            t = t.union(cq.Workplane("XY").workplane(offset=P_FRONT - 0.1).center(s * 17.2, y).circle(1.0).extrude(P_RIB + 0.1))
    for s in (-1, 1):                             # full line on both edges, at the top of the highest level pad
        t = t.cut(box(s * P_OW / 2, py(42.0), 0.8, 0.8, 1.5, P_Z1 - 1.5))
    return t.cut(brand.front(brand.text_solid("BRIM", 4.4, brand.DEBOSS, brand.FONT_LOGO), 0, py(28.0)))


def make_back():
    b = rbox(P_OW, P_OL, P_R + 1.9, P_Z1, P_BACK)
    w, l, r = P_W + 2 * (P_CLR - LIP_GAP), P_L + 2 * (P_CLR - LIP_GAP), P_R + P_CLR - LIP_GAP
    lip = rbox(w, l, r, P_Z1 - LIP_H, LIP_H + 0.1).cut(rbox(w - 2 * LIP_T, l - 2 * LIP_T, r - LIP_T, P_Z1 - LIP_H - 1, LIP_H + 1))
    b = b.union(lip.cut(box(0, P_OL / 2, NOSE_BORE + 1, 10, P_Z1 - 3, 3)))      # open where the cable comes in
    for x, y in VENTS:
        b = b.cut(cq.Workplane("XY").workplane(offset=P_Z1 - 2).center(x, y).circle(1.0).extrude(6))
    wp = lambda z: cq.Workplane("XY").workplane(offset=z)
    for y, s in zip(MOUNT_Y, (1, -1)):
        b = b.union(wp(P_DEPTH).center(s * E.KEY_SLIDE / 2, y).slot2D(E.KEY_SLIDE + E.KEY_HEAD_D + 5, E.KEY_HEAD_D + 5, 0).extrude(BOSS))
        b = b.cut(wp(P_DEPTH).center(s * E.KEY_SLIDE / 2, y).slot2D(E.KEY_SLIDE + E.KEY_HEAD_D + 1, E.KEY_HEAD_D + 1, 0).extrude(BOSS - WEB))
        b = b.cut(wp(P_DEPTH).center(s * E.KEY_SLIDE, y).circle(E.KEY_HEAD_D / 2).extrude(BOSS + 1))
        b = b.cut(wp(P_DEPTH).center(s * E.KEY_SLIDE / 2, y).slot2D(E.KEY_SLIDE + E.KEY_NECK_W, E.KEY_NECK_W, 0).extrude(BOSS + 1))
    return b                                      # keyholes are blind; only the two vents go through, and potting fills them


HEIGHT = {"U": 0.95, "Q": 1.1, "D": 0.7, "L": 1.2, "C": 0.85, "R": 0.4, "SW": 1.5, "J": 8.0}      # J: header with the plug in it


def board_parts(name, to_xy, z0):
    """boxes over the pads of every part on the real board file; the module, button and connector have their own names"""
    import pcbnew
    out = {}
    for f in pcbnew.LoadBoard(os.path.join(HERE, "kicad", f"brim_{name}.kicad_pcb")).GetFootprints():
        ref = f.GetReference(); k = "SW" if ref.startswith("SW") else ref[0]
        if k not in HEIGHT or ref in ("U1", "J1"):
            continue
        bb = [p.GetBoundingBox() for p in f.Pads()]
        x0, x1 = min(q.GetLeft() for q in bb) / 1e6 - 100, max(q.GetRight() for q in bb) / 1e6 - 100
        y0, y1 = min(q.GetTop() for q in bb) / 1e6 - 50, max(q.GetBottom() for q in bb) / 1e6 - 50
        X, Y = to_xy((x0 + x1) / 2, (y0 + y1) / 2)
        out[ref] = box(X, Y, max(x1 - x0, 0.5), max(y1 - y0, 0.5), z0, HEIGHT[k])
    return out


def merge(ws):
    ws = list(ws); w = ws[0]
    for q in ws[1:]:
        w = w.union(q)
    return w


def probe_inner():
    z0 = P_FRONT + P_RIB; zb = z0 + P_T
    p = {"probe_board": rbox(P_W, P_L, P_R, z0, P_T)}
    p["probe_chips"] = merge(board_parts("probe", lambda x, y: (P_W / 2 - x, P_L / 2 - y), zb).values())      # front view x runs toward -X
    p["cable_in_probe"] = cyl_y(0, CABLE_Z, CABLE_D / 2, py(29.5), P_OL / 2 + NOSE_L)
    fill = rbox(P_W + 2 * P_CLR, P_L + 2 * P_CLR, P_R + P_CLR, P_FRONT, P_CAV)
    fill = fill.union(cyl_y(0, CABLE_Z, NOSE_BORE / 2, P_OL / 2 - 2, P_OL / 2 + NOSE_L - NOSE_NECK))
    for w in list(p.values()) + [make_tray(), make_back()]:
        fill = fill.cut(w)
    p["potting"] = fill
    return p


# ---------------- dry box ----------------
B_IW, B_IL, B_IH, B_WALL, B_BACK, B_R = 71.5, 69.0, 17.5, 2.0, 1.8, 5.0
B_OW, B_OL = B_IW + 2 * B_WALL, B_IL + 2 * B_WALL
RIM = B_BACK + B_IH                               # height of the base's rim
GASKET, LID_T, SKIRT, SKIRT_T, SKIRT_GAP = 0.8, 1.8, 6.0, 1.6, 0.25    # foam gasket squeezed to 0.8 mm; the lid's skirt sheds water
HOLD_W, HOLD_L, HOLD_H = 31.5, 58.5, 15.5         # typical 2 x AA holder (part not chosen)
LUG_IN = 3.2                                      # lid screw lugs reach this far in from the walls
MB_W, MB_L, MB_T, MB_UP = 34.0, 62.0, 1.6, 3.0     # main board on 3 mm posts
MX = B_IW / 2 - MB_W / 2 - LUG_IN - 0.3               # room to lower the board past the screw lug
HX = -B_IW / 2 + HOLD_W / 2 + 0.5
AA_D, AA_L = 14.5, 50.5
SCREW_ZB = RIM - 3.0
LID_SCREWS = ((HX, -1, "y"), (27.0, -1, "y"), (HX, 1, "y"), (10.0, 1, "x"))    # position along the wall, which wall; none near the antenna
PILOT, LUG_W = 4.4, 5.0              # M2 x 6 flat head reaches 4.15 mm in; lugs inside leave 0.8 mm behind the hole
GROM_Z, GROM_HOLE, GROM_OD, GROM_WEB = 8.6, 6.4, 9.0, 1.6     # cable hole for a rubber grommet (part not chosen)
BTN = (MX, 4.0)                                   # silence button, board (17, 27); the light is 5.7 mm to its right
THIN, POST_GAP = 0.8, 0.3                         # lid over the button and light; travel before the post touches the button


def cyl_x(x0, x1, r, r1=None):
    return cq.Workplane(obj=cq.Solid.makeCone(r, r if r1 is None else r1 + 1e-6, x1 - x0, cq.Vector(x0, 0, SCREW_ZB), cq.Vector(1, 0, 0))
                        if r1 is not None else cq.Solid.makeCylinder(r, x1 - x0, cq.Vector(x0, 0, SCREW_ZB), cq.Vector(1, 0, 0)))


def on_wall(at, f):
    """f(half) draws a feature on the +X wall (outer face at X = half, centered on Y = 0); move it to the wall and place in `at`"""
    pos, s, axis = at
    if axis == "x":
        w = f(B_OW / 2); w = w if s > 0 else w.rotate((0, 0, 0), (0, 0, 1), 180)
        return w.translate((0, pos, 0))
    return f(B_OL / 2).rotate((0, 0, 0), (0, 0, 1), 90 * s).translate((pos, 0, 0))


def make_base():
    b = rbox(B_OW, B_OL, B_R, 0, RIM).cut(rbox(B_IW, B_IL, B_R - B_WALL, B_BACK, B_IH + 1))
    for sx in (-1, 1):
        for sy in (-1, 1):
            b = b.union(cq.Workplane("XY").workplane(offset=B_BACK - 0.1).center(MX + sx * 13.5, sy * 27.5).circle(2.4).extrude(MB_UP + 0.1))
            post = cq.Workplane("XY").center(MX + sx * 13.5, sy * 27.5)
            if sy > 0:                            # beside the antenna: plain plastic pegs, no metal
                b = b.union(post.workplane(offset=B_BACK + MB_UP - 0.1).circle(1.0).extrude(MB_T + 1.1))
            else:
                b = b.cut(post.workplane(offset=B_BACK).circle(0.8).extrude(MB_UP + 1))
    b = b.cut(cyl_y(MX, GROM_Z, GROM_HOLE / 2, -B_OL / 2 - 1, -B_OL / 2 + 3))      # cable leaves downward, for a drip loop
    b = b.cut(cyl_y(MX, GROM_Z, GROM_OD / 2 + 0.3, -B_OL / 2 - 1, -B_OL / 2 + B_WALL - GROM_WEB))
    for at in LID_SCREWS:                         # four M2 screws through the skirt hold the lid; each ends in a solid lug
        b = b.union(on_wall(at, lambda half: box(half - B_WALL - LUG_IN / 2 + 0.05, 0, LUG_IN + 0.1, LUG_W, SCREW_ZB - 2.0, RIM - SCREW_ZB + 2.0)))
        b = b.cut(on_wall(at, lambda half: cyl_x(half - PILOT, half + 1, 0.8)))
    return b


def make_lid():
    w, l = B_OW + 2 * (SKIRT_GAP + SKIRT_T), B_OL + 2 * (SKIRT_GAP + SKIRT_T)
    z1 = RIM + GASKET + LID_T
    d = rbox(w, l, B_R + 1.85, RIM - SKIRT, z1 - RIM + SKIRT).faces(">Z").edges().fillet(1.2)
    d = d.cut(rbox(B_OW + 2 * SKIRT_GAP, B_OL + 2 * SKIRT_GAP, B_R + SKIRT_GAP, RIM - SKIRT - 1, SKIRT + GASKET + 1))
    for at in LID_SCREWS:
        d = d.cut(on_wall(at, lambda half: cyl_x(half, half + 4, 1.1)))
        d = d.cut(on_wall(at, lambda half: cyl_x(half + SKIRT_GAP + SKIRT_T - 0.9, half + SKIRT_GAP + SKIRT_T + 0.1, 1.1, 2.1)))   # flat-head recess
    zi, wp = RIM + GASKET, lambda z: cq.Workplane("XY").workplane(offset=z)
    d = d.cut(wp(zi - 0.01).center(BTN[0] + 2.8, BTN[1]).slot2D(15.6, 10.0, 0).extrude(LID_T - THIN + 0.01))     # thin spot: bends, lets the light through
    d = d.union(wp(z1 - 0.05).center(*BTN).circle(4.0).circle(3.2).extrude(0.45))                                # ring a finger can find
    zt = B_BACK + MB_UP + MB_T + HEIGHT["SW"] + POST_GAP
    d = d.union(wp(zt).center(*BTN).circle(1.6).extrude(z1 - THIN + 0.05 - zt))
    old, brand.DEBOSS = brand.DEBOSS, BACK_DEBOSS
    mark, word = brand.logo_feats(16.0, 8.0)
    d = d.cut(brand.back(mark, 0, 10.0, z1)).cut(brand.back(word, 0, -6.5, z1))
    for y, s, t in ((-16.5, 3.0, brand.TAGLINE), (-25.0, 2.8, "2 × AA · keep out of the water")):
        d = d.cut(brand.back(brand.text_solid(t, s, brand.DEBOSS, brand.FONT_SMALL), 0, y, z1))
    brand.DEBOSS = old
    return d


def box_inner():
    zb = B_BACK + MB_UP
    p = {"holder": box(HX, 0, HOLD_W, HOLD_L, B_BACK, HOLD_H).cut(box(HX, 0, 2 * AA_D + 0.6, AA_L + 0.6, B_BACK + 0.9, 20)), "aa": None}
    for s in (-1, 1):
        c = cyl_y(HX + s * (AA_D / 2 + 0.1), B_BACK + 0.95 + AA_D / 2, AA_D / 2 - 0.05, -AA_L / 2, AA_L / 2)
        p["aa"] = c if p["aa"] is None else p["aa"].union(c)
    p["main_board"] = box(MX, 0, MB_W, MB_L, zb, MB_T)
    for s in (-1, 1):
        p["main_board"] = p["main_board"].cut(cq.Workplane("XY").workplane(offset=zb - 1).pushPoints([(MX + s * 13.5, 27.5), (MX + s * 13.5, -27.5)]).circle(1.1).extrude(5))
    zt = zb + MB_T
    p["module"] = box(MX + 3, MB_L / 2 - 10.25, 15.4, 20.5, zt, 2.4)
    parts = board_parts("box", lambda x, y: (MX - MB_W / 2 + x, MB_L / 2 - y), zt)
    p["probe_plug"] = parts.pop("J2"); p["button"] = parts.pop("SW1"); p["main_chips"] = merge(parts.values())
    p["buzzer"] = cq.Workplane("XY").workplane(offset=RIM + GASKET - 0.46).center(MX, -16).circle(10).extrude(0.45)
    yo = -B_OL / 2 + B_WALL - GROM_WEB
    p["cable_in_box"] = cyl_y(MX, GROM_Z, CABLE_D / 2, -B_OL / 2 - 6, -B_OL / 2 + 3.9)
    p["grommet"] = (cyl_y(MX, GROM_Z, GROM_OD / 2, yo - 1.3, yo).union(cyl_y(MX, GROM_Z, GROM_HOLE / 2 - 0.02, yo - 0.1, yo + GROM_WEB + 0.1))
                    .union(cyl_y(MX, GROM_Z, GROM_OD / 2, yo + GROM_WEB + 0.01, yo + GROM_WEB + 1.2)).cut(cyl_y(MX, GROM_Z, CABLE_D / 2, -50, 0)))
    p["lid_screws"] = merge(on_wall(a, lambda half: cyl_x(half + SKIRT_GAP + SKIRT_T - 6.0, half + SKIRT_GAP + SKIRT_T - 0.1, 0.79)) for a in LID_SCREWS)
    p["gasket"] = rbox(B_OW - 0.4, B_OL - 0.4, B_R - 0.2, RIM, GASKET).cut(rbox(B_IW + 0.4, B_IL + 0.4, B_R - B_WALL + 0.2, RIM - 1, 4))
    return p


def main():
    import fit_and_render as F
    out = os.path.join(HERE, "out"); os.makedirs(out, exist_ok=True)
    groups = [({"probe_tray": make_tray(), "probe_back": make_back()}, probe_inner()), ({"box_base": make_base(), "box_lid": make_lid()}, box_inner())]
    bad = False
    for made, inner in groups:
        for n, w in made.items():
            cq.exporters.export(w, os.path.join(out, n + ".step")); cq.exporters.export(w, os.path.join(out, n + ".stl"), tolerance=0.02, angularTolerance=0.1)
            bb = w.val().BoundingBox(); ok = w.solids().size() == 1 and w.val().isValid(); bad |= not ok
            print(f"{n}: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.1f} mm, {w.val().Volume() / 1000:.1f} cm3, {'one valid solid' if ok else 'NOT ONE VALID SOLID'}")
        a = list({**made, **inner}.items())
        for i, (na, pa) in enumerate(a):
            for nb, pb in a[i + 1:]:
                v = F.vol(pa, pb)
                if v > 1e-3:
                    bad = True; print(f"OVERLAP {na} vs {nb}: {v:.3f} mm3")
    g = lambda n, k, rho: sum(w.val().Volume() if w.solids().size() == 1 else sum(s.Volume() for s in w.solids().vals()) for w in [k[n]]) / 1000 * rho
    made, inner = groups[0]
    mass = g("probe_tray", made, 1.15) + g("probe_back", made, 1.15) + g("potting", inner, 1.1) + g("probe_board", inner, 1.9) + 1.0
    disp = sum(g(n, {**made, **inner}, 1.0) for n in ("probe_tray", "probe_back", "potting", "probe_board", "probe_chips", "cable_in_probe"))
    print(f"probe: {P_OW:.1f} x {P_OL:.1f} x {P_DEPTH:.1f} mm ({P_DEPTH + BOSS:.1f} at the keyholes), about {mass:.0f} g, displaces {disp:.0f} cm3: "
          f"{'sinks' if mass > disp else 'floats'}; potting {g('potting', inner, 1.0):.1f} mL")
    print("FIT CHECK", "FAILED" if bad else "ok: no overlaps"); sys.exit(bad)


if __name__ == "__main__":
    main()
