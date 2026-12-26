#!/usr/bin/env python3
"""Brand identity + industrial-design features for the bath monitor (rev B).

All features are shallow debosses or grooves: no paint, inserts or glue required.
  front (cup) : the mark + wordmark in the dry top band; small alarm arrows on both margins at
                the default alarm level. No scale: through the translucent cup the electrodes show as
                soft gray panels (copper under white solder mask). Nothing is cut over the electrodes.
  sides (cup) : a WATERLINE groove around both long sides at the default alarm level, and
                finger-grip grooves (front half of the wall only) in the dry top band.
  back (plug) : the mark + wordmark, the Qi COIL OUTLINE (one 30 mm ring exactly over the coil),
                "Qi" / "charge this side", rating line.
The same 2-D geometry drives the CAD and the SVG logo, so they always match.
"""
import math
import os

import cadquery as cq

NAME = "brim"                                   # working name: "alert before it brims"
TAGLINE = "bath level monitor"
FONT_DIR = "/usr/share/fonts/opentype/inter"
FONT_WORD = os.path.join(FONT_DIR, "Inter-Medium.otf")   # v1 wordmark (lowercase)
FONT_LOGO = os.path.join(FONT_DIR, "Inter-Bold.otf")     # logo wordmark (capitals)
LOGO = "tub"                                    # mark on the case. "tub": v1 as ordered; hardware/v2 sets "b"
FONT_SMALL = os.path.join(FONT_DIR, "Inter-Medium.otf")

# muted palette
PALETTE = {
    "mist": "#E8ECEA",        # cup: soft warm white / natural translucent PP
    "slate": "#61798A",       # plug + bracket: muted blue-gray
    "ink": "#2F3A45",         # text, marks
    "sea glass": "#9CC3B9",   # accent: LED glow
}
LOGO_INK, LOGO_TEAL = "#1A1E21", "#3E7B89"      # the logo's own two colors
DEBOSS = 0.35                 # mm
RATING = "Li-ion 3.7 V 320 mAh   IP68   rev C"
RING_Y, RATING_Y = 70.0, 106.0  # PCB y of the back's Qi ring and rating line. v1 as ordered: the ring sits 2 mm below the
                                # coil center (68) and the rating line falls off the plug; hardware/v2 corrects both


# ---------------- the logo (rev D): a B cut by one diagonal, under a "full line" bar ----------------
# Traced from the owner's artwork (2026-12-26) as exact lines and arcs, in that image's pixels (y down).
# Two bowls with concentric edges, a 26 px stroke, a 14 px gap for the cut and under the bar.
B_BOX = (270.0, 250.2, 463.9, 485.4)                      # x0, y0, x1, y1 of the whole mark
B_BAR = (270.0, 250.2, 462.0, 268.6)
WORD_X, WORD_CAP = (536.0, 679.0, 821.0, 884.0), (291.0, 445.0)   # left edge of B R I M; cap top, baseline


def _b_contours():
    """[outer, counter]: each a list of ("L", point) or ("A", center, radius, start angle, end angle)."""
    U, L, RO, RI, LO, LI = (389.0, 321.0), (399.5, 421.0), 62.0, 36.2, 64.4, 38.2
    top, bot, x0, x1 = 282.8, 485.4, 284.0, 310.0

    def ang(c, p):
        return math.atan2(p[1] - c[1], p[0] - c[0])

    # where the two outer bowls meet (right-hand intersection of the two circles)
    dx, dy = L[0] - U[0], L[1] - U[1]
    d = math.hypot(dx, dy)
    a = (RO ** 2 - LO ** 2 + d ** 2) / (2 * d)
    h = math.sqrt(RO ** 2 - a ** 2)
    cusp = (U[0] + a * dx / d + h * dy / d, U[1] + a * dy / d - h * dx / d)
    outer = [("L", (x0, top)), ("A", U, RO, math.asin((top - U[1]) / RO), ang(U, cusp)),
             ("A", L, LO, ang(L, cusp), math.pi / 2), ("L", (x0, bot)), ("L", (x0, 420.3)),
             ("A", U, RI, ang(U, (408.5, 352.0)), math.asin((309.0 - U[1]) / RI)),
             ("L", (x1, 309.0)), ("L", (x1, 357.7)), ("L", (369.0, 357.7)), ("L", (x0, 404.2))]
    counter = [("L", (x1, 435.4)), ("A", L, LI, ang(L, (404.5, 383.3)), math.pi / 2), ("L", (x1, 459.2))]
    return [outer, counter]


def _on(c, r, a):
    return c[0] + r * math.cos(a), c[1] + r * math.sin(a)


def b_svg_paths(ox, oy, h):
    """(B path, bar path) as SVG path data: the mark h tall with its top left corner at (ox, oy)."""
    k = h / (B_BOX[3] - B_BOX[1])

    def f(p):
        return f"{ox + (p[0] - B_BOX[0]) * k:.2f} {oy + (p[1] - B_BOX[1]) * k:.2f}"

    d = ""
    for contour in _b_contours():
        for i, seg in enumerate(contour):
            if seg[0] == "L":
                d += ("L" if i else "M") + f(seg[1])
            else:
                _, c, r, a0, a1 = seg
                d += f"L{f(_on(c, r, a0))}A{r * k:.2f} {r * k:.2f} 0 {int(abs(a1 - a0) > math.pi)} {int(a1 > a0)} {f(_on(c, r, a1))}"
        d += "Z"
    x0, y0, x1, y1 = B_BAR
    return d, f"M{f((x0, y0))}L{f((x1, y0))}L{f((x1, y1))}L{f((x0, y1))}Z"


def b_width(h):
    return h * (B_BOX[2] - B_BOX[0]) / (B_BOX[3] - B_BOX[1])


def b_solid(h, depth):
    """The mark h mm tall, extruded, centered on the origin, y up."""
    k = h / (B_BOX[3] - B_BOX[1])
    cx, cy = (B_BOX[0] + B_BOX[2]) / 2, (B_BOX[1] + B_BOX[3]) / 2

    def m(p):
        return (p[0] - cx) * k, (cy - p[1]) * k

    sol = []
    for contour in _b_contours():
        w = at = None
        for seg in contour:
            if seg[0] == "L":
                w = cq.Workplane("XY").moveTo(*m(seg[1])) if w is None else w.lineTo(*m(seg[1]))
            else:
                _, c, r, a0, a1 = seg
                if at is None or math.dist(at, _on(c, r, a0)) > 1e-3:      # the bowls meet: no line between them
                    w = w.lineTo(*m(_on(c, r, a0)))
                at = _on(c, r, a1)
                w = w.threePointArc(m(_on(c, r, (a0 + a1) / 2)), m(_on(c, r, a1)))
        sol.append(w.close().extrude(depth))
    x0, y0 = m(B_BAR[:2])
    x1, y1 = m(B_BAR[2:])
    bar = cq.Workplane("XY").center((x0 + x1) / 2, (y0 + y1) / 2).rect(x1 - x0, y0 - y1).extrude(depth)
    return sol[0].cut(sol[1]).union(bar)


def word_svg_path(ox, oy, h):
    """BRIM as outlines (no font needed to show it), placed as in the lockup for a mark h tall at (ox, oy)."""
    from fontTools.pens.svgPathPen import SVGPathPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont
    font = TTFont(FONT_LOGO)
    gs, cmap = font.getGlyphSet(), font.getBestCmap()
    k = h / (B_BOX[3] - B_BOX[1])
    s = (WORD_CAP[1] - WORD_CAP[0]) / font["OS/2"].sCapHeight * k
    base = oy + (WORD_CAP[1] - B_BOX[1]) * k
    pen = SVGPathPen(gs, ntos=lambda v: f"{v:.2f}".rstrip("0").rstrip("."))
    for ch, x in zip("BRIM", WORD_X):
        g = gs[cmap[ord(ch)]]
        bp = BoundsPen(gs)
        g.draw(bp)
        g.draw(TransformPen(pen, (s, 0, 0, -s, ox + (x - B_BOX[0]) * k - bp.bounds[0] * s, base)))
    return pen.getCommands()


# ---------------- the old mark (rev C3), only on the v1 case: a bathtub in true isometric view ----------------
# Built as 2-D polygons (shapely) by projecting a 3-D tub: plan L x W, rounded corners, a rim on top, water
# just under the lip, two visible side walls split by a crease at the near corner, and a tap on the far end.
TUB3D = dict(L=1.0, W=0.50, H=0.30, r=0.13, rim=0.075, lip=0.06, drop=0.03)
ISO_GAP = 0.045                  # gap between parts, as a fraction of the mark width (>= 0.5 mm at 11 mm)


def iso_polys():
    """{'tub': polygons (rim + walls + feet), 'water': polygon}, normalized to width 1, centered on (0, 0), y up."""
    from shapely import affinity
    from shapely.geometry import LineString, Polygon, box
    from shapely.ops import unary_union
    T = TUB3D
    c, sn = math.cos(math.radians(30)), math.sin(math.radians(30))

    def plan(inset):                                     # rounded-rectangle outline in plan, inset by `inset`
        rr = max(T["r"] - inset, 0.01)
        return box(T["r"], T["r"], T["L"] - T["r"], T["W"] - T["r"]).buffer(rr, quad_segs=12)

    def proj(poly, z):
        return Polygon([((x - y) * c, z - (x + y) * sn) for x, y in poly.exterior.coords])

    def pt(x, y, z):
        return ((x - y) * c, z - (x + y) * sn)

    H, z_lip = T["H"], T["H"] - T["lip"]
    outer = proj(plan(0), H)
    span = outer.bounds[2] - outer.bounds[0]
    gap = ISO_GAP * span
    opening = proj(plan(T["rim"]), H)
    rim = outer.difference(opening)
    water = proj(plan(T["rim"] + 0.035), H - T["drop"]).intersection(opening.buffer(-gap))
    walls = unary_union([proj(plan(0), z_lip), proj(plan(0.03), 0.0)]).convex_hull
    walls = walls.difference(outer.buffer(gap))
    # crease along the near vertical corner, so the two visible walls read as two faces
    k = T["r"] * (1 - 1 / math.sqrt(2))
    cx, cy = T["L"] - k, T["W"] - k
    walls = walls.difference(LineString([pt(cx, cy, z_lip + 0.1), pt(cx, cy, -0.2)]).buffer(gap * 0.5))
    # tap on the far short end: a post up from the rim and a spout reaching over the water
    st = 0.055 * span
    tap_pts = [pt(0.04, T["W"] / 2, H - 0.02), pt(0.04, T["W"] / 2, H + 0.20), pt(0.17, T["W"] / 2, H + 0.20)]
    tap = LineString(tap_pts).buffer(st / 2, cap_style="round", join_style="round")
    water = water.difference(tap.buffer(gap))
    tub = unary_union([rim, walls, tap])
    allg = unary_union([tub, water])
    minx, miny, maxx, maxy = allg.bounds
    sc = 1.0 / (maxx - minx)
    move = lambda g: affinity.scale(affinity.translate(g, -(minx + maxx) / 2, -(miny + maxy) / 2), sc, sc, origin=(0, 0))  # noqa: E731
    return {"tub": move(tub), "water": move(water), "height": (maxy - miny) * sc}


def _polys(g):
    return list(g.geoms) if hasattr(g, "geoms") else [g]


def _poly_solid(poly, w, depth):
    ext = [(x * w, y * w) for x, y in list(poly.exterior.coords)[:-1]]
    sol = cq.Workplane("XY").polyline(ext).close().extrude(depth)
    for h in poly.interiors:
        sol = sol.cut(cq.Workplane("XY").polyline([(x * w, y * w) for x, y in list(h.coords)[:-1]]).close().extrude(depth))
    return sol


def iso_tub_solid(w, depth, split=False):
    P = iso_polys()
    parts = {}
    for key in ("tub", "water"):
        sol = None
        for poly in _polys(P[key]):
            if poly.is_empty or poly.area < 1e-6:
                continue
            ps = _poly_solid(poly, w, depth)
            sol = ps if sol is None else sol.union(ps)
        parts[key] = sol
    return (parts["tub"], parts["water"]) if split else parts["tub"].union(parts["water"])


def logo_feats(tub_w, b_h, word_size):
    """(mark, wordmark) solids for the case, in the style LOGO selects."""
    if LOGO == "b":
        return b_solid(b_h, DEBOSS), text_solid("BRIM", word_size, DEBOSS, FONT_LOGO)
    return iso_tub_solid(tub_w, DEBOSS), text_solid(NAME, word_size, DEBOSS)


def text_solid(txt, size, depth, font=FONT_WORD):
    return cq.Workplane("XY").text(txt, size, depth, combine=False, fontPath=font, halign="center", valign="center")


def front(solid, x, y):          # front is seen from -Z: mirror so it reads correctly
    return solid.mirror("YZ").translate((x, y, 0))


def back(solid, x, y, z_face):   # back is seen from +Z
    return solid.translate((x, y, z_face - DEBOSS))


# ---------------- geometry helpers tied to the electrodes ----------------
def pad_levels(E):
    """Device Y of: tick positions (pad boundaries, bottom..top) and pad centers (pad 1..6)."""
    ticks = [E.pcb_to_dev(19, 101.0)[1]] + [E.pcb_to_dev(19, 91.5 - 10 * j)[1] for j in range(5)] + \
            [E.pcb_to_dev(19, 42.0)[1]]
    centers = [E.pcb_to_dev(19, 46.5 + (6 - k) * 10)[1] for k in range(1, 7)]
    return ticks, centers


def scale_geometry(E):
    """Front-margin scale layout (device X positions)."""
    x_in = 15.9                                  # just outside the 30 mm electrodes (|x| <= 15)
    x_out = E.OUT_W / 2 - 2.9                    # stop before the 2.5 mm front-edge round
    return x_in, x_out


# ---------------- features ----------------
def front_features(E):
    feats = []
    _, y_mark = E.pcb_to_dev(19.0, 8.0)
    _, y_word = E.pcb_to_dev(19.0, 19.5)
    mark, word = logo_feats(11.0, 11.0, 6.5)
    feats.append(front(mark, 0, y_mark))
    feats.append(front(word, 0, y_word))
    # alarm-level arrows on both front margins (outside the electrodes), tips at the default alarm line.
    # No scale: the electrodes themselves show through the translucent cup as soft gray panels
    # (copper under WHITE solder mask), which is the level graphic.
    ticks, _ = pad_levels(E)
    y_alarm = ticks[-1]
    tip = scale_geometry(E)[0]
    for side in (-1, 1):
        feats.append(cq.Workplane("XY").polyline([(side * tip, y_alarm), (side * (tip + 2.6), y_alarm + 1.5),
                                                  (side * (tip + 2.6), y_alarm - 1.5)]).close().extrude(DEBOSS))
    return feats


def side_features(E):
    """Waterline groove around both long side walls at the default alarm level."""
    _, y_alarm = E.pcb_to_dev(19.0, 42.0)
    z0, z1 = E.FRONT_ROUND + 0.3, E.DEPTH - 0.9
    feats = []
    for side in (-1, 1):
        g = (cq.Workplane("XY").workplane(offset=z0).center(side * (E.OUT_W / 2), y_alarm)
             .rect(2 * 0.30, 0.8).extrude(z1 - z0))
        feats.append(g)
    feats += grip_features(E)
    return feats


GRIP_Y = (24.0, 50.0)          # device Y band (above the bracket, below the cup top round)
GRIP_PITCH, GRIP_W, GRIP_D = 2.0, 0.8, 0.35
GRIP_Z_END = 6.1               # grooves run from just behind the front round to here: clear of the screw heads (Z 6.45-10.25)
                               # and visibly different from the full-depth waterline groove


def grip_features(E):
    """Finger-grip grooves on both long sides of the dry top band, where you pinch to lift it out."""
    feats = []
    n = int((GRIP_Y[1] - GRIP_Y[0]) / GRIP_PITCH) + 1
    for side in (-1, 1):
        for i in range(n):
            y = GRIP_Y[0] + i * GRIP_PITCH
            z0 = E.FRONT_ROUND + 0.3
            feats.append(cq.Workplane("XY").workplane(offset=z0).center(side * (E.OUT_W / 2), y)
                         .rect(2 * GRIP_D, GRIP_W).extrude(GRIP_Z_END - z0))
    return feats


def back_features(E):
    z = E.DEPTH
    feats = []
    _, y_mark = E.pcb_to_dev(19.0, 9.0)
    _, y_word = E.pcb_to_dev(19.0, 19.0)
    _, y_tag = E.pcb_to_dev(19.0, 25.0)
    mark, word = logo_feats(10.0, 10.0, 6.0)
    feats.append(back(mark, 0, y_mark, z))
    feats.append(back(word, 0, y_word, z))
    feats.append(back(text_solid(TAGLINE, 2.6, DEBOSS, FONT_SMALL), 0, y_tag, z))
    # Qi coil outline: one continuous ring at the coil's 30 mm outside diameter
    _, yc = E.pcb_to_dev(19.0, RING_Y)
    ring = cq.Workplane("XY").circle(15.0 + 0.25).circle(15.0 - 0.25).extrude(DEBOSS)
    feats.append(back(ring, 0, yc, z))
    feats.append(back(text_solid("Qi", 3.2, DEBOSS), 0, yc + 1.2, z))
    feats.append(back(text_solid("charge this side", 2.4, DEBOSS, FONT_SMALL), 0, yc - 3.2, z))
    _, y_rate = E.pcb_to_dev(19.0, RATING_Y)
    feats.append(back(text_solid(RATING, 2.2, DEBOSS, FONT_SMALL), 0, y_rate, z))
    return feats


# ---------------- SVG export ----------------
def shape_to_svg_paths(wp, sx, sy, scale, mirror=False):
    """Top faces of an extruded 2-D shape -> SVG path data (evenodd)."""
    paths = []
    for f in wp.faces(">Z").vals():
        d = []
        for wire in [f.outerWire()] + f.innerWires():
            # walk the wire as one ordered curve (per-edge sampling breaks on reversed edges)
            n = max(64, int(wire.Length() * scale / 1.5))
            pts = []
            for i in range(n):
                p = wire.positionAt(i / n)
                pts.append((sx + (-p.x if mirror else p.x) * scale, sy - p.y * scale))
            d.append("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in pts) + " Z")
        paths.append(" ".join(d))
    return paths


def logo_svg(path, h=120.0, ink=LOGO_INK, teal=LOGO_TEAL):
    """The full lockup: mark + BRIM, on a transparent ground."""
    pad = h * 0.12
    W, H = h * (1051.0 - B_BOX[0]) / (B_BOX[3] - B_BOX[1]) + 2 * pad, h + 2 * pad
    b, bar = b_svg_paths(pad, pad, h)
    with open(path, "w") as f:
        f.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W:.1f} {H:.1f}" width="{W:.0f}" height="{H:.0f}">'
                f'<path fill="{teal}" d="{bar}"/><path fill="{ink}" fill-rule="evenodd" d="{b}"/>'
                f'<path fill="{ink}" d="{word_svg_path(pad, pad, h)}"/></svg>')


# ---------------- compact icon (favicon / app icon): the mark on a light tile, so it also shows on dark tabs ----------------
def icon_svg(size=32, h=23.0, bg=PALETTE["mist"], ink=LOGO_INK, teal=LOGO_TEAL):
    b, bar = b_svg_paths((size - b_width(h)) / 2, (size - h) / 2, h)
    tile = f'<rect width="{size}" height="{size}" rx="{size * 0.22:.1f}" fill="{bg}"/>' if bg else ""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}">{tile}'
            f'<path fill="{teal}" d="{bar}"/><path fill="{ink}" fill-rule="evenodd" d="{b}"/></svg>')
