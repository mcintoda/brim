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
    # ESP32 module, rotated 180: GND row faces the USB tail, GPIO row (y = -8.6) faces the top
    "U1": (-9.4, -2.6, 180),
    "C30": (-1.2, 1.0, 270), "C31": (-1.2, -1.55, 0), "R31": (-1.2, -2.5, 180), "R30": (-1.2, -4.4, 180), "C32": (-1.2, -5.4, 0),
    # top left: BMP581 over SDA/SCL (module pins at x -11.0 / -11.8), GPIO8 pull-up; far from the warm LDO
    "U4": (-11.0, -11.6, 270), "C25": (-13.6, -10.4, 90), "R6": (-8.4, -10.2, 0), "R7": (-8.4, -11.2, 0),
    "R32": (-15.0, -10.4, 90),
    # LED: series diodes, resistors and the LED wire pads under the tab
    "D5": (-4.6, -12.4, 0), "R16": (0.8, -10.2, 0), "R17": (0.8, -11.2, 0), "R18": (0.8, -12.2, 0), "J4": (6.7, -8.95, 90),
    # 5 V sense near GPIO0 (module pin at -4.6, -8.6)
    "R4": (-1.45, -7.2, 0), "R5": (-1.2, -8.2, 0), "C24": (-3.4, -10.0, 0),
    # underside ("B"): the USB-C socket in the middle of the unit, long side front to back; its CC resistors, protectors and fuse beside it
    "J1": (0.0, 0.0, 90, "B"), "R13": (-4.0, -2.8, 180, "B"), "R12": (3.8, 0.65, 0, "B"), "D2": (-3.5, -0.8, 90, "B"), "D3": (-3.5, 0.8, 270, "B"),
    "R20": (-13.86, -4.4, 90, "B"), "R21": (-14.84, -4.4, 90, "B"),
    "F1": (4.0, 4.6, 270, "B"), "D4": (0.4, 5.0, 0),
    # servo switch between the fuse and the servo wires
    "U5": (0.2, 8.3, 270), "C16": (2.6, 7.63, 270), "C19": (-2.15, 8.6, 90), "R10": (-3.95, 8.6, 0),
    "C17": (4.2, 8.5, 90), "C18": (6.3, 8.5, 90), "D6": (9.3, 8.9, 90), "R11": (7.6, 12.0, 180), "J2": (2.4, 12.0, 0),
    # servo current: sense resistor beside the servo wires, monitor next to it
    "R19": (-2.6, 11.5, 270), "U6": (-7.5, 10.85, 270), "C26": (-8.15, 8.3, 0),
    # 3.3 V
    "U3": (4.8, 1.5, 0), "C15": (2.0, 1.4, 270), "C14": (7.8, 1.7, 90),
    # test pads
    "TP1": (-17.4, -8.0, 0), "TP2": (-17.4, -3.8, 0), "TP5": (-17.6, -5.8, 0), "TP3": (-17.2, 5.4, 0), "TP6": (10.2, 2.65, 0),
    # LED tab
    "D1": (0.0, -21.1, 0), "J5": (0.0, -27.3, 0, "B"),
}
SILK = [  # (text, x, y, size). Wire labels sit beside the pad they name (pad 1 is the square one).
    # J2 pads at x 0.2 / 2.4 / 4.6: 1 5V (servo red), 2 GND (brown), 3 signal (orange)
    ("5V", 0.0, 10.75, 0.8), ("GND", 2.4, 10.75, 0.8), ("SIG", 4.7, 10.75, 0.8), ("SERVO", 11.8, 12.0, 0.8),
    ("LIGHT", 12.0, -8.95, 0.8),
    ("rev C", 12.0, -5.0, 1.0),
]
# 5 V, up to 1.5 A, and the regulator: tracks laid before the autorouter runs (net, width, points, layer), and the copper areas that widen.py
# adds around them afterwards (net, corners)
B = pcbnew.B_Cu
POWER_TRACKS = [
    ("GND", 0.4, [(5.69, 1.5), (4.8, 1.5)]), ("GND", 0.4, [(3.91, 2.15), (4.8, 2.15)]),
    # USB-C socket. D+: straight across between the two rows; D-: across on In2. Both run side by side under the module to its pins
    # light: resistors to J4, side by side; the anode crosses on B.Cu. On the tab: straight from the LED through to J5
    ("LED_RK", 0.2, [(1.31, -10.2), (1.75, -10.2), (3.5, -8.45), (4.7, -8.45)]), ("LED_GK", 0.2, [(1.31, -11.2), (1.75, -11.2), (3.5, -9.45), (4.7, -9.45)]),
    ("LED_BK", 0.2, [(1.31, -12.2), (1.75, -12.2), (3.5, -10.45), (4.7, -10.45)]),
    ("LED_A", 0.2, [(-3.22, -11.45), (-2.985, -11.685), (-2.6, -11.685)]), ("LED_A", 0.2, [(-2.6, -11.685), (1.18, -11.685), (3.3, -9.565), (3.3, -7.45)], B), ("LED_A", 0.2, [(3.3, -7.45), (4.7, -7.45)]),
    ("TAB_A", 0.2, [(-0.625, -20.625), (-1.2, -20.625), (-1.5, -20.925), (-1.5, -23.4)]), ("TAB_A", 0.2, [(-1.5, -23.4), (-1.5, -25.3)], B),
    ("TAB_R", 0.2, [(-0.625, -21.575), (-0.625, -23.4)]), ("TAB_R", 0.2, [(-0.625, -23.4), (-0.5, -23.525), (-0.5, -25.3)], B),
    ("TAB_G", 0.2, [(0.625, -21.575), (0.625, -23.4)]), ("TAB_G", 0.2, [(0.625, -23.4), (0.5, -23.525), (0.5, -25.3)], B),
    ("TAB_B", 0.2, [(0.625, -20.625), (1.2, -20.625), (1.5, -20.925), (1.5, -23.4)]), ("TAB_B", 0.2, [(1.5, -23.4), (1.5, -25.3)], B),
    # USB pair: 0.3 mm wide, 0.2 mm apart over the ground on In2 = 90 ohm (2-D field calculation, 0.21 mm prepreg, er 4.4)
    ("USB_DP", 0.2, [(0.805, 0.25), (0.25, 0.25), (-0.25, -0.25), (-2.85, -0.25)], B),
    ("USB_DP", 0.3, [(-2.85, -0.25), (-13.4, -0.25), (-14.1, -0.95), (-14.1, -3.2), (-13.86, -3.44), (-13.86, -3.89)], B),
    ("USB_DP_U", 0.3, [(-13.86, -4.91), (-13.86, -5.46), (-14.1, -5.7)], B), ("USB_DP_U", 0.2, [(-14.1, -5.7), (-15.3, -5.7)]),
    ("USB_DN", 0.3, [(-0.805, 0.25), (-13.607, 0.25), (-14.6, -0.743), (-14.6, -3.2), (-14.84, -3.44), (-14.84, -3.89)], B),
    ("USB_DN_U", 0.3, [(-14.84, -4.91), (-14.84, -6.26), (-14.6, -6.5)], B), ("USB_DN_U", 0.2, [(-14.6, -6.5), (-15.3, -6.5)]),
    ("USB_DN", 0.2, [(0.805, -0.25), (1.6, -0.25)], B), ("USB_DN", 0.2, [(1.6, -0.25), (1.1, 0.25), (-2.35, 0.25)], pcbnew.In2_Cu),
    ("GND", 0.4, [(-3.5, -1.15), (-4.4, -1.15)], B), ("GND", 0.4, [(-4.4, -0.9), (-4.4, -1.4)], B),
    ("GND", 0.4, [(-3.5, 0.95), (-5.0, 0.95)], B),
    ("CC2", 0.2, [(-0.805, -0.75), (-2.61, -0.75), (-2.86, -1.0), (-2.86, -2.54), (-3.12, -2.8), (-3.49, -2.8)], B), ("CC1", 0.2, [(0.805, 0.65), (3.29, 0.65)], B),
    ("VBUS", 0.3, [(-0.805, -1.25), (1.5, -1.25)], B), ("VBUS", 0.3, [(-0.805, 1.25), (1.5, 1.25)], B),
    ("VBUS", 0.6, [(1.35, -1.45), (5.65, -1.45), (5.65, 2.6), (5.05, 3.2), (4.0, 3.2)], B),    # round the cooling vias of U3
    ("VBUS", 0.6, [(1.35, 1.45), (2.8, 1.45), (3.7, 2.35), (3.7, 3.2)], B),
    ("GND", 0.3, [(-15.35, -8.25), (-15.85, -8.75)]),                                       # a corner pad of the module
    # round the socket's locating holes and over it
    ("+3V3", 0.3, [(-0.69, -2.5), (-0.69, -4.55), (0.05, -4.55), (0.4, -4.9)]), ("+3V3", 0.4, [(0.4, -4.9), (0.4, -11.707)], pcbnew.In2_Cu),
    ("+3V3", 0.4, [(-0.69, -2.5), (0.4, -2.5), (0.7, -2.2), (0.7, 0.42)]), ("GND", 0.3, [(-0.72, -1.55), (-0.4, -1.55), (-0.05, -1.9)]),
    ("SERVO_EN", 0.2, [(-4.47, 7.5), (-6.2, 5.77), (-6.2, -5.07), (-5.42, -5.85)], pcbnew.In2_Cu),
    ("SERVO_PWM", 0.2, [(-7.79, -7.4), (-4.9, -4.51), (-4.9, -3.6)], B),
    ("SERVO_PWM", 0.2, [(-4.9, -3.6), (-4.2, -2.9), (4.0, -2.9), (7.48, 0.58), (7.48, 10.58), (8.9, 12.0)], pcbnew.In2_Cu),
    ("SERVO_PWM", 0.2, [(8.9, 12.0), (8.11, 12.0)]), ("SERVO_SIG", 0.2, [(7.09, 12.0), (4.6, 12.0)]),
    ("VSERVO", 0.8, [(6.3, 9.45), (8.45, 9.45), (9.3, 10.3)]),
    # servo current through R19 to the red wire; two thin sense tracks from its pads to U6
    ("VSERVO", 0.6, [(0.2, 9.44), (0.2, 10.72), (-2.6, 10.72)]), ("SERVO_5V", 0.8, [(-2.6, 12.41), (-0.21, 12.41), (0.2, 12.0)]),
    ("VSERVO", 0.2, [(-2.6, 10.59), (-3.9, 10.59), (-4.78, 9.71), (-6.525, 9.71)]),
    ("SERVO_5V", 0.2, [(-2.6, 12.41), (-3.6, 12.41), (-5.36, 10.65), (-6.975, 10.65), (-7.175, 10.45), (-7.175, 9.71)]),
    ("+3V3", 0.3, [(-9.35, 8.7), (-8.95, 8.3), (-8.63, 8.3)]), ("+3V3", 0.3, [(-8.475, 8.3), (-8.475, 9.71)]),
    ("GND", 0.3, [(-7.825, 9.71), (-7.825, 8.3)]), ("GND", 0.3, [(-7.67, 8.3), (-7.15, 8.3), (-6.95, 8.1)]), ("GND", 0.3, [(-7.175, 11.99), (-7.175, 12.95)]),
    ("SDA", 0.2, [(-7.825, 11.99), (-7.825, 11.15), (-7.975, 11.0), (-11.4, 11.0), (-11.6, 10.8)]),
    ("SCL", 0.2, [(-8.475, 11.99), (-11.71, 11.99), (-12.3, 11.4)]),
    ("+3V3", 0.3, [(-1.68, -1.52), (-1.85, -1.35), (-2.25, -1.35)]),
    ("+3V3", 0.3, [(-2.25, -1.35), (-2.95, -0.65), (-2.95, 5.2), (-1.2, 6.95), (-1.2, 8.1), (-1.8, 8.7), (-9.35, 8.7)], pcbnew.In2_Cu),
    # its data lines run under the module on In2
    ("SDA", 0.2, [(-11.0, -8.2), (-11.0, -6.95)]), ("SDA", 0.2, [(-11.0, -6.95), (-10.8, -6.75), (-10.8, 7.9), (-11.6, 8.7), (-11.6, 10.8)], pcbnew.In2_Cu),
    ("SCL", 0.2, [(-11.8, -8.2), (-11.8, -6.95)]), ("SCL", 0.2, [(-11.8, -6.95), (-12.3, -6.45), (-12.3, 11.4)], pcbnew.In2_Cu),
    ("V5_SENSE", 0.2, [(-1.09, -7.2), (-1.09, -7.55), (-1.71, -8.17)]),
    ("GND", 0.3, [(-0.805, -2.75), (0.805, -2.75)], B), ("GND", 0.3, [(-0.805, 2.75), (0.805, 2.75)], B),
]
POWER_VIAS = [("GND", (-6.95, 8.1)), ("GND", (-7.175, 12.95)), ("SDA", (-11.0, -6.95)), ("SDA", (-11.6, 10.8)), ("SCL", (-11.8, -6.95)), ("SCL", (-12.3, 11.4)), ("+3V3", (-9.35, 8.7)), ("+3V3", (-2.25, -1.35)), ("GND", (-15.85, -8.75)), ("+3V3", (0.4, -4.9)), ("GND", (-0.05, -1.9)), ("SERVO_EN", (-4.47, 7.5)), ("SERVO_EN", (-5.42, -5.85)), ("SERVO_PWM", (-7.79, -7.4)), ("SERVO_PWM", (8.9, 12.0)), ("SERVO_PWM", (-4.9, -3.6)),
              ("LED_A", (-2.6, -11.685)), ("LED_A", (3.3, -7.45)), ("TAB_A", (-1.5, -23.4)), ("TAB_R", (-0.625, -23.4)), ("TAB_G", (0.625, -23.4)), ("TAB_B", (1.5, -23.4)),
              ("USB_DP_U", (-14.1, -5.7)), ("USB_DN_U", (-14.6, -6.5)), ("USB_DN", (1.6, -0.25)), ("USB_DN", (-2.35, 0.25)),
              ("GND", (-4.4, -0.9)), ("GND", (-4.4, -1.4)), ("GND", (-4.4, 0.95)), ("GND", (-5.0, 0.95)),
              ("+5V", (5.3, 5.6)), ("+5V", (5.3, 6.3)), ("+5V", (6.0, 5.6)), ("+5V", (6.0, 6.3))]
POURS = [("VBUS", [(1.0, -1.78), (6.0, -1.78), (6.0, 3.4), (5.2, 4.2), (3.1, 4.2), (3.1, 2.35), (2.55, 1.78), (1.0, 1.78), (1.0, 1.12), (2.9, 1.12),
                   (4.3, 2.5), (5.3, 2.5), (5.3, -1.1), (1.0, -1.1)], B),
         ("+5V", [(3.1, 5.0), (6.4, 5.0), (6.4, 6.7), (3.1, 6.7)], B),
         ("+5V", [(-1.6, 4.1), (0.6, 4.1), (0.6, 5.5), (3.0, 5.6), (4.6, 3.9), (5.9, 2.9), (6.9, 2.9), (6.9, 5.4), (5.6, 6.8), (3.2, 6.8), (3.2, 7.7),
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
    "GND", "+3V3", "+5V", "VSERVO", "SW_CT", "SDA", "SCL", "EN", "IO2", "IO8", "BOOT", "TXD", "SERVO_EN", "SERVO_PWM", "SERVO_SIG", "V5_SENSE", "LED_A", "LED_R",
    "LED_G", "LED_B", "LED_RK", "LED_GK", "LED_BK", "TAB_A", "TAB_R", "TAB_G", "TAB_B")}


RELAID = {"SERVO_PWM": ("In2.Cu",), "SERVO_EN": ("B.Cu",)}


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
        return edge.Contains(pos)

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
    for n, w, pts, *lay in POWER_TRACKS:
        for a, b in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(board); t.SetStart(V(*a)); t.SetEnd(V(*b)); t.SetWidth(mm(w))
            t.SetLayer(*(lay or [pcbnew.F_Cu])); t.SetNet(nets[n]); board.Add(t)
    for n, p in POWER_VIAS:
        v = pcbnew.PCB_VIA(board); v.SetPosition(V(*p)); v.SetWidth(mm(0.45 if n == "GND" else VIA_D)); v.SetDrill(mm(0.2 if n == "GND" else VIA_H)); v.SetNet(nets[n]); board.Add(v)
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
