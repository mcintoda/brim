#!/usr/bin/env python3
"""Build squeeze/hardware/kicad/squeeze.kicad_pcb from parts.py (KiCad 7 pcbnew API).

Board: 4 layers, 1.0 mm, all parts on top (one-sided JLC assembly).
  * Outline: the base pocket's ellipse (43.2 x 33.2 mm) with notches for the two base screw bosses,
    a flat for the USB-C mouth, and a break-off LED tab (mouse bites) above the top edge.
  * In1 = solid GND, F.Cu / B.Cu GND pours, In2 = signals. The Qi coil lies under the board,
    ferrite side up.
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
FLAT_Y = 13.5                               # bottom edge; the USB-C's front is flush with it
USB_NOTCH = (-11.4, -1.8, 13.04)            # board cut back at the USB-C (x0, x1, y): HRO's drawing puts the board edge 5.79 mm
                                            # from the pegs, so the mouth stands out 0.46 mm and the plug seats fully
TAB = (-4.0, -24.0, 4.0, -18.1)             # LED tab (x0, y0, x1, y1), joined by one 5.9 mm neck with mouse bites (JLC: at least 5 mm)
THICK = 1.0

TRACK, CLEAR, VIA_D, VIA_H = 0.2, 0.15, 0.5, 0.25


def mm(v):
    return int(round(v * 1e6))


def V(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


# ---------------------------------------------------------------- placement (x, y, rotation deg)
PLACE = {
    # ESP32 module, rotated 180: GND row faces the USB-C, GPIO row (y = -8.6) faces the top
    "U1": (-9.4, -2.6, 180),
    "C30": (-1.2, 1.0, 90), "C31": (-1.2, -1.6, 0), "R31": (-1.2, -2.6, 180), "R30": (-1.2, -4.4, 180), "C32": (-1.2, -5.4, 0),
    # top left: BMP581 over SDA/SCL (module pins at x -11.0 / -11.8), CHG pull-up, LDO
    "U4": (-11.0, -11.6, 270), "C25": (-13.6, -10.4, 90), "R6": (-8.4, -10.2, 0), "R7": (-8.4, -11.2, 0),
    "R32": (-15.0, -10.4, 90),
    "U3": (-4.4, -12.6, 90), "C14": (-6.58, -13.08, 90), "C15": (-2.0, -11.8, 90),
    # LED resistors and the LED wire pads under the tab
    "R16": (0.8, -10.2, 0), "R17": (0.8, -11.2, 0), "R18": (0.8, -12.2, 0), "J4": (0.6, -14.6, 0),
    # battery divider near GPIO0 (module pin at -4.6, -8.6)
    "R4": (-1.45, -7.2, 0), "R5": (-1.2, -8.2, 0), "C24": (-3.4, -10.0, 0),
    # charge current monitor (sense_revA.py)
    "R19": (4.52, 2.425, 270), "U6": (8.5, 2.25, 180), "C26": (5.7, 0.0, 180),
    # Qi charger
    "L1": (6.4, -12.6, 0),
    "C1": (3.4, -9.6, 90), "C2": (5.0, -9.6, 90), "C3": (6.6, -9.6, 90), "C23": (2.2, -8.0, 90),
    "U2": (8.6, -4.2, 0),
    "C4": (9.0, -7.8, 0), "C5": (4.85, -5.95, 0), "C9": (5.0, -3.4, 0), "C7": (4.6, -4.6, 0),
    "C6": (12.4, -5.6, 180), "C10": (12.4, -2.6, 180), "C8": (12.7, -4.4, 180),
    "C11": (15.35, -5.2, 90), "C21": (17.32, -5.2, 90), "C12": (14.2, -7.4, 0), "TP7": (14.6, -10.6, 0),
    "R1": (12.4, -1.6, 0), "R2": (14.2, -1.6, 90), "R3": (7.6, -0.4, 0), "TH1": (10.0, -0.4, 0),
    "C13": (5.0, -2.2, 0), "C22": (5.0, -1.2, 0),
    # battery pads on the right, between the screw notch and the boost
    "J1": (17.1, 5.4, 90),
    # 5 V boost for the servo, bottom right
    "U5": (9.5, 7.4, 0), "L2": (8.0, 10.75, 0), "C16": (6.6, 7.77, 180),
    "C17": (11.85, 7.4, 270), "C18": (13.85, 7.4, 270),
    "R8": (9.3, 5.35, 270), "R9": (8.3, 5.35, 90), "R10": (7.35, 5.35, 90), "TP6": (16.25, 9.575, 0),
    "R11": (2.4, 9.4, 90), "J2": (2.4, 12.0, 0),
    # USB-C, bottom left; mouth on the flat
    "J3": (-6.6, FLAT_Y - 3.65, 0), "R12": (-12.8, 6.45, 90), "R13": (-0.25, 6.45, 90),
    "R14": (-14.0, 6.6, 90), "R15": (-15.2, 6.6, 90), "TP3": (-17.2, 5.4, 0),
    "D2": (-12.53, 4.66, 270), "D3": (-13.96, 4.47, 180),
    # test pads, left
    "TP1": (-17.4, -8.0, 0), "TP2": (-17.4, -3.8, 0), "TP5": (-17.6, -5.8, 0),
    # LED tab
    "D1": (0.0, -22.4, 0), "J5": (0.0, -19.6, 0),
}
SILK = [  # (text, x, y, size). Wire labels sit beside the pad they name (pad 1 is the square one).
    # J1: pad 1 (square, y 6.9) = VBAT = battery red; pad 2 (y 3.9) = GND = black
    ("+", 19.0, 6.9, 1.0), ("-", 19.0, 3.9, 1.0), ("BAT", 15.3, 1.8, 0.8),
    # J2 pads at x 0.2 / 2.4 / 4.6: 1 +5V (servo red), 2 GND (brown), 3 signal (orange)
    ("5V", 0.0, 10.75, 0.8), ("GND", 2.4, 10.75, 0.8), ("SIG", 4.7, 10.75, 0.8), ("SERVO", 2.3, 7.7, 0.8),
    ("COIL", 6.4, -14.1, 0.8),
    # J4 (board) pads at x -1.8 / -0.2 / 1.4 / 3.0 and J5 (LED tab) pads at x -2.4 / -0.8 / 0.8 / 2.4: A R G B
    ("A", -1.8, -15.7, 0.8), ("R", -0.2, -13.4, 0.8), ("G", 1.4, -13.4, 0.8), ("B", 3.0, -13.4, 0.8),
    ("A", -2.4, -20.7, 0.8), ("R", -0.8, -20.7, 0.8), ("G", 0.8, -20.7, 0.8), ("B", 2.4, -20.7, 0.8),
    ("rev A", -9.4, 4.4, 0.8),
]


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


# Pads that stay solid to the GND pour: they carry the chips' heat or the 2 A switching current
SOLID_PADS = {("U1", "49"), ("U2", "1"), ("U2", "20"), ("U2", "21"), ("U3", "2"), ("U5", "4"),
              ("C16", "2"), ("C17", "2"), ("C18", "2")}


def set_reliefs(board):
    """Thermal relief on every GND pad but SOLID_PADS, so small parts heat evenly and wires can be soldered."""
    for z in board.Zones():
        if not z.GetIsRuleArea():
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    for f in board.GetFootprints():
        for p in f.Pads():
            solid = (f.GetReference(), p.GetNumber()) in SOLID_PADS
            p.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL if solid else pcbnew.ZONE_CONNECTION_INHERITED)
            if f.GetReference() == "J3" and p.GetNumber() in ("A12", "B1"):
                p.SetZoneConnection(pcbnew.ZONE_CONNECTION_NONE)                 # joined by its own track and via


def widen_pads(fp, least=0.25):
    """JLC's smallest SMD pad is 0.25 mm; KiCad's VQFN-20 (U2) has 0.24. The thermal pad's fingers (21) are copper only."""
    for p in fp.Pads():
        s = p.GetSize()
        if p.GetNumber() != "21" and min(s.x, s.y) < mm(least):
            p.SetSize(pcbnew.VECTOR2I(max(s.x, mm(least)), max(s.y, mm(least))))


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
    """The ellipse with a flat for the USB-C and a round-ended slot cut in at each screw boss."""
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
    nx0, nx1, ny = USB_NOTCH
    outer = [p for p in outer if not (p[1] > FLAT_Y - 1e-6 and nx0 <= p[0] <= nx1)]
    k = next(i for i, p in enumerate(outer) if p[1] > FLAT_Y - 1e-6 and p[0] > nx1 and outer[(i + 1) % len(outer)][0] < nx0)
    outer[k + 1:k + 1] = [(nx1, FLAT_Y), (nx1, ny), (nx0, ny), (nx0, FLAT_Y)]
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
        if p["ref"] == "U2":
            widen_pads(fp)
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
    u2 = board.FindFootprintByReference("U2")
    # several pads are named 21 (the exposed pad and four corner tabs): use the big one
    ep = max((p for p in u2.Pads() if p.GetName() == "21"), key=lambda p: p.GetSize().x * p.GetSize().y).GetPosition()
    for dx, dy in ((-0.45, -0.45), (0.45, -0.45), (-0.45, 0.45), (0.45, 0.45), (0, 0)):
        pts.append(pcbnew.VECTOR2I(ep.x + mm(dx), ep.y + mm(dy)))
    for p in pts:
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(p); v.SetWidth(mm(VIA_D)); v.SetDrill(mm(VIA_H)); v.SetNet(gnd)
        board.Add(v)


def u2_fanout(board, nets):
    """Planned escapes for the BQ51050B's crowded sides (pins at 0.5 mm pitch, parts at 1 mm), placed before
    routing so the autorouter works around them:
      VBAT (pin 4)  : via 0.4 mm outside the left pin row, exactly between the BOOT1 and CLAMP1 lanes
      BOOT1 (pin 3) : straight track from C5
      COMM2 (pin 15): via 0.4 mm outside the right pin row
      FOD (pin 14)  : via 1.0 mm out (staggered below the COMM2 via)
    Vias 0.45/0.2 mm (JLC standard)."""
    u2 = board.FindFootprintByReference("U2")
    pads = {p.GetName(): p for p in u2.Pads() if p.GetName().isdigit() and int(p.GetName()) <= 20}

    def xy(p):
        return p.GetPosition().x / 1e6 - OX, p.GetPosition().y / 1e6 - OY

    def edge_x(p, side):
        bb = p.GetBoundingBox()
        return (bb.GetX() if side < 0 else bb.GetX() + bb.GetWidth()) / 1e6 - OX

    def stub_via(net, frm, to):
        t = pcbnew.PCB_TRACK(board); t.SetStart(V(*frm)); t.SetEnd(V(*to)); t.SetWidth(mm(0.2))
        t.SetLayer(pcbnew.F_Cu); t.SetNet(nets[net]); board.Add(t)
        v = pcbnew.PCB_VIA(board); v.SetPosition(V(*to)); v.SetWidth(mm(0.45)); v.SetDrill(mm(0.2))
        v.SetNet(nets[net]); board.Add(v)

    x4, y4 = xy(pads["4"]); x15, y15 = xy(pads["15"]); x14, y14 = xy(pads["14"]); x3, y3 = xy(pads["3"])
    stub_via("VBAT", (x4, y4), (edge_x(pads["4"], -1) - 0.4, y4))
    stub_via("COMM2", (x15, y15), (edge_x(pads["15"], 1) + 0.4, y15))
    stub_via("FOD", (x14, y14), (edge_x(pads["14"], 1) + 1.0, y14))
    c5 = [p for p in board.FindFootprintByReference("C5").Pads() if p.GetName() == "2"][0]
    cx, cy = xy(c5)
    for a, b in (((cx, cy), (cx + abs(cy - y3), y3)), ((cx + abs(cy - y3), y3), (x3, y3))):
        t = pcbnew.PCB_TRACK(board); t.SetStart(V(*a)); t.SetEnd(V(*b)); t.SetWidth(mm(0.2))
        t.SetLayer(pcbnew.F_Cu); t.SetNet(nets["BOOT1"]); board.Add(t)


def gnd_fanout(board, nets):
    """A 0.45/0.2 mm GND via beside every GND SMD pad (fan-out before routing), so no pad is left on a
    top-layer pour island the autorouter fences in. Tries the pad's outward direction first, then around."""
    gnd = nets["GND"]
    gc = gnd.GetNetCode()
    edge = pcbnew.SHAPE_POLY_SET()
    board.GetBoardPolygonOutlines(edge)
    edge.Deflate(mm(0.5), 16)
    others = [q for f in board.GetFootprints() for q in f.Pads() if q.GetNetCode() != gc]
    holes = [(q.GetPosition(), q.GetDrillSize().x / 2) for f in board.GetFootprints() for q in f.Pads() if q.HasHole()]
    holes += [(t.GetPosition(), t.GetDrillValue() / 2) for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]
    CU = (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu)
    vias = [t.GetPosition() for t in board.GetTracks() if t.GetClass() == "PCB_VIA"]

    def ok(pos, track_from):
        circ = pcbnew.SHAPE_CIRCLE(pos, mm(0.225 + 0.15))
        seg = pcbnew.SHAPE_SEGMENT(track_from, pos, mm(0.2))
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

    skip = {("U1", "49"), ("U2", "21")}                  # exposed pads: thermal vias already
    added = 0
    for f in board.GetFootprints():
        if f.GetReference().startswith(("TP", "J", "MB")):
            continue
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
    thermal_vias(board, nets)
    u2_fanout(board, nets)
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
