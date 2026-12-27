#!/usr/bin/env python3
"""brim v3 probe: FDC1004, M117Z and LIS2DW12 on a 4-wire cable. One A4 page.   python3 hardware/v3-wired/tools/probe_sch.py"""
from sch import *  # noqa: F401,F403

V = "PROBE_3V3"
BOX("1  Cable", 12.7, 12.7, 88.9, 88.9, "Wires soldered here, then potted")
P("J1", "Connector_Generic:Conn_01x04", "Cable", "BathMonitor:CablePads_1x04_P2.6mm", 63.5, 43.18, 0,
  {"1": V, "2": "SDA", "3": "GND", "4": "SCL"}, text=((2.54, 0, "left"), (2.54, 2.54, "left")), Note="1.5 m, 4-core. 3.3 V, on only while measuring")
for n, net in (("1", V), ("2", "SDA"), ("3", "GND"), ("4", "SCL")):
    stub("J1", n, net, 2)
C("C25", C1U, 33.02, 66.04, 0, V, "GND"); stub("C25", "1", V); GND(*pin("C25", "2"))
PWR("FLAG", 55.88, 66.04); W((55.88, 66.04), (55.88, 71.12)); GND(55.88, 71.12)
W((68.58, 66.04), (68.58, 71.12)); PWR("FLAG", 68.58, 66.04); LBL(V, 68.58, 71.12, 270)

BOX("2  Water level: FDC1004", 93.98, 12.7, 284.48, 88.9, "Electrodes in board order, top to bottom. I2C 0x50")
P("U5", "BathMonitor:FDC1004DGS", "FDC1004DGSR", "Package_SO:VSSOP-10_3x3mm_P0.5mm", 210.82, 50.8, 0,
  {"1": "SHIELD", "2": "PAD1", "3": "PAD5", "4": "PAD6", "5": "PAD_REF", "7": "GND", "8": V, "9": "SCL", "10": "SDA"},
  text=((5.08, -14.5, "left"), (5.08, 15.5, "left")), MPN="FDC1004DGSR", Note="CIN1..4 = PAD1, PAD5, PAD6, REF as on v1")
for n, net in (("1", "SHIELD"), ("2", "PAD1"), ("3", "PAD5"), ("4", "PAD6"), ("5", "PAD_REF"), ("9", "SCL"), ("10", "SDA")):
    stub("U5", n, net)
NC("U5", "6"); GND(*pin("U5", "7"))
x, y = pin("U5", "8"); W((x, y), (x, 30.48), (238.76, 30.48)); LBL(V, 228.6, 30.48, 0); shunt("C24", C100N, 238.76, 30.48, V)
for k, (e, net, what, fp) in enumerate([
        ("E8", "PAD_REF", "dry reference, above the full line", "RefPad_30x6mm"), ("E6", "PAD6", "level 6: default alarm", "TouchPad_30x9mm"),
        ("E5", "PAD5", "level 5", "TouchPad_30x9mm"), ("E9", "GND", "ties the water to circuit ground", "WaterGround_30x25mm"),
        ("E1", "PAD1", "level 1: bottom, water arrives", "LevelPad_30x7mm"), ("E7", "SHIELD", "driven shield behind the pads", "ShieldTap")]):
    yy = 33.02 + 8.89 * k
    P(e, "Connector:TestPoint", {"E8": "REF", "E9": "GND"}.get(e, net), "BathMonitor:" + fp, 157.48, yy, 90, {"1": net}, text=((-4.0, 0, "right"), (0, 0, None)), Note=what)
    stub(e, "1", net) if net == "GND" else (W((157.48, yy), (165.1, yy)), LBL(net, 165.1, yy, 0))
    NOTE(what, 99.06, yy + 0.6)

BOX("3  Water temperature", 12.7, 93.98, 137.16, 157.48, "I2C 0x44. Behind PAD1. Drawn with the TMP117 symbol, same pinout")
P("U3", "Sensor_Temperature:TMP117xxDRV", "M117Z", "Package_SON:WSON-6-1EP_2x2mm_P0.65mm_EP1x1.6mm", 63.5, 129.54, 0,
  {"5": V, "2": "GND", "1": "SCL", "6": "SDA", "4": "GND"}, text=((9.0, 5.5, "left"), (9.0, 8.0, "left")), MPN="M117Z",
  Note="Mysentech, TMP117 pads (pin 4 is NC, GND allowed), maker claims +/-0.1 C at 0-50 C")
for n, net in (("1", "SCL"), ("6", "SDA"), ("4", "GND"), ("2", "GND")):
    stub("U3", n, net)
NC("U3", "3"); x, y = pin("U3", "5"); W((x, y), (x, y - G), (95.25, y - G)); LBL(V, 74.93, y - G, 0); shunt("C20", C100N, 95.25, y - G, V)

BOX("4  Tilt: is the probe still in place?", 142.24, 93.98, 284.48, 157.48, "I2C 0x19 (SA0 high). Read only while the probe is on")
P("U7", "BathMonitor:LIS2DW12_WIDE", "LIS2DW12TR", "Package_LGA:LGA-12_2x2mm_P0.5mm", 218.44, 129.54, 0,
  {"9": V, "10": V, "4": "SDA", "1": "SCL", "2": V, "3": V, "7": "GND", "6": "GND", "8": "GND"}, text=((14.0, 9.0, "left"), (14.0, 11.5, "left")),
  MPN="LIS2DW12TR", Note="Tilt only; interrupts not used")
W(pin("U7", "9"), pin("U7", "10")); x, y = pin("U7", "9"); W((x, y), (170.18, y)); LBL(V, 182.88, y, 180); shunt("C28", C100N, 170.18, y, V)
W(pin("U7", "6"), pin("U7", "8")); GND(*pin("U7", "6"))
for n, net in (("4", "SDA"), ("1", "SCL"), ("7", "GND")):
    stub("U7", n, net)
(x2, y2), (x3, y3) = pin("U7", "2"), pin("U7", "3")
W((x2, y2), (x2 - G, y2), (x2 - G, y3), (x3, y3)); W((x2 - G, y3), (x2 - 2 * G, y3)); LBL(V, x2 - 2 * G, y3, 180)
NC("U7", "11", "12", "5")

if __name__ == "__main__":
    sys.exit(not finish("brim_probe", "brim v3 probe", "A4"))
