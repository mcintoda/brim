#!/usr/bin/env python3
"""Generate the brim v2 AAA KiCad 7 schematic. Started as a copy of hardware/tools/gen_schematic.py (rev C, Qi):
Qi charger, LiPo, LDO, and FDC1004 are out; 2 x AAA lithium, a TPS63900 buck-boost and an M117Z in place of the TMP117 are in.

One A3 page, one titled box per function. Power runs left to right; signals between boxes are net labels.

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

BOXES = []


def BOX(title, x0, y0, x1, y1, note=None):
    BOXES.append((x0, y0, x1, y1))
    TEXTS.append((title, x0 + 2.54, y0 + 5.08, 2.5))
    if note:
        TEXTS.append((note, x0 + 2.54, y0 + 8.89, 1.27))


def NOTE(t, x, y):
    TEXTS.append((t, x, y, 1.27))


def stub(ref, num, net, n=1):
    """Short wire out of a pin, ending in a label or power symbol."""
    p = next(p for p in PARTS if p["ref"] == ref)
    x, y = pin(ref, num)
    dx, dy = x - p["x"], y - p["y"]
    pts = [pin(ref, k) for k in pins_of(load_symbol(p["lib"]))]
    if len(pts) > 2 and abs(dy) < max(abs(q_[1] - p["y"]) for q_ in pts) and dx:
        ux, uy = (1 if dx > 0 else -1), 0
    else:
        ux, uy = (1 if dx > 0 else -1, 0) if abs(dx) >= abs(dy) else (0, 1 if dy > 0 else -1)
    ex, ey = x + ux * G * n, y + uy * G * n
    W((x, y), (ex, ey))
    if net in ("GND", "+3V3", "VBAT"):
        PWR(net, ex, ey, {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[(ux, uy)] if net == "GND" else
            {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[(ux, uy)])
    else:
        LBL(net, ex, ey, {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[(ux, uy)])


def shunt(ref, val, x, y, net):
    """Capacitor from the rail at y down to ground."""
    C(ref, val, x, y + 3.81, 0, net, "GND"); GND(x, y + 7.62)


ABOVE = ((0, -2.54, None), (0, 0, None))                 # reference above, value hidden (given once in the note)

# ===========================================================================
# 1. Power: cells -> reverse protection -> buck-boost -> 3.3 V, left to right on one rail
#    TPS63900: SEL low -> output set by CFG3: 16.2k = 3.3 V. DON'T fit TI's example value 36.5k here: with SEL low that
#    is 5.0 V and kills the ESP32. CFG1 / CFG2 on GND = no input current limit (SLVSET3D tables 7-2, 7-3).
# ===========================================================================
BOX("1  Power: 2 x AAA lithium to 3.3 V", 12.7, 12.7, 297.18, 86.36)
Y = 40.64
BTFP = "BathMonitor:BatteryContactPad_8x5.8mm"
for ref, val, y, net, note in [
        ("BT1", "+", Y, "BATT_IN", "Top left: + end of cell 1"), ("BT2", "-", Y + 12.7, "CELL_MID", "Bottom left: - end of cell 1"),
        ("BT3", "+", Y + 20.32, "CELL_MID", "Bottom right: + end of cell 2, joined to BT2"),
        ("BT4", "-", Y + 33.02, "GND", "Top right: - end of cell 2")]:
    P(ref, "Connector_Generic:Conn_01x01", val, BTFP, 38.1, y, 180, {"1": net}, text=((0, -3.0, None), (-3.2, 0, "right")),
      Note=note + ". Hand-soldered contact, part not chosen (pad 8 x 5.8 mm)")
NOTE("CELL 1", 22.86, Y + 7.0); NOTE("CELL 2", 22.86, Y + 27.32)
W(pin("BT2", "1"), (48.26, Y + 12.7), (48.26, Y + 20.32), pin("BT3", "1")); LBL("CELL_MID", 48.26, Y + 16.51, 0)
W(pin("BT4", "1"), (48.26, Y + 33.02)); GND(48.26, Y + 33.02); W((48.26, Y + 33.02), (53.34, Y + 33.02)); PWR("FLAG", 53.34, Y + 33.02)
P("Q2", "Transistor_FET:AO3401A", "AO3401A", "Package_TO_SOT_SMD:SOT-23", 68.58, Y + 2.54, 90, {"1": "GND", "2": "VBAT", "3": "BATT_IN"},
  text=((0, -9.0, None), (0, -6.5, None)), Note="Reverse polarity: body diode starts it, then the channel carries the current")
GND(*pin("Q2", "1")); NOTE("blocks reversed cells", 58.42, Y + 16.0)
W(pin("BT1", "1"), pin("Q2", "3")); LBL("BATT_IN", 48.26, Y, 0)
UX = 139.7
P("U8", "BathMonitor:TPS63900DSK", "TPS63900DSKR", "Package_SON:WSON-10-1EP_2.5x2.5mm_P0.5mm_EP1.2x2mm", UX, Y + 7.62, 0,
  {"1": "VBAT", "2": "GND", "3": "GND", "4": "GND", "5": "CFG3", "6": "+3V3", "7": "LX2", "8": "GND", "9": "LX1", "10": "VBAT", "11": "GND"},
  text=((14.0, 6.0, "left"), (14.0, 8.5, "left")), MPN="TPS63900DSKR",
  Note="Buck-boost, 75 nA Iq, 0.4 A from >= 2.0 V in. SEL low: output = CFG3 table (16.2k = 3.3 V)")
W(pin("Q2", "2"), pin("U8", "10"))
TP("TP7", "VBAT", 81.28, Y, 0); PWR("VBAT", 88.9, Y); PWR("FLAG", 93.98, Y)
shunt("C14", C10U, 93.98, Y, "VBAT"); shunt("C22", C100N, 106.68, Y, "VBAT")
XV = 121.92
W(pin("U8", "1"), (XV, Y + 2.54), (XV, Y))
for n in "234":
    W(pin("U8", n), (XV, pin("U8", n)[1]))
W((XV, Y + 7.62), (XV, Y + 12.7)); GND(XV, Y + 10.16, 270)
R("R40", "16.2k 1%", XV, Y + 19.05, 0, "CFG3", "GND", text="l", Note="Sets 3.3 V. Not 36.5k: that gives 5 V")
W(pin("U8", "5"), pin("R40", "1")); GND(*pin("R40", "2"))
NOTE("R40 sets 3.3 V. Never 36.5k: that gives 5 V", 88.9, Y + 30.5)
P("L2", "Device:L", "2.2uH 3.6A", "Inductor_SMD:L_1008_2520Metric", UX, Y - 10.16, 90, {"1": "LX1", "2": "LX2"}, text=((0, -5.08, None), (0, -2.54, None)),
  MPN="DFE252012F-2R2M=P2", Note="Saturation 3.6 A (TPS63900 needs >= 2 A)")
W(pin("L2", "1"), pin("U8", "9")); W(pin("L2", "2"), pin("U8", "7"))
W(pin("U8", "8"), pin("U8", "11")); GND(*pin("U8", "8"))
W(pin("U8", "6"), (223.52, Y)); PWR("+3V3", 223.52, Y); TP("TP1", "+3V3", 187.96, Y, 0)
shunt("C15", C10U, 160.02, Y, "+3V3"); shunt("C13", C10U, 173.99, Y, "+3V3")
shunt("C17", C10U, 198.12, Y, "+3V3"); shunt("C18", C100N, 210.82, Y, "+3V3"); NOTE("C17, C18 at the module", 195.58, Y + 14.5)
# battery voltage divider
PWR("VBAT", 243.84, Y)
R("R7", R1M, 243.84, Y + 3.81, 0, "VBAT", "VBAT_SENSE"); R("R8", R1M, 243.84, Y + 13.97, 0, "VBAT_SENSE", "GND"); GND(*pin("R8", "2"))
W(pin("R7", "2"), pin("R8", "1")); W((243.84, Y + 8.89), (269.24, Y + 8.89)); LBL("VBAT_SENSE", 269.24, Y + 8.89, 0)
W((259.08, Y + 8.89), (259.08, Y + 10.16)); C("C16", C100N, 259.08, Y + 13.97, 0, "VBAT_SENSE", "GND"); GND(*pin("C16", "2"))
NOTE("Battery voltage / 2", 236.22, Y + 26.0)

# ===========================================================================
# 2. Reset and programming
# ===========================================================================
BOX("2  Reset, USB programming", 302.26, 12.7, 405.13, 86.36, "Test pads. Take the cells out before feeding TP1 or TP7")
EX, EY = 332.74, 45.72
R("R9", R10K, EX, EY - 3.81, 0, "+3V3", "EN"); PWR("+3V3", *pin("R9", "1"))
C("C19", C1U, EX, EY + 3.81, 180, "GND", "EN", text=((-3.0, -1.0, "right"), (-3.0, 1.5, "right"))); GND(*pin("C19", "1"))
W((317.5, EY), (EX, EY)); LBL("EN", 317.5, EY, 180); W((EX, EY), (350.52, EY)); TP("TP3", "EN", 350.52, EY, 0)
for k, (ref, net) in enumerate([("TP4", "IO0"), ("TP5", "USB_DP"), ("TP6", "USB_DN"), ("TP2", "GND")]):
    y = 33.02 + 10.16 * k
    TP(ref, net, 388.62, y, 270)
    W((378.46, y), (388.62, y))
    GND(378.46, y) if net == "GND" else LBL(net, 378.46, y, 180)

# ===========================================================================
# 3. Level electrodes: rows in the order they sit on the board, top to bottom
# ===========================================================================
DNP_DEFAULT = set()                        # touch sensing on every electrode; nothing left out
BOX("3  Water level electrodes", 12.7, 91.44, 137.16, 182.88, "In board order, top to bottom. All series resistors 1k")
for k, (e, ref_r, net, sig, what) in enumerate([
        ("E8", "R20", "PAD_REF", "TOUCH7", "dry reference"), ("E6", "R16", "PAD6", "TOUCH6", "level 6: default alarm"),
        ("E5", "R15", "PAD5", "TOUCH5", "level 5"), ("E4", "R14", "PAD4", "TOUCH4", "level 4"), ("E3", "R13", "PAD3", "TOUCH3", "level 3"),
        ("E2", "R12", "PAD2", "TOUCH2", "level 2"), ("E1", "R11", "PAD1", "TOUCH1", "level 1: bottom, wakes brim"),
        ("E7", "R17", "SHIELD", "SHIELD_DRV", "driven shield behind the pads")]):
    y = 109.22 + 8.89 * k
    fp = {"E8": "BathMonitor:RefPad_30x6mm", "E7": "BathMonitor:ShieldTap"}.get(e, "BathMonitor:TouchPad_30x9mm")
    P(e, "Connector:TestPoint", "REF" if e == "E8" else net, fp, 63.5, y, 90, {"1": net}, text=((-4.0, 0, "right"), (0, 0, None)), Note=what)
    NOTE(what, 17.78, y + 0.6)
    R(ref_r, R1K, 93.98, y, 90, net, sig, text=ABOVE)
    W((63.5, y), pin(ref_r, "1")); LBL(net, 68.58, y, 0); stub(ref_r, "2", sig)

# ===========================================================================
# 4. ESP32-S3
# ===========================================================================
BOX("4  Controller", 142.24, 91.44, 271.78, 182.88)
MX, MY = 205.74, 139.7
U1 = {"1": "GND", "2": "GND", "3": "+3V3", "45": "EN", "4": "IO0",
      "5": "TOUCH1", "6": "TOUCH2", "7": "TOUCH3", "8": "TOUCH4", "9": "TOUCH5", "10": "TOUCH6", "11": "TOUCH7",
      "13": "VBAT_SENSE", "14": "SDA", "15": "SCL", "16": "SENSE_3V3", "18": "SHIELD_DRV",
      "20": "BUZ_A", "21": "BUZ_B", "22": "LED_G_IO", "23": "USB_DN", "24": "USB_DP", "25": "ACC_INT", "26": "LED_R_IO", "27": "LED_B_IO"}
SIGNALS = {n: v for n, v in U1.items() if n not in ("1", "2", "3")}
U1.update({str(n): "GND" for n in range(42, 66) if n not in (44, 45)})
P("U1", "MCU_Espressif:ESP32-S3-MINI-1", "ESP32-S3-MINI-1-N8", "BathMonitor:ESP32-S3-MINI-1", MX, MY, 0, U1,
  text=((5.08, -32.0, "left"), (5.08, 34.0, "left")), MPN="ESP32-S3-MINI-1-N8",
  Note="Footprint: S2-MINI-1 pads (identical per Espressif datasheets) with the S3 20.5 mm body / 5.05 mm antenna section")
PWR("+3V3", *pin("U1", "3")); GND(*pin("U1", "1"))
for num, net in SIGNALS.items():
    stub("U1", num, net)
NC("U1", *[n for n in pins_of(load_symbol("MCU_Espressif:ESP32-S3-MINI-1")) if n not in U1])

# ===========================================================================
# 5. Water temperature (I2C; drawn with the TMP117 symbol, same pinout)
# ===========================================================================
BOX("5  Water temperature", 276.86, 91.44, 405.13, 132.08, "SENSE_3V3 is a GPIO: on only while measuring")
TX, TY = 332.74, 114.3
P("U3", "Sensor_Temperature:TMP117xxDRV", "M117Z", "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm", TX, TY, 0,
  {"5": "SENSE_3V3", "2": "GND", "1": "SCL", "6": "SDA", "4": "GND", "3": None}, text=((9.0, 5.5, "left"), (9.0, 8.0, "left")),
  MPN="M117Z", Note="Mysentech, I2C 0x44, TMP117 pads (pin 4 is NC, GND allowed), maker claims +/-0.1 C at 0-50 C. Between the bottom battery contacts")
for num, net in [("1", "SCL"), ("6", "SDA"), ("4", "GND"), ("2", "GND")]:
    stub("U3", num, net)
NC("U3", "3")
(x5, y5) = pin("U3", "5")
W((x5, y5), (x5, y5 - G)); W((x5, y5 - G), (364.49, y5 - G)); LBL("SENSE_3V3", 344.17, y5 - G, 0)
shunt("C20", C100N, 364.49, y5 - G, "SENSE_3V3")

# ===========================================================================
# 6. Buzzer, 7. motion, 8. light
# ===========================================================================
BOX("7  Motion sensor", 12.7, 187.96, 137.16, 271.78, "Always on: wakes brim when tapped or moved")
KX, KY = 88.9, 243.84
P("U7", "BathMonitor:LIS2DW12_WIDE", "LIS2DW12TR", "Package_LGA:LGA-12_2x2mm_P0.5mm", KX, KY, 0,
  {"9": "+3V3", "10": "+3V3", "4": "SDA", "1": "SCL", "2": "+3V3", "3": "+3V3", "12": "ACC_INT", "11": None,
   "5": None, "7": "GND", "6": "GND", "8": "GND"}, text=((14.0, 9.0, "left"), (14.0, 11.5, "left")),
  MPN="LIS2DW12TR", Note="I2C 0x19 (SA0 high), always powered: motion / tap wake on INT1 (active low)")
W(pin("U7", "9"), pin("U7", "10")); PWR("+3V3", *pin("U7", "9"))
W(pin("U7", "6"), pin("U7", "8")); GND(*pin("U7", "6"))
for num, net in [("4", "SDA"), ("1", "SCL"), ("12", "ACC_INT"), ("7", "GND")]:
    stub("U7", num, net)
(x2, y2), (x3, y3) = pin("U7", "2"), pin("U7", "3")
W((x2, y2), (x2 - G, y2), (x2 - G, y3), (x3, y3)); PWR("+3V3", x2 - G, y3, 180)
NC("U7", "11", "5")
Y6 = 208.28
for ref, val, x in [("C28", C100N, 27.94), ("C29", C1U, 43.18)]:
    shunt(ref, val, x, Y6, "+3V3")
W((27.94, Y6), (43.18, Y6)); PWR("+3V3", 27.94, Y6)
for ref, net, x in [("R18", "SDA", 27.94), ("R19", "SCL", 43.18)]:
    R(ref, R10K, x, 248.92, 0, "SENSE_3V3", net); stub(ref, "2", net)
W(pin("R18", "1"), pin("R19", "1")); W(pin("R18", "1"), (27.94, 240.03)); LBL("SENSE_3V3", 27.94, 240.03, 0)

BOX("8  Status light", 142.24, 187.96, 271.78, 271.78, "Common anode on the switched rail; the ESP32 dims each color")
P("D1", "Device:LED_ARGB", "RGB", "BathMonitor:LED_RGB_1615_XINGLIGHT", 218.44, 236.22, 0,
  {"1": "SENSE_3V3", "2": "LED_R", "3": "LED_G", "4": "LED_B"}, text=((0, -10.5, None), (0, 10.5, None)),
  MPN="XL-1615RGBC-RF", Note="Common-anode RGB status LED on the switched rail; cathodes on GPIO26/18/47 via R33-R35")
stub("D1", "1", "SENSE_3V3")
for ref, net, num, dy in (("R33", "LED_R", "2", -10.16), ("R34", "LED_G", "3", 0), ("R35", "LED_B", "4", 10.16)):
    R(ref, R196, 180.34, 236.22 + dy, 270, net, net + "_IO"); stub(ref, "2", net + "_IO")
    (x1, y1), (x2, y2) = pin(ref, "1"), pin("D1", num)
    W((x1, y1), (203.2, y1), (203.2, y2), (x2, y2)); LBL(net, x1 + G, y1, 0)

BOX("6  Buzzer", 276.86, 137.16, 405.13, 182.88, "20 mm piezo disc glued inside the back cover, wired to BZ1")
P("BZ1", "Connector_Generic:Conn_01x02", "Piezo 20mm", "BathMonitor:SolderWirePad_1x02_SMD_1x1.6mm_P2mm",
  368.3, 162.56, 0, {"1": "PIEZO_A", "2": "PIEZO_B"}, text=((2.54, -1.5, "left"), (2.54, 1.5, "left")),
  Note="20 mm piezo disc bonded inside the plug, wired to these pads; driven differentially by GPIO16/17")
for ref, a, c, num, y in [("R31", "BUZ_A", "PIEZO_A", "1", 157.48), ("R32", "BUZ_B", "PIEZO_B", "2", 170.18)]:
    R(ref, R1K, 314.96, y, 90, a, c); stub(ref, "1", a)
    (x2, y2) = pin("BZ1", num)
    W(pin(ref, "2"), (355.6, y), (355.6, y2), (x2, y2)); LBL(c, 325.12, y, 0)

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
    for t, x, y, size in TEXTS:
        items.append([Sym("text"), t, [Sym("at"), x, y, 0], eff(size=size, justify="left bottom"), [Sym("uuid"), uid("t", t, x, y)]])
    for x0, y0, x1, y1 in BOXES:
        items.append([Sym("rectangle"), [Sym("start"), x0, y0], [Sym("end"), x1, y1],
                      [Sym("stroke"), [Sym("width"), 0.2], [Sym("type"), Sym("default")]], [Sym("fill"), [Sym("type"), Sym("none")]],
                      [Sym("uuid"), uid("box", x0, y0)]])

    sch = [Sym("kicad_sch"), [Sym("version"), 20230121], [Sym("generator"), Sym("eeschema")],
           [Sym("uuid"), ROOT], [Sym("paper"), "A3"],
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
