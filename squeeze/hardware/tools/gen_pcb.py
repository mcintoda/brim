#!/usr/bin/env python3
"""Build squeeze/hardware/kicad/squeeze.kicad_pcb from parts.py (KiCad 7 pcbnew API).

Board: 4 layers, 1.6 mm. The USB-C socket and the parts of its input are on the underside, everything else on top (two-sided JLC assembly).
  * Outline: the base pocket's ellipse (43.2 x 33.2 mm) with notches for the two base screw bosses,
    a flat at the front, and a break-off LED tab (mouse bites) above the top edge.
  * In1 = solid GND, F.Cu / B.Cu GND pours, In2 = signals. Up to 1.5 A of 5 V runs on the top layer (POWER_TRACKS, POURS).
  * Placement and GND fan-out vias here; routing by autoroute.py (Freerouting) + route.py.

Rev C was made like this (OLD_BOARD is rev B's board file, whose finished tracks are kept):
    git show 86643be:squeeze/hardware/kicad/squeeze.kicad_pcb > /tmp/revB.kicad_pcb
    OLD_BOARD=/tmp/revB.kicad_pcb python3 gen_pcb.py;  widen.py;  tidy.py (TIDY_ONLY = every net except USB_DP, USB_DN,
    VBUS, CC1, CC2, SERVO_PWM);  widen.py;  stitch.py;  drc.py, check_tracks.py;  jlc_outputs.py;  check_dfm.py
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
FLAT_Y = 13.5                               # front edge
TAB = (-4.2, -30.4, 4.2, -18.1)             # LED tab (x0, y0, x1, y1), joined by one 5.9 mm neck with mouse bites (JLC: at least 5 mm)
THICK = 1.6                                 # stiff: a plug pushed in bends it between the chassis pins

TRACK, CLEAR, VIA_D, VIA_H = 0.2, 0.15, 0.5, 0.25


def mm(v):
    return int(round(v * 1e6))


def V(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ---------------------------------------------------------------- placement (x, y, rotation deg)
PLACE = {
    # ESP32 module left of the middle, its antenna at the back edge (ANTENNA: no copper there on any layer). Its USB pins face the socket
    "U1": (-4.0, -5.9, 0),
    "C31": (-11.95, -5.6, 180), "C30": (-12.5, -6.9, 180), "R31": (-11.95, -4.1, 0), "C32": (-11.95, -1.6, 180), "R30": (-11.95, -0.5, 0),
    # pressure sensor at the left, far from the warm LDO; pull-ups of its data lines and of GPIO8
    "U4": (-13.2, 6.2, 270), "C25": (-15.4, 6.2, 90), "R6": (-14.2, 8.9, 0), "R7": (-14.2, 9.9, 0), "R32": (-2.85, 3.45, 0),
    # LED: series diodes and resistors, and the socket for its cable at the right, away from the antenna
    "D5": (14.4, 5.2, 0), "R16": (4.95, -8.0, 0), "R17": (4.95, -7.05, 0), "R18": (4.95, -6.1, 0), "J4": (11.0, -5.9, 0),
    # 5 V sense near GPIO0
    "C24": (-9.4, 3.4, 0), "R5": (-9.4, 4.4, 0), "R4": (-9.1, 5.7, 180),
    # underside ("B"): the USB-C socket in the middle of the unit, long side front to back; protectors, CC resistors and fuse beside it
    "J1": (0.0, 0.0, 90, "B"), "R13": (-4.0, -2.2, 180, "B"), "R12": (-4.0, 1.6, 180, "B"), "D3": (4.0, -0.8, 90, "B"), "D2": (4.0, 0.8, 270, "B"),
    "R20": (3.79, -2.1, 180), "R21": (3.79, -0.9, 180),
    "F1": (4.0, 4.6, 270, "B"), "D4": (0.4, 5.0, 0),
    # servo switch between the fuse and the servo wires
    "U5": (0.2, 8.3, 270), "C16": (2.6, 7.63, 270), "C19": (-2.15, 8.6, 90), "R10": (-3.95, 8.6, 0),
    "C17": (4.2, 8.5, 90), "C18": (6.3, 8.5, 90), "D6": (9.3, 8.9, 90), "R11": (7.6, 12.0, 180), "J2": (2.4, 12.0, 0),
    # servo current: sense resistor beside the servo wires, monitor next to it
    "R19": (-2.6, 11.5, 270), "U6": (-7.5, 10.85, 270), "C26": (-8.15, 8.3, 0),
    # 3.3 V
    "U3": (7.0, 1.5, 0), "C15": (4.2, 1.6, 270), "C14": (10.0, 1.7, 90),
    # test pads
    "TP1": (-3.4, 5.6, 0), "TP2": (16.9, -6.6, 0), "TP5": (-17.4, -5.0, 0), "TP3": (-17.6, 5.0, 0), "TP6": (12.6, 1.5, 0),
    # LED tab
    "D1": (0.0, -21.1, 0), "J5": (0.0, -27.3, 0, "B"),
}
SILK = [  # (text, x, y, size). Wire labels sit beside the pad they name (pad 1 is the square one).
    # J2 pads at x 0.2 / 2.4 / 4.6: 1 5V (servo red), 2 GND (brown), 3 signal (orange)
    ("5V", 0.0, 10.75, 0.8), ("GND", 2.4, 10.75, 0.8), ("SIG", 4.7, 10.75, 0.8), ("SERVO", 11.8, 12.0, 0.8),
    ("LIGHT", 11.0, -10.0, 0.8),
    ("rev C", -13.8, -9.6, 1.0),
]
# 5 V, up to 1.5 A, and the regulator: tracks laid before the autorouter runs (net, width, points, layer), and the copper areas that widen.py
# adds around them afterwards (net, corners)
B = pcbnew.B_Cu
POWER_TRACKS = [
    # LDO: ground, output, input
    ("GND", 0.4, [(7.89, 1.5), (7.0, 1.5)]), ("GND", 0.4, [(6.11, 2.15), (7.0, 2.15)]),
    ("+3V3", 0.4, [(6.11, 1.5), (6.11, 0.85), (4.2, 0.85)]), ("+5V", 0.4, [(7.89, 0.85), (8.5, 0.85), (8.5, 2.6)]),
    # 3.3 V straight to the module, under it between two rows of its ground vias
    ("+3V3", 0.4, [(6.11, 0.85), (6.11, 0.0), (6.7, -0.59)]), ("+3V3", 0.4, [(6.7, -0.59), (6.7, -1.5), (3.64, -4.56), (-10.46, -4.56), (-10.75, -4.85)], pcbnew.In2_Cu),
    ("+3V3", 0.4, [(-10.75, -4.85), (-10.75, -5.6)]), ("+3V3", 0.4, [(-9.9, -5.6), (-11.47, -5.6)]),
    ("TAB_A", 0.2, [(-0.625, -20.625), (-1.2, -20.625), (-1.5, -20.925), (-1.5, -23.4)]), ("TAB_A", 0.2, [(-1.5, -23.4), (-1.5, -25.3)], B),
    ("TAB_R", 0.2, [(-0.625, -21.575), (-0.625, -23.4)]), ("TAB_R", 0.2, [(-0.625, -23.4), (-0.5, -23.525), (-0.5, -25.3)], B),
    ("TAB_G", 0.2, [(0.625, -21.575), (0.625, -23.4)]), ("TAB_G", 0.2, [(0.625, -23.4), (0.5, -23.525), (0.5, -25.3)], B),
    ("TAB_B", 0.2, [(0.625, -20.625), (1.2, -20.625), (1.5, -20.925), (1.5, -23.4)]), ("TAB_B", 0.2, [(1.5, -23.4), (1.5, -25.3)], B),
    # USB: from the socket past the protectors, up beside the 22 ohm resistors and into the module: about 12 mm in all
    ("USB_DP", 0.2, [(0.805, 0.25), (0.25, 0.25), (-0.25, -0.25), (-0.805, -0.25)], B),
    ("USB_DP", 0.2, [(0.805, 0.25), (3.5, 0.25), (3.7, 0.45), (4.93, 0.45), (5.38, 0.0), (5.38, -1.85), (5.13, -2.1), (4.85, -2.1)], B), ("USB_DP", 0.2, [(4.85, -2.1), (4.26, -2.1)]),
    ("USB_DP_U", 0.2, [(3.28, -2.1), (2.85, -2.1), (2.6, -1.85), (2.6, -1.05), (2.35, -0.8), (1.9, -0.8)]),
    ("USB_DN", 0.2, [(0.805, -0.25), (3.5, -0.25), (3.7, -0.45), (4.6, -0.45), (4.85, -0.7)], B), ("USB_DN", 0.2, [(4.85, -0.7), (4.65, -0.9), (4.26, -0.9)]),
    ("USB_DN_U", 0.2, [(3.28, -0.9), (3.28, 0.05), (3.08, 0.25), (2.55, 0.25), (2.3, 0.0), (1.9, 0.0)]),
    ("USB_DN", 0.2, [(-0.805, 0.25), (-1.55, 0.25)], B), ("USB_DN", 0.2, [(-1.55, 0.25), (2.25, 0.25), (2.75, -0.25)], pcbnew.In2_Cu),
    ("GND", 0.2, [(4.0, -1.15), (4.1, -1.25), (4.73, -1.25), (4.9, -1.42)], B), ("GND", 0.3, [(4.0, 1.15), (4.65, 1.15), (5.0, 1.5)], B),
    ("CC2", 0.2, [(-0.805, -0.7), (-2.55, -0.7), (-3.0, -1.15), (-3.0, -1.95), (-3.25, -2.2), (-3.49, -2.2)], B), ("CC1", 0.2, [(0.805, 0.75), (2.75, 0.75)], B),
    ("VBUS", 0.3, [(-0.805, -1.25), (1.5, -1.25), (1.7, -1.45)], B), ("VBUS", 0.3, [(-0.805, 1.25), (1.5, 1.25), (1.7, 1.45)], B),
    ("VBUS", 0.6, [(1.7, -1.45), (2.9, -1.45), (4.25, -2.8), (5.45, -2.8), (5.95, -2.3), (5.95, 2.45), (5.2, 3.2), (4.0, 3.2)], B),    # round the USB lines
    ("VBUS", 0.6, [(1.7, 1.45), (2.9, 1.45), (4.0, 2.55), (4.0, 3.2)], B),
    ("SERVO_SIG", 0.2, [(7.09, 12.0), (4.6, 12.0)]),
    ("VSERVO", 0.8, [(6.3, 9.45), (8.45, 9.45), (9.3, 10.3)]),
    # servo current through R19 to the red wire; two thin sense tracks from its pads to U6
    ("VSERVO", 0.6, [(0.2, 9.44), (0.2, 10.72), (-2.6, 10.72)]), ("SERVO_5V", 0.8, [(-2.6, 12.41), (-0.21, 12.41), (0.2, 12.0)]),
    ("VSERVO", 0.2, [(-2.6, 10.59), (-3.9, 10.59), (-4.78, 9.71), (-6.525, 9.71)]),
    ("SERVO_5V", 0.2, [(-2.6, 12.41), (-3.6, 12.41), (-5.36, 10.65), (-6.975, 10.65), (-7.175, 10.45), (-7.175, 9.71)]),
    ("+3V3", 0.3, [(-8.475, 8.3), (-8.475, 9.71)]),
    ("GND", 0.3, [(-7.825, 9.71), (-7.825, 8.3)]), ("GND", 0.3, [(-7.67, 8.3), (-7.15, 8.3), (-6.95, 8.1)]), ("GND", 0.3, [(-7.175, 11.99), (-7.175, 12.95)]),
    # blue LED line, under the module between its ground vias
    ("LED_B", 0.2, [(-3.2, 1.7), (-3.2, -0.15), (-3.02, -0.33), (-3.02, -6.45)]), ("LED_B", 0.2, [(4.35, -6.1), (4.35, -5.42)]),
    ("LED_B", 0.2, [(-3.02, -6.45), (3.32, -6.45), (4.35, -5.42)], pcbnew.In2_Cu),
    # the module's ground pads: straight to a via each, the row in front of the antenna inwards
    *(("GND", 0.3, [(round(-8.8 + 0.8 * i, 2), -8.1), (round(-8.8 + 0.8 * i, 2), -7.2)]) for i in range(13)),
    *(("GND", 0.3, [(-9.9, y), (-10.65, y)]) for y in (-7.2, -6.4, 0.8)), ("GND", 0.3, [(-7.2, 1.7), (-7.2, 2.5)]),
    # pressure sensor: each ground pad to its own via
    ("GND", 0.2, [(-13.2, 6.96), (-13.2, 7.8)]), ("GND", 0.2, [(-12.7, 5.44), (-12.7, 4.9)]), ("GND", 0.2, [(-13.96, 6.45), (-14.5, 6.45)]),
    ("GND", 0.2, [(-13.7, 6.96), (-13.7, 7.45)]), ("GND", 0.2, [(-13.7, 5.44), (-13.7, 4.95)]),
    ("GND", 0.3, [(-0.805, -2.75), (0.805, -2.75)], B), ("GND", 0.3, [(-0.805, 2.75), (0.805, 2.75)], B),
]
POWER_VIAS = [("LED_B", (-3.02, -6.45)), ("LED_B", (4.35, -5.42)), ("GND", (-6.95, 8.1)), ("GND", (-7.175, 12.95)),
              ("TAB_A", (-1.5, -23.4)), ("TAB_R", (-0.625, -23.4)), ("TAB_G", (0.625, -23.4)), ("TAB_B", (1.5, -23.4)),
              ("USB_DP", (4.85, -2.1)), ("USB_DN", (4.85, -0.7)), ("USB_DN", (2.75, -0.25)), ("USB_DN", (-1.55, 0.25)), ("CC1", (2.75, 0.75)), ("+3V3", (6.7, -0.59)), ("+3V3", (-10.75, -4.85)),
              ("GND", (4.9, -1.42)), ("GND", (5.0, 1.5)),
              ("+5V", (5.3, 5.6)), ("+5V", (5.3, 6.3)), ("+5V", (6.0, 5.6)), ("+5V", (6.0, 6.3)),
              *(("GND", (round(-8.8 + 0.8 * i, 2), -7.2)) for i in range(13)), *(("GND", (-10.65, y)) for y in (-7.2, -6.4, 0.8)), ("GND", (-7.2, 2.5)),
              ("GND", (-13.2, 7.8)), ("GND", (-12.7, 4.9)), ("GND", (-14.5, 6.45)), ("GND", (-13.7, 7.45)), ("GND", (-13.7, 4.95)),
              *(("GND", (x, -8.35)) for x in (-16.0, -14.8, -13.6, -12.4, 3.4, 6.4))]     # a row of ground vias in front of the antenna
SMALL_VIAS = {("USB_DN", (2.75, -0.25)), ("CC1", (2.75, 0.75))}
# the antenna's strip at the back edge: no track, via or pour on any layer (x0, y0, x1, y1)
ANTENNA = (-21.6, -16.75, 21.6, -8.78)
POURS = [
         ("+5V", [(3.1, 5.0), (6.4, 5.0), (6.4, 6.7), (3.1, 6.7)], B),
         ("+5V", [(-1.6, 4.1), (0.6, 4.1), (0.6, 5.5), (3.0, 5.6), (4.6, 3.9), (5.9, 2.95), (7.45, 2.95), (7.6, 2.8), (7.6, 1.95), (8.3, 1.95), (9.0, 2.1), (10.9, 2.1), (10.9, 3.4), (8.5, 3.4), (6.9, 5.0), (6.9, 5.4), (5.6, 6.8), (3.2, 6.8), (3.2, 7.7),
                  (0.7, 7.7), (0.7, 6.4), (-1.6, 6.4)]),
         ("VSERVO", [(-0.2, 8.9), (7.2, 8.9), (8.6, 8.9), (9.35, 9.65), (10.0, 9.65), (10.0, 10.95), (8.7, 10.95), (7.95, 10.2), (1.3, 10.2), (1.3, 11.0), (-1.7, 11.0), (-1.9, 11.2), (-3.3, 11.2), (-3.3, 9.95), (-1.9, 9.95),
                     (-1.55, 10.3), (-0.2, 10.3)]),
         ("SERVO_5V", [(-3.3, 11.8), (-1.9, 11.8), (-1.6, 11.5), (0.2, 11.5), (0.95, 12.0), (0.95, 12.75), (0.2, 13.0), (-3.3, 13.0)])]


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
SOLID_PADS = {("U1", "49"), ("U3", "7"), ("U5", "2"), ("D2", "2"), ("D3", "2"), ("D4", "2"), ("D6", "2"), ("C17", "2"), ("C18", "2"),
              *(("J1", n) for n in ("A4", "A9", "B4", "B9")), ("F1", "1"), ("F1", "2"), ("R19", "1"), ("R19", "2")}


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
    """The ellipse with a flat at the front and a round-ended slot cut in at each screw boss."""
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
        x, y, r, *side = PLACE[p["ref"]]
        if p["ref"] in ("D2", "D3"):
            no_outline(fp)
        fp.SetPosition(V(x, y))
        if side:
            fp.Flip(V(x, y), False)
        fp.SetOrientationDegrees(r)
        for pad in fp.Pads():
            n = p["nets"].get(pad.GetName())
            if n:
                pad.SetNet(nets[n])
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.5), mm(0.5)))
        fp.Reference().SetTextThickness(mm(0.08))
        fp.Reference().SetVisible(False)                 # too dense for designators; see docs/pcb.png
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


def antenna_keepout(board):
    x0, y0, x1, y1 = ANTENNA
    z = pcbnew.ZONE(board); z.SetIsRuleArea(True); z.SetZoneName("antenna: no copper")
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowCopperPour(True); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET(); [ls.AddLayer(l) for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)]
    z.SetLayerSet(ls); ol = z.Outline(); ol.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        ol.Append(mm(OX + x), mm(OY + y))
    board.Add(z)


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


KEEP = {n: n for n in (
    "GND", "+3V3", "+5V", "VSERVO", "SW_CT", "SDA", "SCL", "EN", "CC1", "CC2", "IO2", "IO8", "BOOT", "TXD", "SERVO_EN", "SERVO_PWM", "SERVO_SIG", "V5_SENSE", "LED_A", "LED_R",
    "LED_G", "LED_B", "LED_RK", "LED_GK", "LED_BK", "TAB_A", "TAB_R", "TAB_G", "TAB_B")}


RELAID = {}


def keep_tracks(board, nets, old):
    """Carry over the finished tracks of the board before (OLD_BOARD) where nothing changed. Whatever
    touches something new, or then leads nowhere, is dropped; route.py draws the rest."""
    CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    pads = [q for f in board.GetFootprints() for q in f.Pads()]
    fixed = list(board.GetTracks())
    kept = []
    for t in old.GetTracks():
        n = KEEP.get(t.GetNetname())
        if not n:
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
        if t.GetClass() == "PCB_VIA" and any(o.GetClass() == "PCB_VIA" and (o.GetPosition() - new.GetPosition()).EuclideanNorm() < mm(0.5) for o in fixed):
            continue                                                      # laid again above
        if t.GetClass() != "PCB_VIA" and any(o.GetClass() != "PCB_VIA" and o.GetNetCode() == new.GetNetCode() and o.GetLayer() == t.GetLayer()
                                             and o.HitTest(t.GetStart(), mm(0.1)) and o.HitTest(t.GetEnd(), mm(0.1)) for o in fixed):
            continue                                                      # laid again above
        if t.GetNetname() in RELAID and t.GetLayerName() in RELAID[t.GetNetname()]:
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
    own = [q for f in board.GetFootprints() for q in f.Pads() if q.GetNetCode() == gc]
    others += [t for t in board.GetTracks() if t.GetNetCode() != gc]                      # POWER_TRACKS
    holes = [(q.GetPosition(), q.GetDrillSize().x / 2) for f in board.GetFootprints() for q in f.Pads() if q.HasHole()]
    holes += [(t.GetPosition(), t.GetDrillValue() / 2) for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    vias = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]

    def ok(pos, track_from, side):
        circ = pcbnew.SHAPE_CIRCLE(pos, mm(0.225 + 0.15))
        seg = pcbnew.SHAPE_SEGMENT(track_from, pos, mm(0.25))
        if any(q.GetEffectiveShape(l).Collide(pcbnew.SHAPE_CIRCLE(pos, mm(0.225 + 0.05)), 0) for q in own for l in CU if q.IsOnLayer(l)):
            return False                                                      # a hole in a solder pad drains it
        for q in others:
            for lay in CU:
                if q.IsOnLayer(lay) and q.GetEffectiveShape(lay).Collide(circ, 0):
                    return False
            if q.IsOnLayer(side) and q.GetEffectiveShape(side).Collide(seg, mm(0.15)):
                return False
        if any((h - pos).EuclideanNorm() < r + mm(0.1 + 0.25) for h, r in holes):
            return False
        if any((v - pos).EuclideanNorm() < mm(0.45 + 0.15) for v in vias):
            return False
        return edge.Contains(pos) and pos.y > mm(OY + ANTENNA[3] + 0.3)

    skip = {("U1", "49"), ("U3", "7")}                   # exposed pads: thermal vias already
    added = 0
    for f in board.GetFootprints():
        if f.GetReference().startswith(("TP", "J2", "J4", "J5", "MB")):
            continue
        if f.GetReference() == "U4" and any(t.GetClass() == "PCB_VIA" and (t.GetPosition() - f.GetPosition()).EuclideanNorm() < mm(3) for t in board.GetTracks()):
            continue                                                       # carried over
        fc = f.GetPosition()
        side = pcbnew.B_Cu if f.IsFlipped() else pcbnew.F_Cu
        for q in f.Pads():
            if q.GetNetCode() != gc or q.HasHole() or (f.GetReference(), q.GetName()) in skip:
                continue
            c = q.GetPosition()
            if any(t.GetClass() != "PCB_VIA" and t.GetNetCode() == gc and t.IsOnLayer(side) and (q.HitTest(t.GetStart()) or q.HitTest(t.GetEnd()))
                   for t in board.GetTracks()):
                continue                                                   # carried over, or laid by hand
            d = c - fc
            base = math.atan2(d.y, d.x) if (d.x or d.y) else 0.0
            done = False
            for dist in (0.75, 0.9, 1.1, 1.3, 1.6):
                for k in (0, 1, -1, 2, -2, 3, -3, 4, -4, 6, -6, 8):
                    a = base + k * math.pi / 8
                    pos = pcbnew.VECTOR2I(c.x + mm(dist * math.cos(a)), c.y + mm(dist * math.sin(a)))
                    if ok(pos, c, side):
                        t = pcbnew.PCB_TRACK(board); t.SetStart(c); t.SetEnd(pos); t.SetWidth(mm(0.25))
                        t.SetLayer(side); t.SetNet(gnd); board.Add(t)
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
    for lay in (pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.F_Cu, pcbnew.B_Cu):
        zone(board, nets["GND"], lay, shrink, prio=0)
    antenna_keepout(board)
    for n, w, pts, *lay in POWER_TRACKS:
        for a, b in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board); t.SetStart(V(*a)); t.SetEnd(V(*b)); t.SetWidth(mm(w))
            t.SetLayer(*(lay or [pcbnew.F_Cu])); t.SetNet(nets[n]); board.Add(t)
    for n, p in POWER_VIAS:
        v = pcbnew.PCB_VIA(board); v.SetPosition(V(*p)); small = n == "GND" or (n, p) in SMALL_VIAS; v.SetWidth(mm(0.45 if small else VIA_D)); v.SetDrill(mm(0.2 if small else VIA_H)); v.SetNet(nets[n]); board.Add(v)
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
