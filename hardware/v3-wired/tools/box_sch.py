#!/usr/bin/env python3
"""brim v3 box: 2 x AA, TPS63900, ESP32-S3, light, buzzer, button and the probe connector. One A3 page.
Power, light and buzzer are v2 AAA's circuits.   python3 hardware/v3-wired/tools/box_sch.py

SDA / SCL are GPIO1 / GPIO2, not 10 / 11 as on v1: the low-power core's I2C can only use GPIO1 or 3 (SDA) and GPIO0 or 2 (SCL)."""
from sch import *  # noqa: F401,F403

BOX("1  Power: 2 x AA to 3.3 V", 12.7, 12.7, 297.18, 86.36)
Y = 40.64
P("BT1", "Connector_Generic:Conn_01x02", "2 x AA", "Connector_Wire:SolderWire-0.5sqmm_1x02_P4.6mm_D0.9mm_OD2.1mm", 33.02, Y + 2.54, 180,
  {"1": "GND", "2": "BATT_IN"}, text=((-3.0, -6.5, None), (-3.0, 6.0, None)), Note="Holder leads soldered here: 1 = black (-), 2 = red (+)")
W(pin("BT1", "1"), (48.26, Y + 2.54), (48.26, Y + 7.62)); GND(48.26, Y + 7.62); W((48.26, Y + 5.08), (53.34, Y + 5.08)); PWR("FLAG", 53.34, Y + 5.08)
P("Q2", "Transistor_FET:AO3401A", "AO3401A", "Package_TO_SOT_SMD:SOT-23", 68.58, Y + 2.54, 90, {"1": "GND", "2": "VBAT", "3": "BATT_IN"},
  text=((0, -9.0, None), (0, -6.5, None)), Note="Reverse polarity: body diode starts it, then the channel carries the current")
GND(*pin("Q2", "1")); NOTE("blocks reversed cells", 58.42, Y + 16.0)
W(pin("BT1", "2"), pin("Q2", "3")); LBL("BATT_IN", 48.26, Y, 0)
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
W(pin("U8", "5"), pin("R40", "1")); GND(*pin("R40", "2")); LBL("CFG3", *pin("R40", "1"), 180)
NOTE("R40 sets 3.3 V. Never 36.5k: that gives 5 V", 88.9, Y + 30.5)
P("L2", "Device:L", "2.2uH 3.6A", "Inductor_SMD:L_1008_2520Metric", UX, Y - 10.16, 90, {"1": "LX1", "2": "LX2"}, text=((0, -5.08, None), (0, -2.54, None)),
  MPN="DFE252012F-2R2M=P2", Note="Saturation 3.6 A (TPS63900 needs >= 2 A)")
W(pin("L2", "1"), pin("U8", "9")); W(pin("L2", "2"), pin("U8", "7")); LBL("LX1", UX - 3.81, Y - 7.62, 180); LBL("LX2", UX + 3.81, Y - 7.62, 0)
W(pin("U8", "8"), pin("U8", "11")); GND(*pin("U8", "8"))
W(pin("U8", "6"), (223.52, Y)); PWR("+3V3", 223.52, Y); TP("TP1", "+3V3", 187.96, Y, 0)
shunt("C15", C10U, 160.02, Y, "+3V3"); shunt("C13", C10U, 173.99, Y, "+3V3")
shunt("C17", C10U, 198.12, Y, "+3V3"); shunt("C18", C100N, 210.82, Y, "+3V3"); NOTE("C17, C18 at the module", 195.58, Y + 14.5)
PWR("VBAT", 243.84, Y)
R("R7", R1M, 243.84, Y + 3.81, 0, "VBAT", "VBAT_SENSE"); R("R8", R1M, 243.84, Y + 13.97, 0, "VBAT_SENSE", "GND"); GND(*pin("R8", "2"))
W(pin("R7", "2"), pin("R8", "1")); W((243.84, Y + 8.89), (269.24, Y + 8.89)); LBL("VBAT_SENSE", 269.24, Y + 8.89, 0)
W((259.08, Y + 8.89), (259.08, Y + 10.16)); C("C16", C100N, 259.08, Y + 13.97, 0, "VBAT_SENSE", "GND"); GND(*pin("C16", "2"))
NOTE("Battery voltage / 2", 236.22, Y + 26.0)

BOX("2  Reset, USB programming", 302.26, 12.7, 405.13, 86.36, "Test pads, bench only: never with the probe in water. Cells out first")
EX, EY = 332.74, 45.72
R("R9", R10K, EX, EY - 3.81, 0, "+3V3", "EN"); PWR("+3V3", *pin("R9", "1"))
C("C19", C1U, EX, EY + 3.81, 180, "GND", "EN", text=((-3.0, -1.0, "right"), (-3.0, 1.5, "right"))); GND(*pin("C19", "1"))
W((317.5, EY), (EX, EY)); LBL("EN", 317.5, EY, 180); W((EX, EY), (350.52, EY)); TP("TP3", "EN", 350.52, EY, 0)
for k, (ref, net) in enumerate([("TP4", "IO0"), ("TP5", "USB_DP"), ("TP6", "USB_DN"), ("TP2", "GND")]):
    y = 33.02 + 10.16 * k
    TP(ref, net, 388.62, y, 270); W((378.46, y), (388.62, y))
    GND(378.46, y) if net == "GND" else LBL(net, 378.46, y, 180)

BOX("3  Probe cable", 12.7, 91.44, 137.16, 182.88, "Rail and bus come from GPIOs: power is on only while measuring")
P("J2", "Connector_Generic:Conn_01x04", "JST PH 4-pin", "Connector_JST:JST_PH_B4B-PH-SM4-TB_1x04-1MP_P2.00mm_Vertical", 121.92, 121.92, 0,
  {"1": "PROBE_3V3", "2": "SDA_C", "3": "GND", "4": "SCL_C"}, text=((-1.0, -6.0, None), (-1.0, 9.5, None)), MPN="B4B-PH-SM4-TB(LF)(SN)", Note="Same order as the probe's J1")
xl = 45.72
for num, ref, val, a, c in (("1", "R41", "22R 1%", "SENSE_3V3", "PROBE_3V3"), ("2", "R42", "100R 1%", "SDA", "SDA_C"), ("4", "R43", "100R 1%", "SCL", "SCL_C")):
    y = pin("J2", num)[1]; yy = {"1": y - 7.62, "2": y, "4": y + 7.62}[num]
    R(ref, val, 66.04, yy, 90, a, c, text=ABOVE); NOTE(val.split()[0], 64.0, yy + 3.6)
    W(pin(ref, "2"), (109.22, yy), (109.22, y), pin("J2", num)); LBL(c, 80.01, yy, 0)
    W((25.4, yy), pin(ref, "1")); LBL(a, 25.4, yy, 180)
x, y = pin("J2", "3"); W((x, y), (x - 2.54, y)); GND(x - 2.54, y, 270)
R("R18", "2.2k 1%", 27.94, 147.32, 0, "SENSE_3V3", "SDA"); R("R19", "2.2k 1%", 45.72, 147.32, 0, "SENSE_3V3", "SCL")
for ref, n in (("R18", "SDA"), ("R19", "SCL")):
    stub(ref, "2", n)
W(pin("R18", "1"), pin("R19", "1")); W(pin("R18", "1"), (27.94, 140.97)); LBL("SENSE_3V3", 27.94, 140.97, 0)
P("D2", "Power_Protection:TPD4E05U06DQA", "TPD4E05U06DQAR", "Package_SON:USON-10_2.5x1.0mm_P0.5mm", 93.98, 157.48, 0,
  {"1": "PROBE_3V3", "2": "SDA_C", "4": "SCL_C", "5": "GND", "3": "GND", "8": "GND"}, text=((3.0, -14.0, "left"), (3.0, 14.0, "left")),
  MPN="TPD4E05U06DQAR", Note="Static clamps at the cable connector")
for n, net in (("1", "PROBE_3V3"), ("2", "SDA_C"), ("4", "SCL_C"), ("5", "GND")):
    stub("D2", n, net)
GND(*pin("D2", "3")); NC("D2", "6", "7", "9", "10")

BOX("4  Controller", 142.24, 91.44, 271.78, 182.88)
MX, MY = 205.74, 139.7
U1 = {"1": "GND", "2": "GND", "3": "+3V3", "45": "EN", "4": "IO0", "5": "SDA", "6": "SCL", "13": "VBAT_SENSE", "16": "SENSE_3V3",
      "20": "BUZ_A", "21": "BUZ_B", "22": "LED_G_IO", "23": "USB_DN", "24": "USB_DP", "25": "BTN_N", "26": "LED_R_IO", "27": "LED_B_IO"}
SIGNALS = {n: v for n, v in U1.items() if n not in ("1", "2", "3")}
U1.update({str(n): "GND" for n in range(42, 66) if n not in (44, 45)})
P("U1", "MCU_Espressif:ESP32-S3-MINI-1", "ESP32-S3-MINI-1-N8", "BathMonitor:ESP32-S3-MINI-1", MX, MY, 0, U1,
  text=((5.08, -32.0, "left"), (5.08, 34.0, "left")), MPN="ESP32-S3-MINI-1-N8", Note="As v1, except SDA = GPIO1 and SCL = GPIO2 (low-power core I2C pins)")
PWR("+3V3", *pin("U1", "3")); GND(*pin("U1", "1"))
for num, net in SIGNALS.items():
    stub("U1", num, net)
NC("U1", *[n for n in pins_of(load_symbol("MCU_Espressif:ESP32-S3-MINI-1")) if n not in U1])
NOTE("SDA, SCL on GPIO1, 2: the low-power core reads the probe", 147.32, 180.34)

BOX("5  Silence button", 276.86, 91.44, 405.13, 132.08, "Pressed through a thin spot in the lid; also wakes brim")
R("R44", R10K, 317.5, 109.22, 0, "+3V3", "BTN_N"); PWR("+3V3", *pin("R44", "1"))
W(pin("R44", "2"), (317.5, 118.11)); W((299.72, 118.11), (317.5, 118.11), (332.74, 118.11)); LBL("BTN_N", 299.72, 118.11, 180)
P("SW1", "Switch:SW_Push", "TS-1187A-B-A-B", "Button_Switch_SMD:SW_Push_1P1T_XKB_TS-1187A", 355.6, 118.11, 0, {"1": "BTN_N", "2": "GND"},
  text=((0, -6.0, None), (0, 3.5, None)), MPN="TS-1187A-B-A-B")
W((332.74, 118.11), pin("SW1", "1")); W(pin("SW1", "2"), (373.38, 118.11)); GND(373.38, 118.11)
C("C23", C100N, 332.74, 121.92, 0, "BTN_N", "GND"); GND(*pin("C23", "2"))

BOX("6  Buzzer", 276.86, 137.16, 405.13, 182.88, "20 mm piezo disc glued inside the lid, wired to BZ1")
P("BZ1", "Connector_Generic:Conn_01x02", "Piezo 20mm", "BathMonitor:SolderWirePad_1x02_SMD_1x1.6mm_P2mm",
  368.3, 162.56, 0, {"1": "PIEZO_A", "2": "PIEZO_B"}, text=((2.54, -1.5, "left"), (2.54, 1.5, "left")), Note="Driven differentially by GPIO16/17")
for ref, a, c, num, y in [("R31", "BUZ_A", "PIEZO_A", "1", 157.48), ("R32", "BUZ_B", "PIEZO_B", "2", 170.18)]:
    R(ref, R1K, 314.96, y, 90, a, c); stub(ref, "1", a); (x2, y2) = pin("BZ1", num)
    W(pin(ref, "2"), (355.6, y), (355.6, y2), (x2, y2)); LBL(c, 325.12, y, 0)

BOX("7  Status light", 142.24, 187.96, 271.78, 271.78, "Common anode on 3.3 V, so its current never touches the probe rail")
P("D1", "Device:LED_ARGB", "RGB", "BathMonitor:LED_RGB_1615_XINGLIGHT", 218.44, 236.22, 0,
  {"1": "+3V3", "2": "LED_R", "3": "LED_G", "4": "LED_B"}, text=((0, -10.5, None), (0, 10.5, None)), MPN="XL-1615RGBC-RF",
  Note="Cathodes on GPIO26/18/47 via R33-R35. Pins must be high impedance or high when dark")
stub("D1", "1", "+3V3")
for ref, net, num, dy in (("R33", "LED_R", "2", -10.16), ("R34", "LED_G", "3", 0), ("R35", "LED_B", "4", 10.16)):
    R(ref, R196, 180.34, 236.22 + dy, 270, net, net + "_IO"); stub(ref, "2", net + "_IO")
    (x1, y1), (x2, y2) = pin(ref, "1"), pin("D1", num)
    W((x1, y1), (203.2, y1), (203.2, y2), (x2, y2)); LBL(net, x1 + G, y1, 0)

if __name__ == "__main__":
    sys.exit(not finish("brim_box", "brim v3 box", "A3"))
