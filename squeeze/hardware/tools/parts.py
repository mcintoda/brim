"""squeeze main board: every part, its footprint, value, LCSC number and pin -> net map.

This file is the single source of truth for the electronics. gen_pcb.py builds the board from it,
jlc_outputs.py builds the JLC BOM from it, and netlist_doc.py renders it for review
(docs/schematic.md). The circuit blocks are explained in docs/design.md section 5.

LCSC numbers: the ICs, connectors and special parts were looked up on lcsc.com (Nov-Dec 2026).
Plain resistors and capacitors carry no number: JLC's BOM matcher fills them from the comment
(value, package, rating), and you confirm each line on the order page.
"""
R0402 = "Resistor_SMD:R_0402_1005Metric"
C0402 = "Capacitor_SMD:C_0402_1005Metric"
C0603 = "Capacitor_SMD:C_0603_1608Metric"
C0805 = "Capacitor_SMD:C_0805_2012Metric"
WIRE3 = "Squeeze:Wire_1x03_P2.2mm_D0.9mm"
JST4 = "Connector_JST:JST_SH_SM04B-SRSS-TB_1x04-1MP_P1.00mm_Horizontal"
TP = "TestPoint:TestPoint_Pad_D1.0mm"

PARTS = []


# JLC part for each passive, by (value, rating): checked against JLC's stock list 2026-12-24
LCSC = {
    ("10uF", "25V X5R 0805"): "C15850",
    ("100nF", "50V X7R 0402"): "C307331", ("1uF", "10V X5R 0402"): "C52923", ("10uF", "10V X5R 0603"): "C19702",
    ("10nF", "50V X7R 0402"): "C15195", ("22uF", "25V X5R 0805"): "C45783", ("100nF", "16V X7R 0402"): "C1525",
    ("10k", "1% 0402"): "C25744", ("4.7k", "1% 0402"): "C25900", ("5.1k", "1% 0402"): "C25905",
    ("100k", "1% 0402"): "C25741", ("2.2k", "1% 0402"): "C25879", ("100", "1% 0402"): "C25076",
    ("56k", "1% 0402"): "C25796", ("220", "1% 0402"): "C25091", ("22", "1% 0402"): "C25092",
}


def P(ref, fp, value, nets, lcsc="", rating="", note="", placed=True):
    PARTS.append(dict(ref=ref, fp=fp, value=value, nets=nets, lcsc=lcsc or LCSC.get((value, rating), ""), rating=rating, note=note, placed=placed))


def R(ref, value, a, b, note=""):
    P(ref, R0402, value, {"1": a, "2": b}, rating="1% 0402", note=note)


def C(ref, value, a, b, fp=C0402, rating="", note=""):
    P(ref, fp, value, {"1": a, "2": b}, rating=rating, note=note)


GND = "GND"

# ---------------------------------------------------------------- ESP32-C3 module
ESP_GND = ["1", "2", "11", "14"] + [str(n) for n in range(36, 54)]
P("U1", "Squeeze:ESP32-C3-MINI-1U", "ESP32-C3-MINI-1U-N4",
  {**{n: GND for n in ESP_GND},
   "3": "+3V3", "8": "EN",
   "12": "V5_SENSE",     # GPIO0  ADC1_CH0 (GPIO1, pin 13: unused)
   "5": "IO2",           # GPIO2  strapping: pulled up, unused
   "6": "LED_R",         # GPIO3  (LED cathodes, active low)
   "18": "LED_G",        # GPIO4
   "19": "LED_B",        # GPIO5
   "20": "SDA",          # GPIO6
   "21": "SCL",          # GPIO7
   "22": "IO8",          # GPIO8  strapping: pulled up, unused
   "23": "BOOT",         # GPIO9  strapping: internal pull-up, test pad to GND for recovery
   "16": "SERVO_PWM",    # GPIO10
   "26": "USB_DN_U",       # GPIO18
   "27": "USB_DP_U",       # GPIO19
   "30": "SERVO_EN",     # GPIO20
   "31": "TXD",          # GPIO21 U0TXD test pad
   },
  lcsc="C2911374", note="External antenna on the module's U.FL: adhesive 2.4 GHz FPC antenna (hand part)")
C("C30", "10uF", "+3V3", GND, fp=C0603, rating="10V X5R 0603")
C("C31", "100nF", "+3V3", GND, rating="16V X7R 0402")
R("R30", "10k", "+3V3", "EN", note="EN pull-up; with C32 a ~10 ms reset delay")
C("C32", "1uF", "EN", GND, rating="10V X5R 0402")
R("R31", "10k", "+3V3", "IO2")
R("R32", "10k", "+3V3", "IO8")

# ---------------------------------------------------------------- 5 V input: an upright USB-C socket under the board, through the base's floor
# J1 -> F1 -> +5V -> U3 (3.3 V) and U5 (servo switch). J1, R12, R13, D2, D3 and F1 are on the underside, everything else on top. No battery, no charger
P("J1", "Squeeze:USB_C_HRO_TYPE-C-31-E-17", "TYPE-C-31-E-17",
  {**{n: GND for n in ("A1", "A12", "B1", "B12", "S1")}, **{n: "VBUS" for n in ("A4", "A9", "B4", "B9")}, "A5": "CC1", "B5": "CC2",
   "A6": "USB_DP", "B6": "USB_DP", "A7": "USB_DN", "B7": "USB_DN", "A8": None, "B8": None},
  lcsc="C7424785", note="upright USB-C socket with a rubber sealing ring, 6.0 mm high, IPX5, 5 A. Data for flashing and the log; a power bank ignores it")
R("R12", "5.1k", "CC1", GND, note="tells the USB-C source to give 5 V. One resistor per CC pin: a shared one fails with some cables")
R("R13", "5.1k", "CC2", GND)
P("F1", "Fuse:Fuse_1206_3216Metric", "nSMD200-12V", {"1": "VBUS", "2": "+5V"}, lcsc="C22436017",
  note="resettable fuse: holds 2 A, trips at 3.5 A, 12 V. A short on the board should not burn")
P("D4", "Diode_SMD:D_SOD-123F", "SMF5.0A", {"1": "+5V", "2": GND}, lcsc="C151296",
  note="surge clamp, 9.2 V at most: a long cable plugged in live rings up to ~10 V. Everything on +5V is rated 16 V or more")
C("C16", "100nF", "+5V", GND, rating="50V X7R 0402")
R("R4", "100k", "+5V", "V5_SENSE", note="+5V x 56/156: 5.5 V reads 1.97 V. Shows a weak supply or cable")
R("R5", "56k", "V5_SENSE", GND)
C("C24", "100nF", "V5_SENSE", GND, rating="16V X7R 0402")

# ---------------------------------------------------------------- 3.3 V
P("U3", "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm", "TLV76733DRVR",
  {"1": "+3V3", "2": "+3V3", "3": GND, "4": "+5V", "5": GND, "6": "+5V", "7": GND},
  lcsc="C2848334", note="1 A LDO, input up to 16 V (18 V absolute), so it outlives D4's clamp voltage. SNS (2) to OUT")
C("C14", "10uF", "+5V", GND, fp=C0805, rating="25V X5R 0805", note="also the input capacitor of the servo switch. 10 uF is USB's plug-in limit")
C("C15", "10uF", "+3V3", GND, fp=C0603, rating="10V X5R 0603")

# ---------------------------------------------------------------- squeeze sensor
P("U4", "Squeeze:Bosch_LGA-10_2x2mm_BMP581", "BMP581",
  {"1": "+3V3", "2": "SCL", "3": GND, "4": "SDA", "5": GND, "6": "+3V3", "7": GND, "8": GND, "9": GND, "10": "+3V3"},
  lcsc="C5362283", note="I2C address 0x46 (SDO to GND), CSB high = I2C, INT unused = GND. Keep its port hole free of "
  "coating. Replaces the BMP280 (discontinued)")
C("C25", "100nF", "+3V3", GND, rating="16V X7R 0402")
R("R6", "4.7k", "+3V3", "SDA")
R("R7", "4.7k", "+3V3", "SCL")

# ---------------------------------------------------------------- servo supply: switched 5 V
P("U5", "Package_TO_SOT_SMD:SOT-23-6", "TPS22810DBVR",
  {"1": "+5V", "2": GND, "3": "SERVO_EN", "4": "SW_CT", "5": "VSERVO", "6": "VSERVO"},
  lcsc="C205990", note="2 A load switch, 79 mohm, 20 V, thermal shutdown. Off: servo disconnected and its capacitors emptied (QOD)")
C("C19", "10nF", "SW_CT", GND, rating="50V X7R 0402", note="turn-on ramp 46.62 / 10000 = 4.7 V/ms: filling C17 + C18 takes 0.2 A for 1 ms")
C("C17", "22uF", "VSERVO", GND, fp=C0805, rating="25V X5R 0805")
C("C18", "22uF", "VSERVO", GND, fp=C0805, rating="25V X5R 0805")
R("R10", "2.2k", "SERVO_EN", GND, note="servo off while the ESP32 boots, flashes or sleeps: GPIO20 (U0RXD) has a ~45k pull-up "
  "after reset, so EN sits at 0.15 V (on above 1.13 V)")
R("R11", "100", "SERVO_PWM", "SERVO_SIG")
P("D6", "Diode_SMD:D_SOD-123F", "SMF5.0A", {"1": "VSERVO", "2": GND}, lcsc="C151296",
  note="clamp for what the servo motor feeds back when it brakes or is pushed; same part as D4")
P("R19", "Resistor_SMD:R_0805_2012Metric", "50m", {"1": "VSERVO", "2": "SERVO_5V"}, rating="1% 0805 750mW", lcsc="C42389461",
  note="servo current sense: 1 A gives 50 mV and 50 mW. Behind C17 + C18, so it sees the servo alone")
P("U6", "Package_SO:VSSOP-10_3x3mm_P0.5mm", "INA226AQDGSRQ1",
  {"1": GND, "2": GND, "3": None, "4": "SDA", "5": "SCL", "6": "+3V3", "7": GND, "8": "SERVO_5V", "9": "SERVO_5V", "10": "VSERVO"},
  lcsc="C2653835", note="servo current and voltage monitor, I2C address 0x40. 0.05 mA per step, up to 1.64 A. ALERT (3) unused")
C("C26", "100nF", "+3V3", GND, rating="16V X7R 0402")
P("J2", WIRE3, "Servo MG90S", {"1": "SERVO_5V", "2": GND, "3": "SERVO_SIG"}, placed=False,
  note="metal gears (not the plastic SG90). Cut the plug off: red to 1, brown to 2, orange to 3")

# ---------------------------------------------------------------- USB data protection
R("R20", "22", "USB_DP", "USB_DP_U", note="USB series resistor by the ESP32 (Espressif: 22 or 33 ohm). Also keeps most of a static discharge in D2")
R("R21", "22", "USB_DN", "USB_DN_U", note="as R20, for D3")
for _ref, _net in (("D2", "USB_DP"), ("D3", "USB_DN")):
    P(_ref, "Diode_SMD:D_SOD-882", "TPD1E10B06DPYR (UMW)", {"1": _net, "2": GND}, lcsc="C2987697",
      note="static protection of the USB data line, 12 pF. Bidirectional: works either way round. TI original: C48260 (few in stock)")

# ---------------------------------------------------------------- RGB LED (on the break-off tab, plugged to J4)
R("R16", "220", "LED_R", "LED_RK")
R("R17", "100", "LED_G", "LED_GK")
R("R18", "100", "LED_B", "LED_BK")
P("D5", "Package_TO_SOT_SMD:SOT-23", "BAV99", {"1": "+5V", "3": None, "2": "LED_A"}, lcsc="C2500",
  note="two diodes in series: 5 V - 1.4 V = 3.6 V for the LED. An LED that is off must not lift its GPIO above 3.6 V")
P("J4", JST4, "SM04B-SRSS-TB", {"1": "LED_A", "2": "LED_RK", "3": "LED_GK", "4": "LED_BK", "MP": None}, lcsc="C160404",
  note="socket for the light's cable: a 100 mm Qwiic / STEMMA QT cable to J5, wired straight through. Common anode. Not an I2C port")
P("D1", "Squeeze:LED_RGB_1615_XINGLIGHT", "XL-1615RGBC-RF",
  {"1": "TAB_A", "2": "TAB_R", "3": "TAB_G", "4": "TAB_B"}, lcsc="C965840", note="common anode, on the break-off tab")
P("J5", JST4, "SM04B-SRSS-TB", {"1": "TAB_A", "2": "TAB_R", "3": "TAB_G", "4": "TAB_B", "MP": None}, lcsc="C160404",
  note="same socket, on the underside of the LED tab")

# ---------------------------------------------------------------- test pads
for ref, net in (("TP1", "BOOT"), ("TP2", "TXD"), ("TP3", GND), ("TP5", "+3V3"), ("TP6", "+5V")):
    P(ref, TP, net, {"1": net}, placed=False)


def nets():
    out = {}
    for p in PARTS:
        for pin, n in p["nets"].items():
            if n:
                out.setdefault(n, []).append((p["ref"], pin))
    return out


if __name__ == "__main__":
    ns = nets()
    for n in sorted(ns):
        print(f"{n:12s} {len(ns[n]):3d}  " + " ".join(f"{r}.{p}" for r, p in ns[n][:10]))
    bad = [n for n, m in ns.items() if len({r for r, _ in m}) < 2]
    print(len(PARTS), "parts,", len(ns), "nets; single-part nets:", bad)
