#!/usr/bin/env python3
"""Generate the brim v2 AAA KiCad 7 schematic. Started as a copy of hardware/tools/gen_schematic.py (rev C, Qi):
Qi charger, LiPo, LDO, FDC1004 and TMP117 are out; 2 x AAA lithium, TPS63900 buck-boost and a water NTC are in.

Conventions used in the drawing
  * signal flows left -> right; series parts horizontal, shunt parts vertical
  * power is shown with power ports (GND, +3V3, VBAT); everything else is
    drawn as wires.  Net labels are used only for the few signals that travel
    between functional blocks (CHG_N, QI_DET_N, VBAT_SENSE, SDA, SCL, SENSE_3V3)

Each part also carries its *intended* pin->net map.  After writing the file,
run `verify_netlist.py`, which exports the netlist with kicad-cli and checks
that the drawn connectivity is exactly the intended one.

    python3 hardware/v2-aaa/tools/board.py schematic
"""
import csv
import os
import sys
import uuid

V2 = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
HW = os.path.normpath(os.path.join(V2, ".."))
sys.path.insert(1, os.path.join(HW, "tools"))
from sexp import Sym, dump, find, parse  # noqa: E402

SYMDIR = os.environ.get("KICAD_SYMBOL_DIR", "/usr/share/kicad/symbols")
OUT = os.path.join(V2, "kicad", "brim_aaa.kicad_sch")
NS = uuid.UUID("6f1d3c1e-0b5a-4d8e-9a57-6a3b8f2e1c00")


def uid(*k):
    return str(uuid.uuid5(NS, "/".join(map(str, k))))


ROOT = uid("root")
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
TPFP = "TestPoint:TestPoint_Pad_D1.5mm"

# Canonical part values: every resistor/capacitor in the design is one of these,
# so the JLC BOM has as few unique lines as possible.
C100N = ("100nF", "50V X7R", C0603)
C22N = ("22nF", "50V X7R", C0402)
C10N = ("10nF", "50V X7R", C0402)
C470N = ("470nF", "25V X7R", C0603)
C3N3 = ("3.3nF", "50V C0G", C0603)
C1U = ("1uF", "25V X5R", C0402)
C10U = ("10uF", "25V X5R", C0805)
R1K, R10K, R1M, R196, R0 = "1k 1%", "10k 1%", "1M 1%", "196R 1%", "0R"
R2K = "2k 1%"

# ---------------------------------------------------------------------------
# symbol library helpers
# ---------------------------------------------------------------------------
_libcache = {}


def load_symbol(lib_id):
    lib, name = lib_id.split(":")
    if lib not in _libcache:
        path = os.path.join(HW, "kicad", "BathMonitor.kicad_sym") if lib == "BathMonitor" else \
            os.path.join(SYMDIR, lib + ".kicad_sym")
        _libcache[lib] = parse(open(path).read())
    syms = {s[1]: s for s in find(_libcache[lib], "symbol")}
    s = syms[name]
    ext = find(s, "extends")
    if ext:  # flatten derived symbol
        parent = syms[ext[0][1]]
        props = {p[1]: p for p in find(s, "property")}
        body = []
        for e in parent[2:]:
            if isinstance(e, list) and e[0] == "property" and e[1] in props:
                body.append(props.pop(e[1]))
            elif isinstance(e, list) and e[0] == "symbol":
                body.append([e[0], e[1].replace(parent[1], name, 1)] + e[2:])
            else:
                body.append(e)
        s = [Sym("symbol"), name] + body + list(props.values())
    return [Sym("symbol"), lib_id] + list(s[2:])


def pins_of(sym):
    out = {}
    for u in find(sym, "symbol"):
        for p in find(u, "pin"):
            at = find(p, "at")[0]
            out.setdefault(find(p, "number")[0][1], (float(at[1]), float(at[2])))
    return out


def rot(dx, dy, r):
    """Library offset (y up) -> sheet offset (y down) for symbol rotation r (CCW)."""
    x, y = dx, -dy
    return {0: (x, y), 90: (y, -x), 180: (-x, -y), 270: (-y, x)}[r]


def q(v):
    return round(v, 2)


# ---------------------------------------------------------------------------
# drawing primitives
# ---------------------------------------------------------------------------
PARTS, WIRES, LABELS, NCS, TEXTS = [], [], [], [], []
_pwr = [0]


def P(ref, lib, value, fp, x, y, r=0, nets=None, text="r", **fields):
    p = dict(ref=ref, lib=lib, value=value, fp=fp, x=x, y=y, r=r, nets=nets or {}, text=text, fields=fields)
    PARTS.append(p)
    return p


def pin(ref, num):
    p = next(p for p in PARTS if p["ref"] == ref)
    dx, dy = pins_of(load_symbol(p["lib"]))[num]
    ox, oy = rot(dx, dy, p["r"])
    return (q(p["x"] + ox), q(p["y"] + oy))


def W(*pts):
    pts = [tuple(map(q, p)) for p in pts]
    for a, b in zip(pts, pts[1:]):
        assert a[0] == b[0] or a[1] == b[1], ("non-orthogonal wire", a, b)
        if a != b:
            WIRES.append((a, b))


def R(ref, value, x, y, r, a, b, fp=R0402, text=None, **f):
    return P(ref, "Device:R", value, fp, x, y, r, {"1": a, "2": b}, text or ("r" if r == 0 else "h"), **f)


def C(ref, value, x, y, r, a, b, fp=None, text=None, **f):
    value, rating, fp = value if isinstance(value, tuple) else (value, "", fp or C0402)
    if rating:
        f["Rating"] = rating
    return P(ref, "Device:C", value, fp, x, y, r, {"1": a, "2": b}, text or ("r" if r == 0 else "h"), **f)


def PWR(kind, x, y, r=0, value=None):
    _pwr[0] += 1
    lib = {"GND": "power:GND", "+3V3": "power:+3V3", "VBAT": "power:+BATT", "FLAG": "power:PWR_FLAG"}[kind]
    val = value or {"VBAT": "VBAT", "FLAG": "PWR_FLAG"}.get(kind, kind)
    P(f"#PWR{_pwr[0]:03d}" if kind != "FLAG" else f"#FLG{_pwr[0]:03d}", lib, val, "", x, y, r, text="pwr")


def GND(x, y, r=0):
    PWR("GND", x, y, r)


def LBL(name, x, y, angle):
    LABELS.append((name, q(x), q(y), angle))


def NC(ref, *nums):
    for n in nums:
        NCS.append(pin(ref, n))


def TP(ref, net, x, y, r, text="tp"):
    """Test pad. r=0 body up, 90 body left, 180 body down, 270 body right."""
    P(ref, "Connector:TestPoint", net, TPFP, x, y, r, {"1": net}, text=text)


G = 2.54
_BLOCKS = []
ROUTE_WIRES = False


def _block(name):
    """Start of a functional block: later _place_blocks() can move it as a unit."""
    _BLOCKS.append((name, len(PARTS), len(WIRES), len(LABELS), len(NCS)))


# A2 sheet layout: each block moves as a unit so that blocks that share nets sit next to each other and can be
# joined with short wires (sch_route.py) instead of net labels.  A, B, C stay where they were drawn.
BLOCK_OFFSET = {"D": (80.01, 39.37), "I": (147.32, -73.66), "H": (52.07, 46.99), "F": (59.69, 110.49),
                "J": (100.33, 107.95)}
TEXT_BLOCK = {"FDC1004 option": "H", "Bring-up: USB D+": "I", "TMP117 water": "F", "ESP32-S3-MINI-1": "D",
              "Level ladder": "D", "Motion, piezo": "J"}


def _place_blocks():
    for name, ((p0, w0, l0, n0), (p1, w1, l1, n1)) in _block_ranges().items():
        dx, dy = BLOCK_OFFSET.get(name, (0, 0))
        if not (dx or dy):
            continue
        for p in PARTS[p0:p1]:
            p["x"] = q(p["x"] + dx); p["y"] = q(p["y"] + dy)
        WIRES[w0:w1] = [((q(a[0] + dx), q(a[1] + dy)), (q(b[0] + dx), q(b[1] + dy))) for a, b in WIRES[w0:w1]]
        LABELS[l0:l1] = [(nm, q(x + dx), q(y + dy), an) for nm, x, y, an in LABELS[l0:l1]]
        NCS[n0:n1] = [(q(x + dx), q(y + dy)) for x, y in NCS[n0:n1]]
    for k, (t, x, y) in enumerate(TEXTS):
        b = next((v for pre, v in TEXT_BLOCK.items() if t.startswith(pre)), None)
        if b:
            dx, dy = BLOCK_OFFSET.get(b, (0, 0))
            TEXTS[k] = (t, q(x + dx), q(y + dy))


def _block_ranges():
    ends = _BLOCKS[1:] + [(None, len(PARTS), len(WIRES), len(LABELS), len(NCS))]
    return {b[0]: (b[1:], e[1:]) for b, e in zip(_BLOCKS, ends)}

# ===========================================================================
# D. ESP32-S3 + E. level ladder
# ===========================================================================
_block("D")
MX, MY = 317.5, 114.3
U1 = {"1": "GND", "2": "GND", "3": "+3V3", "45": "EN", "4": "IO0",
      "5": "TOUCH1", "6": "TOUCH2", "7": "TOUCH3", "8": "TOUCH4", "9": "TOUCH5", "10": "TOUCH6",
      "18": "SHIELD_DRV", "13": "VBAT_SENSE", "14": "SDA", "15": "SCL", "16": "SENSE_3V3",
      "11": "TOUCH7", "12": "WATER_NTC", "25": "ACC_INT", "23": "USB_DN", "24": "USB_DP",
      "20": "BUZ_A", "21": "BUZ_B", "26": "LED_R_IO", "22": "LED_G_IO", "27": "LED_B_IO"}
U1.update({str(n): "GND" for n in range(42, 66) if n not in (44, 45)})
P("U1", "MCU_Espressif:ESP32-S3-MINI-1", "ESP32-S3-MINI-1-N8", "BathMonitor:ESP32-S3-MINI-1", MX, MY, 0, U1,
  text=((5.08, -32.0, "left"), (-5.08, 34.0, "right")), MPN="ESP32-S3-MINI-1-N8",
  Note="Footprint: S2-MINI-1 pads (identical per Espressif datasheets) with the S3 20.5 mm body / 5.05 mm antenna section")
# 3V3 and decoupling
W(pin("U1", "3"), (MX, 76.2), (363.22, 76.2)); PWR("+3V3", MX, 76.2)
for ref, val, x in [("C17", C10U, 340.36), ("C18", C100N, 353.06)]:
    C(ref, val, x, 80.01, 0, "+3V3", "GND"); GND(*pin(ref, "2"))
TP("TP1", "+3V3", 363.22, 76.2, 0)
GND(*pin("U1", "1"))
TP("TP2", "GND", 327.66, 147.32, 0); GND(327.66, 147.32); PWR("FLAG", 335.28, 147.32); GND(335.28, 147.32)
# EN: RC reset
EN_Y = pin("U1", "45")[1]
R("R9", R10K, 299.72, EN_Y - 3.81, 0, "+3V3", "EN", text=((2.54, -2.54, "left"), (2.54, 0, "left"))); PWR("+3V3", *pin("R9", "1"))
C("C19", C1U, 284.48, EN_Y, 90, "GND", "EN", text="hh"); GND(*pin("C19", "1"), 270)
W(pin("U1", "45"), pin("C19", "2"))
TP("TP3", "EN", 292.1, EN_Y, 0)
W(pin("U1", "4"), (294.64, pin("U1", "4")[1])); TP("TP4", "IO0", 294.64, pin("U1", "4")[1], 90)
DNP_DEFAULT = set()                        # touch sensing on every electrode; nothing left out
# capacitive level ladder: fan-out of IO1..IO7 to 1k series resistors and electrodes.
# E1..E6 = level pads (E1 bottom / wake, E6 default alarm); E8 = dry reference pad on IO7.
for i in range(1, 8):
    px, py = pin("U1", str(4 + i))
    col, row = 266.7 + G * (i - 1), 116.84 + 7.62 * (i - 1 if i < 7 else 7)   # E8 (REF) last, below the shield row
    ref_r, ref_e = (f"R{10 + i}", f"E{i}") if i < 7 else ("R20", "E8")
    net = f"PAD{i}" if i < 7 else "PAD_REF"
    fp, note = (("BathMonitor:TouchPad_30x9mm", f"Level electrode {i} (1 = bottom / wake, 6 = default alarm)") if i < 7 else
                ("BathMonitor:RefPad_30x6mm", "Dry reference electrode above the ladder (drift compensation)"))
    R(ref_r, R1K, 254.0, row, 90, net, f"TOUCH{i}")
    W((px, py), (col, py), (col, row), pin(ref_r, "2"))
    P(ref_e, "Connector:TestPoint", net if i < 7 else "REF", fp, 243.84, row, 90, {"1": net}, text="tp", Note=note)
    W(pin(ref_r, "1"), (243.84, row))
# driven shield: the last row of the ladder, joined to IO14 by the SHIELD_DRV label (keeps U1's pins clear)
SH_Y = 116.84 + 7.62 * 6
R("R17", R1K, 254.0, SH_Y, 90, "SHIELD", "SHIELD_DRV")
P("E7", "Connector:TestPoint", "SHIELD", "BathMonitor:ShieldTap", 243.84, SH_Y, 90, {"1": "SHIELD"}, text="tp",
  Note="Driven shield: L1 hatch around pads + L2 plane behind them")
W(pin("R17", "1"), (243.84, SH_Y))
W(pin("R17", "2"), (259.08, SH_Y)); LBL("SHIELD_DRV", 259.08, SH_Y, 0)
x, y = pin("U1", "18"); W((x, y), (x - G, y)); LBL("SHIELD_DRV", x - G, y, 180)
# inter-block signals
for num, net in [("13", "VBAT_SENSE"), ("14", "SDA"), ("15", "SCL"), ("16", "SENSE_3V3"), ("12", "WATER_NTC")]:
    x, y = pin("U1", num); W((x, y), (x - G, y)); LBL(net, x - G, y, 180)
# USB test pads
W(pin("U1", "23"), (355.6, pin("U1", "23")[1])); TP("TP6", "USB_DN", 355.6, pin("U1", "23")[1], 270)
W(pin("U1", "24"), (365.76, pin("U1", "24")[1])); TP("TP5", "USB_DP", 365.76, pin("U1", "24")[1], 270)
for num in ("23", "24"):                                  # net names on the wire, clear of the TP references
    x, y = pin("U1", num); LBL({"23": "USB_DN", "24": "USB_DP"}[num], x + 2 * G, y, 0)
# accelerometer interrupt (RTC GPIO21, deep-sleep wake) and the two piezo drive pins -> block J
for num, net in [("25", "ACC_INT"), ("20", "BUZ_A"), ("21", "BUZ_B"), ("26", "LED_R_IO"), ("22", "LED_G_IO"),
                 ("27", "LED_B_IO")]:
    x, y = pin("U1", num)
    side = 1 if x > MX else -1
    W((x, y), (x + side * G, y)); LBL(net, x + side * G, y, 0 if side > 0 else 180)
used = set(U1)
NC("U1", *[n for n in pins_of(load_symbol("MCU_Espressif:ESP32-S3-MINI-1")) if n not in used])


TEXTS += [
    ("Bring-up: USB D+/D-/GND on TP5/TP6/TP2, power from the cells or 3.0 V on TP7. Take the cells out before feeding TP1 or TP7", 228.6, 55.88),
    ("ESP32-S3-MINI-1", 304.8, 66.04),
    ("Level ladder electrodes (behind front wall)", 228.6, 182.88),
]
# ===========================================================================
# J. Motion, piezo sounder and the I2C RGB status LED.
#    LIS2DW12 stays powered from +3V3 (~1 uA) so motion can wake the ESP32. The RGB LED's anode is on the
#    switched SENSE_3V3 rail (off in sleep, no leakage path); three ESP32 GPIOs sink the cathodes through series
#    resistors (LEDC PWM). The rail is a GPIO, so the firmware keeps the LED dark while the FDC1004 converts.
# ===========================================================================
_block("J")
def stub(ref, num, net, n=1):
    """Short wire out of a pin, ending in a label or power symbol."""
    p = next(p for p in PARTS if p["ref"] == ref)
    x, y = pin(ref, num)
    dx, dy = x - p["x"], y - p["y"]
    ux, uy = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
    ex, ey = x + ux * G * n, y + uy * G * n
    W((x, y), (ex, ey))
    if net in ("GND", "+3V3", "VBAT"):
        PWR(net, ex, ey, {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[(ux, uy)] if net == "GND" else
            {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[(ux, uy)])
    else:
        LBL(net, ex, ey, {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(ux, uy)])


KY = 228.6
P("U7", "BathMonitor:LIS2DW12", "LIS2DW12TR", "Package_LGA:LGA-12_2x2mm_P0.5mm", 45.72, KY, 0,
  {"9": "+3V3", "10": "+3V3", "4": "SDA", "1": "SCL", "2": "+3V3", "3": "+3V3", "12": "ACC_INT", "11": None,
   "5": None, "7": "GND", "6": "GND", "8": "GND"}, text=((-7.0, -13.0, "right"), (7.0, -13.0, "left")),
  MPN="LIS2DW12TR", Note="I2C 0x19 (SA0 high), always powered: motion / tap wake on INT1 (active low)")
for num, net in [("9", "+3V3"), ("10", "+3V3"), ("4", "SDA"), ("1", "SCL"), ("2", "+3V3"), ("3", "+3V3"),
                 ("12", "ACC_INT"), ("7", "GND"), ("6", "GND"), ("8", "GND")]:
    stub("U7", num, net)
NC("U7", "11", "5")
for ref, val, x in [("C28", C100N, 22.86), ("C29", C1U, 30.48)]:
    C(ref, val, x, KY - 20.32, 0, "+3V3", "GND"); stub(ref, "1", "+3V3"); stub(ref, "2", "GND")

# 2026-11-29: the AW2013 driver is gone; the ESP32-S3's LEDC PWM sinks the three cathodes directly through
# R33-R35 (GPIO26 red, GPIO18 green, GPIO47 blue; ~6 mA red, ~3 mA green / blue peak, PWM sets the color)
LED_R_ROWS = (("R33", "LED_R", "2", -7.62), ("R34", "LED_G", "3", 0), ("R35", "LED_B", "4", 7.62))
for ref, net, _, y in LED_R_ROWS:
    R(ref, R196, 142.24, KY + y, 270, net, net + "_IO"); stub(ref, "2", net + "_IO")

P("D1", "Device:LED_ARGB", "RGB", "BathMonitor:LED_RGB_1615_XINGLIGHT", 160.02, KY, 0,
  {"1": "SENSE_3V3", "2": "LED_R", "3": "LED_G", "4": "LED_B"}, text=((0, -10.5, None), (0, 10.5, None)),
  MPN="XL-1615RGBC-RF", Note="Common-anode RGB status LED on the switched rail; cathodes on GPIO26/18/47 via R33-R35")
stub("D1", "1", "SENSE_3V3")
# each resistor wired straight to its cathode (labeled on the wire), not joined by labels only
for ref, net, num, _ in LED_R_ROWS:
    (x1, y1), (x2, y2) = pin(ref, "1"), pin("D1", num)
    W((x1, y1), (x1 + G, y1), (149.86, y1), (149.86, y2), (x2, y2))
    LBL(net, x1 + G, y1, 0)

P("BZ1", "Connector_Generic:Conn_01x02", "Piezo 20mm", "BathMonitor:SolderWirePad_1x02_SMD_1x1.6mm_P2mm",
  210.82, KY, 0, {"1": "PIEZO_A", "2": "PIEZO_B"}, text=((0, -5.5, None), (0, 7.0, None)),
  Note="20 mm piezo disc bonded inside the plug, wired to these pads; driven differentially by GPIO16/17")
for num, net in [("1", "PIEZO_A"), ("2", "PIEZO_B")]:
    stub("BZ1", num, net, 2)
R("R31", R1K, 195.58, KY - 12.7, 90, "BUZ_A", "PIEZO_A"); stub("R31", "1", "BUZ_A"); stub("R31", "2", "PIEZO_A")
R("R32", R1K, 195.58, KY + 12.7, 90, "BUZ_B", "PIEZO_B"); stub("R32", "1", "BUZ_B"); stub("R32", "2", "PIEZO_B")

TEXTS += [("Motion, piezo sounder, RGB status LED", 22.86, 193.04)]

# ===========================================================================
# K. 2 x AAA lithium (FR03) in series, reverse-polarity protection, 3.3 V buck-boost, battery sense
#    TPS63900: SEL low -> output set by CFG3: 16.2k = 3.3 V. DON'T fit TI's example value 36.5k here: with SEL low that
#    is 5.0 V and kills the ESP32. CFG1 / CFG2 on GND = no input current limit (SLVSET3D tables 7-2, 7-3).
# ===========================================================================
_block("K")
KX, KY2 = 50.8, 76.2
BTFP = "BathMonitor:BatteryContactPad_8x5.8mm"
for ref, val, x, y, net, note in [
        ("BT1", "CELL 1 +", KX, KY2, "BATT_IN", "Top left: + end of cell 1"),
        ("BT2", "CELL 1 -", KX, KY2 + 12.7, "CELL_MID", "Bottom left: - end of cell 1"),
        ("BT3", "CELL 2 +", KX, KY2 + 25.4, "CELL_MID", "Bottom right: + end of cell 2, joined to BT2"),
        ("BT4", "CELL 2 -", KX, KY2 + 38.1, "GND", "Top right: - end of cell 2")]:
    P(ref, "Connector_Generic:Conn_01x01", val, BTFP, x, y, 180, {"1": net}, text=((0, -5.0, None), (0, 5.0, None)),
      Note=note + ". Hand-soldered contact, part not chosen (kicad pad 8 x 5.8 mm)")
    stub(ref, "1", net, 2)
P("Q2", "Transistor_FET:AO3401A", "AO3401A", "Package_TO_SOT_SMD:SOT-23", 88.9, KY2, 0, {"1": "GND", "2": "VBAT", "3": "BATT_IN"},
  text=((6.0, -3.0, "left"), (6.0, 0, "left")), Note="Reverse polarity: body diode starts it, then the channel carries the current")
for num, net in [("1", "GND"), ("2", "VBAT"), ("3", "BATT_IN")]:
    stub("Q2", num, net)
UX, UY = 152.4, 91.44
P("U8", "BathMonitor:TPS63900DSK", "TPS63900DSKR", "Package_SON:WSON-10-1EP_2.5x2.5mm_P0.5mm_EP1.2x2mm", UX, UY, 0,
  {"1": "VBAT", "2": "GND", "3": "GND", "4": "GND", "5": "CFG3", "6": "+3V3", "7": "LX2", "8": "GND", "9": "LX1", "10": "VBAT", "11": "GND"},
  text=((-10.0, -14.0, "left"), (10.0, -14.0, "right")), MPN="TPS63900DSKR",
  Note="Buck-boost, 75 nA Iq, 0.4 A from >= 2.0 V in. SEL low: output = CFG3 table (16.2k = 3.3 V)")
for num, net in [("1", "VBAT"), ("2", "GND"), ("3", "GND"), ("4", "GND"), ("5", "CFG3"), ("6", "+3V3"), ("7", "LX2"), ("8", "GND"),
                 ("9", "LX1"), ("10", "VBAT"), ("11", "GND")]:
    stub("U8", num, net, 2 if num in ("2", "4", "7", "9", "10", "6") else 4 if num in ("3", "5", "1") else 1)
P("L2", "Device:L", "2.2uH 3.6A", "Inductor_SMD:L_1008_2520Metric", 190.5, UY, 0, {"1": "LX1", "2": "LX2"}, text="r",
  MPN="DFE252012F-2R2M=P2", Note="Saturation 3.6 A (TPS63900 needs >= 2 A)")
stub("L2", "1", "LX1"); stub("L2", "2", "LX2")
R("R40", "16.2k 1%", 124.46, UY + 20.32, 0, "CFG3", "GND", Note="Sets 3.3 V. Not 36.5k: that gives 5 V"); stub("R40", "1", "CFG3"); stub("R40", "2", "GND")
for ref, val, x, y, net in [("C14", C10U, 111.76, KY2, "VBAT"), ("C22", C100N, 124.46, KY2, "VBAT"),
                            ("C15", C10U, 208.28, UY, "+3V3"), ("C13", C10U, 220.98, UY, "+3V3")]:
    C(ref, val, x, y, 0, net, "GND"); stub(ref, "1", net); stub(ref, "2", "GND")
TP("TP7", "VBAT", 101.6, KY2 + 10.16, 0); stub("TP7", "1", "VBAT")
PWR("FLAG", 101.6, KY2 + 22.86); W((101.6, KY2 + 22.86), (104.14, KY2 + 22.86)); LBL("BATT_IN", 104.14, KY2 + 22.86, 0)
PWR("FLAG", 101.6, KY2 + 33.02); W((101.6, KY2 + 33.02), (104.14, KY2 + 33.02)); PWR("VBAT", 104.14, KY2 + 33.02)
# battery voltage divider
R("R7", R1M, 58.42, 142.24, 0, "VBAT", "VBAT_SENSE"); stub("R7", "1", "VBAT"); stub("R7", "2", "VBAT_SENSE")
R("R8", R1M, 78.74, 142.24, 0, "VBAT_SENSE", "GND"); stub("R8", "1", "VBAT_SENSE"); stub("R8", "2", "GND")
C("C16", C100N, 99.06, 142.24, 0, "VBAT_SENSE", "GND"); stub("C16", "1", "VBAT_SENSE"); stub("C16", "2", "GND")

# ===========================================================================
# L. Water NTC (ADC1 on GPIO8, powered from the switched rail) and the I2C pull-ups
# ===========================================================================
_block("L")
R("R36", R10K, 58.42, 177.8, 0, "SENSE_3V3", "WATER_NTC"); stub("R36", "1", "SENSE_3V3"); stub("R36", "2", "WATER_NTC")
P("TH2", "Device:Thermistor_NTC", "10k B3380", R0402, 78.74, 177.8, 0, {"1": "WATER_NTC", "2": "GND"}, text="r",
  MPN="Murata NCP15XH103F03RC", Note="At the bottom edge of the board: reads the water through the wall")
stub("TH2", "1", "WATER_NTC"); stub("TH2", "2", "GND")
C("C20", C100N, 99.06, 177.8, 0, "WATER_NTC", "GND"); stub("C20", "1", "WATER_NTC"); stub("C20", "2", "GND")
R("R18", R10K, 124.46, 177.8, 0, "SENSE_3V3", "SDA"); stub("R18", "1", "SENSE_3V3"); stub("R18", "2", "SDA")
R("R19", R10K, 144.78, 177.8, 0, "SENSE_3V3", "SCL"); stub("R19", "1", "SENSE_3V3"); stub("R19", "2", "SCL")
PWR("FLAG", 165.1, 175.26); W((165.1, 175.26), (167.64, 175.26)); LBL("SENSE_3V3", 167.64, 175.26, 0)
TEXTS += [("2 x AAA lithium, reverse protection, 3.3 V buck-boost", 38.1, 58.42), ("Battery sense", 38.1, 129.54),
          ("Water NTC and I2C pull-ups", 38.1, 160.02)]

# ===========================================================================
# writer
# ===========================================================================
def eff(size=1.27, justify=None, hide=False):
    e = [Sym("effects"), [Sym("font"), [Sym("size"), size, size]]]
    if justify:
        e.append([Sym("justify")] + [Sym(j) for j in justify.split()])
    if hide:
        e.append(Sym("hide"))
    return e


def field_layout(p, sym):
    """Return ((rx, ry, just), (vx, vy, just), hide_ref, hide_val)."""
    x, y, r, t = p["x"], p["y"], p["r"], p["text"]
    if isinstance(t, tuple):
        (rdx, rdy, rj), (vdx, vdy, vj) = t
        return (x + rdx, y + rdy, rj), (x + vdx, y + vdy, vj), False, (vdx, vdy) == (0, 0)
    if t == "l":
        return (x - 2.54, y - 1.27, "right"), (x - 2.54, y + 1.27, "right"), False, False
    if t == "r":
        return (x + 2.54, y - 1.27, "left"), (x + 2.54, y + 1.27, "left"), False, False
    if t == "h":
        return (x, y - 2.54, None), (x, y + 2.54, None), False, False
    if t == "hh":
        return (x, y - 4.45, None), (x, y - 2.54, None), False, False
    if t == "tp":
        if r in (90, 270):
            return (x - 3 if r == 90 else x + 3, y - 2.54, "right" if r == 90 else "left"), (0, 0, None), False, True
        return (x + 1.5, y - 4.5, "left"), (0, 0, None), False, True
    if t == "pwr":
        dx, dy = rot(0, -3.6 if "GND" in p["lib"] else 3.6, r)
        just = None if dx == 0 else ("left" if dx > 0 else "right")
        flag = "FLAG" in p["lib"]
        return (x, y, None), (x + dx, y + dy + (0 if not flag else -1), just), True, flag
    # ic: reference above top-left, value below
    ys = [rot(px, py, r)[1] for px, py in pins_of(sym).values()]
    return (x, y + min(ys) - 3.2, None), (x, y + max(ys) + 3.2, None), False, False


def main():
    _place_blocks()
    # Connections between blocks are net labels at the pins (readable; 2026-11-29). sch_route.py can still turn
    # them into drawn wires: ROUTE_WIRES = True
    if ROUTE_WIRES:
        import sch_route
        n, kept = sch_route.route(sys.modules[__name__])
        print(f"schematic router: {n} connections drawn as wires, labels kept for: {', '.join(kept) or 'none'}")
    else:
        print(f"schematic: {len(LABELS)} net labels")
    lib_symbols, items, pts = {}, [], []
    for p in PARTS:
        if p["lib"] not in lib_symbols:
            lib_symbols[p["lib"]] = load_symbol(p["lib"])
        sym = lib_symbols[p["lib"]]
        allpins = pins_of(sym)
        assert not set(p["nets"]) - set(allpins), (p["ref"], set(p["nets"]) - set(allpins))
        for n in allpins:
            pts.append(pin(p["ref"], n))
        (rx, ry, rj), (vx, vy, vj), hr, hv = field_layout(p, sym)
        virtual = p["ref"].startswith("#")
        # KiCad shows field text rotated with the symbol; give rotated symbols a
        # compensating field angle so all text reads horizontally.
        fa = p["r"] if p["r"] in (90, 270) else 0
        flip = {"left": "right", "right": "left"}
        fj = lambda j: (flip.get(j, j) if p["r"] else j)  # noqa: E731
        props = [
            [Sym("property"), "Reference", p["ref"], [Sym("at"), q(rx), q(ry), fa], eff(justify=fj(rj), hide=hr)],
            [Sym("property"), "Value", p["value"], [Sym("at"), q(vx), q(vy), fa], eff(justify=fj(vj), hide=hv)],
            [Sym("property"), "Footprint", p["fp"], [Sym("at"), p["x"], p["y"], 0], eff(hide=True)],
            [Sym("property"), "Datasheet", "~", [Sym("at"), p["x"], p["y"], 0], eff(hide=True)],
        ] + [[Sym("property"), k, v, [Sym("at"), p["x"], p["y"], 0], eff(hide=True)] for k, v in p["fields"].items()]
        items.append([Sym("symbol"), [Sym("lib_id"), p["lib"]], [Sym("at"), q(p["x"]), q(p["y"]), p["r"]], [Sym("unit"), 1],
                      [Sym("in_bom"), Sym("no" if virtual else "yes")], [Sym("on_board"), Sym("no" if virtual else "yes")],
                      [Sym("dnp"), Sym("yes" if p["ref"] in DNP_DEFAULT else "no")], [Sym("uuid"), uid(p["ref"])]] + props +
                     [[Sym("pin"), n, [Sym("uuid"), uid(p["ref"], n)]] for n in sorted(allpins)] +
                     [[Sym("instances"), [Sym("project"), "brim_aaa",
                                          [Sym("path"), "/" + ROOT, [Sym("reference"), p["ref"]], [Sym("unit"), 1]]]]])

    # split wires wherever another connection point lands on them, then add junctions
    conn = set(pts) | {(lx, ly) for _, lx, ly, _ in LABELS} | {e for w in WIRES for e in w}
    segs = []
    for a, b in WIRES:
        cuts = sorted([c for c in conn if c not in (a, b) and
                       ((a[0] == b[0] == c[0] and min(a[1], b[1]) < c[1] < max(a[1], b[1])) or
                        (a[1] == b[1] == c[1] and min(a[0], b[0]) < c[0] < max(a[0], b[0])))],
                      key=lambda c: abs(c[0] - a[0]) + abs(c[1] - a[1]))
        chain = [a] + cuts + [b]
        segs += list(zip(chain, chain[1:]))
    count = {}
    for a, b in segs:
        for e in (a, b):
            count[e] = count.get(e, 0) + 1
    for pt in set(pts):
        if pt in count:
            count[pt] += pts.count(pt)
    junctions = sorted(pt for pt, c in count.items() if c >= 3)

    for i, (a, b) in enumerate(segs):
        items.append([Sym("wire"), [Sym("pts"), [Sym("xy"), *a], [Sym("xy"), *b]],
                      [Sym("stroke"), [Sym("width"), 0], [Sym("type"), Sym("default")]], [Sym("uuid"), uid("w", a, b, i)]])
    for j in junctions:
        items.append([Sym("junction"), [Sym("at"), *j], [Sym("diameter"), 0], [Sym("color"), 0, 0, 0, 0], [Sym("uuid"), uid("j", j)]])
    for name, x, y, a in LABELS:
        items.append([Sym("label"), name, [Sym("at"), x, y, a], [Sym("fields_autoplaced")],
                      eff(justify="right bottom" if a in (180, 270) else "left bottom"), [Sym("uuid"), uid("l", name, x, y)]])
    for x, y in NCS:
        items.append([Sym("no_connect"), [Sym("at"), x, y], [Sym("uuid"), uid("nc", x, y)]])
    for t, x, y in TEXTS:
        items.append([Sym("text"), t, [Sym("at"), x, y, 0], eff(size=2.0, justify="left bottom"), [Sym("uuid"), uid("t", t)]])

    sch = [Sym("kicad_sch"), [Sym("version"), 20230121], [Sym("generator"), Sym("eeschema")],
           [Sym("uuid"), ROOT], [Sym("paper"), "A2"],
           [Sym("title_block"), [Sym("title"), "brim v2 AAA"], [Sym("date"), "2026-12-26"], [Sym("rev"), "V2-A"],
            [Sym("comment"), 1, "Generated by hardware/v2-aaa/tools/gen_schematic.py - edit the script, not this file"]],
           [Sym("lib_symbols")] + list(lib_symbols.values())] + items + \
          [[Sym("sheet_instances"), [Sym("path"), "/", [Sym("page"), "1"]]]]
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        f.write(dump(sch) + "\n")

    groups = {}
    for p in PARTS:
        if not p["ref"].startswith(("#", "E", "TP")):
            groups.setdefault((" ".join(filter(None, [p["value"], p["fields"].get("Rating")])), p["fp"]), []).append(p["ref"])
    key = lambda r: (r.rstrip("0123456789"), int("".join(c for c in r if c.isdigit()) or 0))  # noqa: E731
    with open(os.path.join(V2, "bom_jlc.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "LCSC Part #"])
        for (val, fp), refs in sorted(groups.items(), key=lambda g: key(sorted(g[1], key=key)[0])):
            w.writerow([val, ",".join(sorted(refs, key=key)), fp.split(":")[-1], ""])
    print(f"wrote {OUT}: {len(PARTS)} symbols, {len(segs)} wires, {len(junctions)} junctions, {len(LABELS)} labels")
    export_views()


def export_views():
    """Viewable copies for people without KiCad: docs/schematic.pdf (zoomable, searchable), .svg (renders on
    GitHub) and .png. Skipped quietly when kicad-cli / pdftoppm are missing."""
    import shutil
    import subprocess
    import tempfile
    docs = os.path.join(V2, "out")
    if not shutil.which("kicad-cli"):
        return
    pdf = os.path.join(docs, "schematic.pdf")
    subprocess.run(["kicad-cli", "sch", "export", "pdf", "-o", pdf, OUT], check=True, capture_output=True)
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["kicad-cli", "sch", "export", "svg", "-o", d, OUT], check=True, capture_output=True)
        shutil.copy(os.path.join(d, os.path.basename(OUT).replace(".kicad_sch", ".svg")),
                    os.path.join(docs, "schematic.svg"))
    if shutil.which("pdftoppm"):
        subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", pdf, os.path.join(docs, "schematic")],
                       check=True, capture_output=True)
    print("wrote docs/schematic.pdf, docs/img/schematic.svg, docs/img/schematic.png")


if __name__ == "__main__":
    main()
