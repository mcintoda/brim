#!/usr/bin/env python3
"""Build squeeze/hardware/kicad/squeeze.kicad_pcb from parts.py (KiCad 7 pcbnew API).

Board: 4 layers, 1.0 mm, all parts on top (one-sided JLC assembly).
  * Outline: the base pocket's ellipse (43.2 x 33.2 mm) with notches for the two base screw bosses,
    a flat at the USB tail, and a break-off LED tab (mouse bites) above the top edge.
  * In1 = solid GND, F.Cu / B.Cu GND pours, In2 = signals. Up to 1.5 A of 5 V runs on the top layer (POWER_TRACKS, POURS).
  * Placement and GND fan-out vias here; routing by autoroute.py (Freerouting) + route.py.

    python3 squeeze/hardware/tools/gen_pcb.py
"""
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(__file__))
import parts as PT  # noqa: E402

HW = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(HW, "kicad", "squeeze.kicad_pcb")
FPDIR = "/usr/share/kicad/footprints"
LOCAL = os.path.join(HW, "kicad", "Squeeze.pretty")
OX, OY = 100.0, 100.0                       # board centre on the sheet

# outline (board frame: x right, y down, mm; same X as the CAD, Y = -CAD Y)
EA, EB = 21.6, 16.6                         # base pocket ellipse 22.5 x 17.5 minus 0.9 clearance
NOTCH_X, NOTCH_R = 19.5, 2.9                # screw bosses (r 2.4) + 0.5
FLAT_Y = 13.5                               # bottom edge, where the USB tail's wires arrive
TAB = (-4.0, -24.0, 4.0, -18.1)             # LED tab (x0, y0, x1, y1), joined by one 5.9 mm neck with mouse bites (JLC: at least 5 mm)
THICK = 1.0

TRACK, CLEAR, VIA_D, VIA_H = 0.2, 0.15, 0.5, 0.25


def mm(v):
    return int(round(v * 1e6))


def V(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ---------------------------------------------------------------- placement (x, y, rotation deg)
PLACE = {
    # ESP32 module, rotated 180: GND row faces the USB tail, GPIO row (y = -8.6) faces the top
    "U1": (-9.4, -2.6, 180),
    "C30": (-1.2, 1.0, 270), "C31": (-1.2, -1.55, 0), "R31": (-1.2, -2.5, 180), "R30": (-1.2, -4.4, 180), "C32": (-1.2, -5.4, 0),
    # top left: BMP581 over SDA/SCL (module pins at x -11.0 / -11.8), GPIO8 pull-up; far from the warm LDO
    "U4": (-11.0, -11.6, 270), "C25": (-13.6, -10.4, 90), "R6": (-8.4, -10.2, 0), "R7": (-8.4, -11.2, 0),
    "R32": (-15.0, -10.4, 90),
    # LED: series diodes, resistors and the LED wire pads under the tab
    "D5": (-4.6, -12.4, 0), "R16": (0.8, -10.2, 0), "R17": (0.8, -11.2, 0), "R18": (0.8, -12.2, 0), "J4": (0.6, -14.6, 0),
    # 5 V sense near GPIO0 (module pin at -4.6, -8.6)
    "R4": (-1.45, -7.2, 0), "R5": (-1.2, -8.2, 0), "C24": (-3.4, -10.0, 0),
    # USB tail along the flat edge: D-, D+, 5V, GND; fuse and clamp right behind
    "J3": (-10.8, 11.0, 0), "J1": (-4.5, 11.0, 0), "D3": (-14.6, 9.2, 0), "D2": (-9.0, 8.6, 90),
    "F1": (-4.6, 6.2, 0), "D4": (0.4, 5.0, 0),
    # servo switch between the fuse and the servo wires
    "U5": (0.2, 8.3, 270), "C16": (2.6, 7.63, 270), "C19": (-2.15, 8.6, 90), "R10": (-3.95, 8.6, 0),
    "C17": (4.2, 8.5, 90), "C18": (6.3, 8.5, 90), "R11": (8.2, 9.4, 90), "J2": (2.4, 12.0, 0),
    # 3.3 V
    "U3": (4.8, 1.5, 0), "C15": (2.0, 1.4, 270), "C14": (7.8, 1.7, 90),
    # test pads
    "TP1": (-17.4, -8.0, 0), "TP2": (-17.4, -3.8, 0), "TP5": (-17.6, -5.8, 0), "TP3": (-17.2, 5.4, 0), "TP6": (10.2, 2.65, 0),
    # LED tab
    "D1": (0.0, -22.4, 0), "J5": (0.0, -19.6, 0),
}
SILK = [  # (text, x, y, size). Wire labels sit beside the pad they name (pad 1 is the square one).
    ("D-", -12.4, 12.4, 0.8), ("D+", -9.0, 12.4, 0.8), ("5V", -6.0, 12.8, 0.8), ("GND", -3.0, 12.8, 0.8), ("USB", -11.6, 9.0, 0.8),
    # J2 pads at x 0.2 / 2.4 / 4.6: 1 5V (servo red), 2 GND (brown), 3 signal (orange)
    ("5V", 0.0, 10.75, 0.8), ("GND", 2.4, 10.75, 0.8), ("SIG", 4.7, 10.75, 0.8), ("SERVO", 7.9, 12.0, 0.8),
    # J4 (board) pads at x -1.8 / -0.2 / 1.4 / 3.0 and J5 (LED tab) pads at x -2.4 / -0.8 / 0.8 / 2.4: A R G B
    ("A", -1.8, -15.7, 0.8), ("R", -0.2, -13.4, 0.8), ("G", 1.4, -13.4, 0.8), ("B", 3.0, -13.4, 0.8),
    ("A", -2.4, -20.7, 0.8), ("R", -0.8, -20.7, 0.8), ("G", 0.8, -20.7, 0.8), ("B", 2.4, -20.7, 0.8),
    ("rev B USB", 12.0, -5.0, 1.0),
]
# 5 V, up to 1.5 A, and the regulator: tracks laid before the autorouter runs (net, width, points, layer), and the copper areas that widen.py
# adds around them afterwards (net, corners)
POWER_TRACKS = [
    ("VBUS", 1.0, [(-6.0, 11.0), (-6.0, 6.2)]),
    ("+5V", 1.0, [(-3.2, 6.2), (-2.0, 5.0), (-1.0, 5.0)]),
    ("+5V", 0.7, [(-1.0, 5.0), (-0.05, 5.95), (0.75, 5.95), (1.15, 6.35), (1.15, 7.15)]),
    ("+5V", 0.8, [(1.15, 7.15), (2.6, 7.15), (6.5, 3.25), (6.5, 0.85)]),
    ("+5V", 0.4, [(6.5, 0.85), (5.69, 0.85)]), ("+5V", 0.4, [(6.5, 2.15), (5.69, 2.15)]), ("+5V", 0.8, [(6.5, 2.65), (10.2, 2.65)]),
    ("+3V3", 0.4, [(3.91, 1.5), (3.91, 0.85), (3.71, 0.65)]), ("+3V3", 0.5, [(3.71, 0.65), (2.0, 0.65), (1.575, 0.225), (-1.2, 0.225)]),
    ("+3V3", 0.4, [(-1.2, 0.225), (-2.325, -0.9), (-3.5, -0.9)]),
    ("GND", 0.4, [(5.69, 1.5), (4.8, 1.5)]), ("GND", 0.4, [(3.91, 2.15), (4.8, 2.15)]),
    ("SERVO_EN", 0.2, [(-0.75, 7.15), (-1.55, 7.15)]),
    ("SERVO_EN", 0.2, [(-4.46, 8.6), (-3.36, 7.5), (-3.1, 7.5)]),
    ("SERVO_EN", 0.2, [(-3.1, 7.5), (-2.75, 7.15), (-1.55, 7.15)], pcbnew.In2_Cu),
    ("SERVO_EN", 0.2, [(-1.05, -5.325), (-1.05, -3.75), (-1.3, -3.5)], pcbnew.In2_Cu),
    ("SERVO_EN", 0.2, [(-1.3, -3.5), (-1.9, -2.9), (-1.9, 6.8), (-1.55, 7.15)], pcbnew.B_Cu),
    ("IO2", 0.2, [(-3.5, -2.5), (-1.71, -2.5)]),
    ("VSERVO", 0.8, [(6.3, 9.45), (4.2, 9.45), (1.15, 9.45), (0.2, 9.45), (0.2, 12.0)]),
]
POWER_VIAS = [("SERVO_EN", (-1.55, 7.15)), ("SERVO_EN", (-1.3, -3.5)), ("SERVO_EN", (-3.1, 7.5))]
POURS = [("VBUS", [(-7.1, 4.9), (-5.1, 4.9), (-5.1, 12.1), (-7.1, 12.1)]),
         ("+5V", [(-4.3, 4.1), (0.6, 4.1), (0.6, 5.5), (3.2, 6.3), (3.2, 7.7), (0.7, 7.7), (0.7, 6.4), (-1.4, 6.4), (-1.4, 7.4), (-4.3, 7.4)]),
         ("VSERVO", [(-0.2, 8.9), (7.2, 8.9), (7.2, 10.2), (1.2, 10.2), (1.2, 12.9), (-0.8, 12.9), (-0.8, 10.2), (-0.2, 10.2)])]


def load(fpid):
    lib, name = fpid.split(":")
    path = LOCAL if lib == "Squeeze" else os.path.join(FPDIR, lib + ".pretty")
    fp = pcbnew.FootprintLoad(path, name)
    if fp is None:
        raise SystemExit(f"footprint not found: {fpid}")
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def no_outline(fp):
    """D2, D3: no silkscreen. They have no direction, and there is no room for it."""
    for g in list(fp.GraphicalItems()):
        if g.GetLayer() == pcbnew.F_SilkS and g.GetClass() == "MGRAPHIC":
            fp.Delete(g)


# Pads that stay solid to the GND pour: they carry the chips' heat or the servo's and the clamp's current
SOLID_PADS = {("U1", "49"), ("U3", "7"), ("U5", "2"), ("D4", "2"), ("C17", "2"), ("C18", "2")}


def set_reliefs(board):
    """Thermal relief on every GND pad but SOLID_PADS, so small parts heat evenly and wires can be soldered."""
    for z in board.Zones():
        if not z.GetIsRuleArea():
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    for f in board.GetFootprints():
        for p in f.Pads():
            solid = (f.GetReference(), p.GetNumber()) in SOLID_PADS
            p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_INHERITED)


def seg(board, a, b, layer=pcbnew.Edge_Cuts, w=0.1):
    s = pcbnew.PCB_SHAPE(board)
    s.SetShape(pcbnew.SHAPE_T_SEGMENT)
    s.SetStart(V(*a)); s.SetEnd(V(*b)); s.SetLayer(layer); s.SetWidth(mm(w))
    board.Add(s)


def y_edge(x):
    """Top edge (y < 0) of the ellipse at x."""
    return -EB * math.sqrt(max(0.0, 1 - (x / EA) ** 2))


NECK = 2.95                                 # half width of the tab neck


def ellipse_points(n=720):
    """The ellipse with a flat at the USB tail and a round-ended slot cut in at each screw boss."""
    xe = EA * math.sqrt(1 - (NOTCH_R / EB) ** 2)                          # where the slot's sides meet the ellipse
    slot = [(xe, -NOTCH_R)] + [(NOTCH_X - NOTCH_R * math.sin(math.pi * k / 48), -NOTCH_R * math.cos(math.pi * k / 48))
                               for k in range(49)] + [(xe, NOTCH_R)]
    pts = list(slot)
    for k in range(n):
        x, y = EA * math.cos(2 * math.pi * k / n), min(EB * math.sin(2 * math.pi * k / n), FLAT_Y)
        if abs(y) > NOTCH_R:
            pts.append((x, y))
        elif x < 0 and slot:
            pts += [(-a, -c) for a, c in slot]; slot = []
    return pts


def outline_loop():
    """Board + LED tab, joined by one neck."""
    x0, y0, x1, y1 = TAB
    outer, spliced = [], False
    for x, y in ellipse_points():
        if y < 0 and abs(x) < NECK:
            if not spliced:
                spliced = True
                outer += [(-NECK, y_edge(-NECK)), (-NECK, y1), (x0, y1), (x0, y0), (x1, y0), (x1, y1), (NECK, y1),
                          (NECK, y_edge(NECK))]
            continue
        outer.append((x, y))
    return outer


def add_outline(board):
    loop = outline_loop()
    for a, b in zip(loop, loop[1:] + loop[:1]):
        seg(board, a, b, w=0.05)
    return [p for p in ellipse_points()]


def add_mouse_bites(board):
    """0.5 mm non-plated holes on the board edge line across the neck: snap the tab off there."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference("MB1"); fp.SetValue("mouse bites"); fp.Reference().SetVisible(False); fp.Value().SetVisible(False)
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    board.Add(fp)
    fp.SetPosition(V(0, 0))
    for sx in (-1, 1):
        for x in (0.375, 1.125, 1.875, 2.625):                       # 0.5 mm holes, 0.25 mm apart
            pad = pcbnew.PAD(fp)
            pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
            pad.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
            pad.SetSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5))); pad.SetDrillSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5)))
            pad.SetLayerSet(pad.UnplatedHoleMask())
            fp.Add(pad)
            pad.SetPos0(pcbnew.VECTOR2I(mm(sx * x), mm(y_edge(x) - 0.1)))   # relative to the footprint at (0, 0)
            pad.SetPosition(V(sx * x, y_edge(x) - 0.1))


def place(board):
    nets = {}
    for n in sorted({n for p in PT.PARTS for n in p["nets"].values() if n}):
        ni = pcbnew.NETINFO_ITEM(board, n)
        board.Add(ni)
        nets[n] = ni
    for p in PT.PARTS:
        fp = load(p["fp"])
        fp.SetReference(p["ref"])
        fp.SetValue(p["value"])
        board.Add(fp)
        x, y, r = PLACE[p["ref"]]
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(r)
        for pad in fp.Pads():
            n = p["nets"].get(pad.GetName())
            if n:
                pad.SetNet(nets[n])
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5)))
        fp.Reference().SetTextThickness(mm(0.08))
        fp.Reference().SetVisible(False)                 # too dense for designators; see docs/pcb.png
        if p["ref"] in ("D2", "D3"):
            no_outline(fp)
        if not p["placed"]:
            fp.SetAttributes(fp.GetAttributes() | pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES)
    return nets


def zone(board, net, layer, pts, prio=0, clearance=0.2):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    if net is not None:
        z.SetNet(net)
    ol = z.Outline()
    ol.NewOutline()
    for x, y in pts:
        ol.Append(mm(OX + x), mm(OY + y))
    z.SetLocalClearance(mm(clearance))
    z.SetMinThickness(mm(0.2))
    z.SetAssignedPriority(prio)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)        # reliefs, except SOLID_PADS
    z.SetThermalReliefGap(mm(0.25))
    z.SetThermalReliefSpokeWidth(mm(0.3))
    board.Add(z)
    return z


def thermal_vias(board, nets):
    gnd = nets["GND"]
    pts = []
    u1 = board.FindFootprintByReference("U1")
    for pad in u1.Pads():
        if pad.GetName() == "49":
            pts.append(pad.GetPosition())
    u3 = board.FindFootprintByReference("U3").GetPosition()
    for dy in (-0.5, 0.0, 0.5):                                              # under the LDO (EP 1.0 x 1.6)
        pts.append(pcbnew.VECTOR2I(u3.x, u3.y + mm(dy)))
    for p in pts:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(p); v.SetWidth(mm(VIA_D)); v.SetDrill(mm(VIA_H)); v.SetNet(gnd)
        board.Add(v)


KEEP = {"VBAT_SENSE": "V5_SENSE", "CHG_N": "IO8", **{n: n for n in (
    "+3V3", "SDA", "SCL", "EN", "IO2", "BOOT", "TXD", "SERVO_EN", "SERVO_PWM", "USB_DP", "USB_DN", "LED_R", "LED_G", "LED_B",
    "LED_RK", "LED_GK", "LED_BK", "TAB_A", "TAB_R", "TAB_G", "TAB_B")}}


def keep_tracks(board, nets, old):
    """Rev B: carry over rev A's finished tracks (ae1fd4b, git show) on the half of the board that did not change. Whatever
    touches something new, or then leads nowhere, is dropped; route.py draws the rest."""
    CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    pads = [q for f in board.GetFootprints() for q in f.Pads()]
    fixed = list(board.GetTracks())
    kept = []
    for t in old.GetTracks():
        n = KEEP.get(t.GetNetname())
        c = t.GetPosition()
        if t.GetNetname() == "GND" and abs(c.x - mm(OX - 11)) < mm(3.2) and c.y < mm(OY - 9.6):
            n = "GND"                                                 # around the pressure sensor: its vias stay clear of it
        if not n or n == "SERVO_EN" and max(t.GetStart().y, t.GetEnd().y) > mm(OY - 5) and t.GetStart().x > mm(OX - 2):    # its end moved
            continue
        new = pcbnew.PCB_VIA(board) if t.GetClass() == "PCB_VIA" else pcbnew.PCB_TRACK(board)
        if t.GetClass() == "PCB_VIA":
            new.SetPosition(t.GetPosition()); new.SetDrill(t.GetDrillValue())
        else:
            new.SetStart(t.GetStart()); new.SetEnd(t.GetEnd()); new.SetLayer(t.GetLayer())
        new.SetWidth(min(t.GetWidth(), mm(0.25)) if n == "GND" and t.GetClass() != "PCB_VIA" else t.GetWidth()); new.SetNet(nets[n])
        if any(o.GetNetCode() != new.GetNetCode() and o.IsOnLayer(l) and new.IsOnLayer(l)
               and o.GetEffectiveShape(l).Collide(new.GetEffectiveShape(l), mm(CLEAR)) for o in pads + fixed for l in CU):
            continue
        if any(q.HasHole() and q.GetNetCode() != new.GetNetCode() and q.GetEffectiveHoleShape().Collide(new.GetEffectiveShape(new.GetLayer()), mm(0.25)) for q in pads):
            continue
        kept.append(new)
    def ends(t):
        return [(t.GetPosition(), None)] if t.GetClass() == "PCB_VIA" else [(t.GetStart(), t.GetLayer()), (t.GetEnd(), t.GetLayer())]
    def anchored(t):
        """A via must join copper on two layers."""
        if t.GetClass() != "PCB_VIA" or t.GetNetname() == "GND":
            return True
        lays = {o.GetLayer() for o in kept + fixed if o.GetClass() != "PCB_VIA" and o.GetNetCode() == t.GetNetCode() and o.HitTest(t.GetPosition())}
        return len(lays) > 1 or (lays and any(q.GetNetCode() == t.GetNetCode() and q.HitTest(t.GetPosition()) for q in pads))

    def joined(t, p, lay):
        n = t.GetNetCode()
        if lay is None and t.GetNetname() == "GND":
            return True
        return any(q.GetNetCode() == n and (lay is None or q.IsOnLayer(lay)) and q.HitTest(p) for q in pads) or \
            any(o is not t and o.GetNetCode() == n and (lay is None or o.IsOnLayer(lay)) and o.HitTest(p) for o in kept + fixed)
    while True:
        loose = [t for t in kept if not anchored(t) or not all(joined(t, p, l) for p, l in ends(t))]
        if not loose:
            break
        kept = [t for t in kept if not any(t is x for x in loose)]
    for t in kept:
        board.Add(t)
    print("kept tracks and vias:", len(kept))


def gnd_fanout(board, nets):
    """A 0.45/0.2 mm GND via beside every GND SMD pad (fan-out before routing), so no pad is left on a
    top-layer pour island the autorouter fences in. Tries the pad's outward direction first, then around."""
    gnd = nets["GND"]
    gc = gnd.GetNetCode()
    edge = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(edge)
    edge.Deflate(mm(0.5), 16)
    others = [q for f in board.GetFootprints() for q in f.Pads() if q.GetNetCode() != gc]
    others += [t for t in board.GetTracks() if t.GetNetCode() != gc]                      # POWER_TRACKS
    holes = [(q.GetPosition(), q.GetDrillSize().x / 2) for f in board.GetFootprints() for q in f.Pads() if q.HasHole()]
    holes += [(t.GetPosition(), t.GetDrillValue() / 2) for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    vias = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]

    def ok(pos, track_from):
        circ = pcbnew.SHAPE_CIRCLE(pos, mm(0.225 + 0.15))
        seg = pcbnew.SHAPE_SEGMENT(track_from, pos, mm(0.25))
        for q in others:
            for lay in CU:
                if q.IsOnLayer(lay) and q.GetEffectiveShape(lay).Collide(circ, 0):
                    return False
            if q.IsOnLayer(pcbnew.F_Cu) and q.GetEffectiveShape(pcbnew.F_Cu).Collide(seg, mm(0.15)):
                return False
        if any((h - pos).EuclideanNorm() < r + mm(0.1 + 0.25) for h, r in holes):
            return False
        if any((v - pos).EuclideanNorm() < mm(0.45 + 0.15) for v in vias):
            return False
        return edge.Contains(pos)

    skip = {("U1", "49"), ("U3", "7")}                   # exposed pads: thermal vias already
    added = 0
    for f in board.GetFootprints():
        if f.GetReference().startswith(("TP", "J", "MB")):
            continue
        if f.GetReference() == "U4" and any(t.GetClass() == "PCB_VIA" and (t.GetPosition() - f.GetPosition()).EuclideanNorm() < mm(3) for t in board.GetTracks()):
            continue                                                       # carried over
        fc = f.GetPosition()
        for q in f.Pads():
            if q.GetNetCode() != gc or q.HasHole() or (f.GetReference(), q.GetName()) in skip:
                continue
            c = q.GetPosition()
            d = c - fc
            base = math.atan2(d.y, d.x) if (d.x or d.y) else 0.0
            done = False
            for dist in (0.75, 0.9, 1.1, 1.3):
                for k in (0, 1, -1, 2, -2, 3, -3, 4, -4, 6, -6, 8):
                    a = base + k * math.pi / 8
                    pos = pcbnew.VECTOR2I(c.x + mm(dist * math.cos(a)), c.y + mm(dist * math.sin(a)))
                    if ok(pos, c):
                        t = pcbnew.PCB_TRACK(board); t.SetStart(c); t.SetEnd(pos); t.SetWidth(mm(0.25))
                        t.SetLayer(pcbnew.F_Cu); t.SetNet(gnd); board.Add(t)
                        v = pcbnew.PCB_VIA(board); v.SetPosition(pos); v.SetWidth(mm(0.45)); v.SetDrill(mm(0.2))
                        v.SetNet(gnd); board.Add(v)
                        vias.append(pos); holes.append((pos, mm(0.1)))
                        added += 1; done = True
                        break
                if done:
                    break
    return added


def setup(board):
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(THICK))
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_MinClearance = mm(CLEAR)
    ds.m_ViasMinSize = mm(0.45)
    ds.m_MinThroughDrill = mm(0.2)
    ds.m_CopperEdgeClearance = mm(0.25)                  # JLC routed edge: 0.2 mm min (the ellipse polygon rounds)
    nc = ds.m_NetSettings.m_DefaultNetClass
    nc.SetTrackWidth(mm(TRACK)); nc.SetClearance(mm(CLEAR)); nc.SetViaDiameter(mm(VIA_D)); nc.SetViaDrill(mm(VIA_H))


def main():
    # start from a fresh project file: autoroute.py adds net classes to it, and they must not pile up
    for ext in (".kicad_pro", ".kicad_prl"):
        if os.path.exists(OUT[:-len(".kicad_pcb")] + ext):
            os.remove(OUT[:-len(".kicad_pcb")] + ext)
    old = pcbnew.LoadBoard(os.environ["OLD_BOARD"]) if os.environ.get("OLD_BOARD") else None
    board = pcbnew.BOARD()
    setup(board)
    pts = add_outline(board)
    nets = place(board)
    set_reliefs(board)
    add_mouse_bites(board)
    for t, x, y, s in SILK:
        tx = pcbnew.PCB_TEXT(board)
        tx.SetText(t); tx.SetPosition(V(x, y)); tx.SetLayer(pcbnew.F_SilkS)
        tx.SetTextSize(pcbnew.VECTOR2I(mm(s), mm(s))); tx.SetTextThickness(mm(0.15))
        board.Add(tx)
    shrink = [(x * 0.999, y * 0.999) for x, y in pts]
    for lay in (pcbnew.In1_Cu, pcbnew.F_Cu, pcbnew.B_Cu):
        zone(board, nets["GND"], lay, shrink, prio=0)
    for n, w, pts, *lay in POWER_TRACKS:
        for a, b in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board); t.SetStart(V(*a)); t.SetEnd(V(*b)); t.SetWidth(mm(w))
            t.SetLayer(*(lay or [pcbnew.F_Cu])); t.SetNet(nets[n]); board.Add(t)
    for n, p in POWER_VIAS:
        v = pcbnew.PCB_VIA(board); v.SetPosition(V(*p)); v.SetWidth(mm(VIA_D)); v.SetDrill(mm(VIA_H)); v.SetNet(nets[n]); board.Add(v)
    thermal_vias(board, nets)
    if old:
        keep_tracks(board, nets, old)
    print("GND fan-out vias:", gnd_fanout(board, nets))
    board.Save(OUT)
    # zone filling is reliable only on a board loaded from disk (as brim's gen_pcb.py)
    board = pcbnew.LoadBoard(OUT)
    board.BuildConnectivity()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    board.Save(OUT)
    print("wrote", os.path.relpath(OUT), len(PT.PARTS), "footprints")


if __name__ == "__main__":
    main()
