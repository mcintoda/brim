#!/usr/bin/env python3
"""Turn the routed rev C board into the v2 AAA board: remove the Qi / LiPo / LDO / FDC1004 / TMP117 parts and copper, move
the electrode lanes to In2 (nothing but the battery contacts is on B.Cu under the cells), add the power section by hand.
What is left open is routed by fixroute. Coordinates: mm from the board's top-left corner, seen from the FRONT.

    python3 hardware/v2-aaa/tools/make_board.py && python3 hardware/v2-aaa/tools/board.py fixroute
"""
import os
import shutil
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import board as B  # noqa: E402

SRC = os.path.join(B.V2, "..", "kicad", "bath_monitor.kicad_pcb")
OX, OY = 100.0, 50.0
F, I2, BK = pcbnew.F_Cu, pcbnew.In2_Cu, pcbnew.B_Cu

PLACE = {  # x, y, rotation before the flip to the back
    "BT1": (13.4, 42.9, 0), "BT4": (24.6, 42.9, 0), "BT2": (13.4, 94.4, 0), "BT3": (24.6, 94.4, 0),
    "Q2": (4.6, 27.2, 270),
    "U8": (3.4, 18.6, 180), "L2": (7.6, 18.6, 90), "C14": (5.6, 21.6, 180), "C22": (5.6, 23.4, 180),
    "C15": (5.6, 15.6, 180), "C13": (5.6, 13.4, 180), "R40": (1.75, 15.9, 90),
    "R36": (28.13, 10.38, 0), "TH2": (19.0, 93.0, 0), "C20": (32.4, 15.4, 0),
}
RIP_ALL = {"VBAT", "SENSE_3V3", "SDA", "SCL", "PAD_REF", "SHIELD"}      # re-routed (the rail and bus left the electrode area)
LANES = {"PAD_REF": (12.4, 35.0), "PAD6": (13.0, 46.5), "PAD5": (13.6, 56.5), "PAD4": (14.2, 66.5), "PAD3": (14.8, 76.5),
         "PAD2": (15.4, 86.5), "PAD1": (16.0, 98.35)}


def mm(v):
    return pcbnew.FromMM(v)


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def xy(p):
    return p.x / 1e6 - OX, p.y / 1e6 - OY


def main():
    shutil.copy(SRC, B.PCB)
    # stage 1: nets and parts through the shared sync tool
    m = B.tool("sync_pcb")
    m.NEW_PLACE.clear(); m.NEW_PLACE.update(PLACE); m.RENAME.clear()
    b = pcbnew.LoadBoard(B.PCB)
    for fp in list(b.GetFootprints()):                    # C13-C15, C20, C22 change place or size: make them again
        if fp.GetReference() in PLACE:
            b.Delete(fp)
    b.Save(B.PCB)
    m.main()

    b = pcbnew.LoadBoard(B.PCB)
    for d in list(b.GetDrawings()):
        if d.GetClass() == "PCB_TEXT" and d.GetText() in ("BATT", "-", "+", "REC", "BAT", "BATTERY 320 mAh (red wire = BATT +)",
                                                          "QI COIL (behind battery)") or d.GetLayer() in (
                pcbnew.Dwgs_User, pcbnew.Cmts_User) or (d.GetLayer() == pcbnew.B_SilkS and d.GetClass() != "PCB_TEXT"):
            b.Delete(d)
    parts_xy = []
    for t in list(b.GetTracks()):
        n = t.GetNetname()
        pts = [xy(t.GetPosition())] if t.GetClass() == "PCB_VIA" else [xy(t.GetStart()), xy(t.GetEnd())]
        low, left = max(y for _, y in pts), min(x for x, _ in pts)
        keep_via = t.GetClass() == "PCB_VIA" and (n in LANES or n == "SHIELD")
        if n in RIP_ALL and not (keep_via and low > 34):
            b.Delete(t)
        elif low > 29.5 and not (keep_via and (n == "SHIELD" or abs(pts[0][0] - LANES[n][0]) < 0.05 and low > 34)):
            b.Delete(t)
        elif left < 10.9 and n in ("GND", "+3V3", "CFG3", "LX1", "LX2"):
            b.Delete(t)                                   # old charger area: copper re-made around the new parts
        elif n in ("GND", "+3V3") and all(27.0 < x < 35 and y < 10.95 for x, y in pts) and max(x for x, _ in pts) > (30.5 if n == "+3V3" else 0):
            b.Delete(t)                                   # old LDO area
    for z in list(b.Zones()):                             # rev C gap fills are re-made by close_gaps.py
        if z.GetZoneName():
            b.Delete(z)

    def net(n):
        return b.FindNet(n)

    def track(n, pts, w=0.2, lay=BK):
        for a, c in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(P(*a)); t.SetEnd(P(*c)); t.SetLayer(lay); t.SetWidth(mm(w)); t.SetNet(net(n)); b.Add(t)

    def via(n, *pts, d=0.6, drill=0.3):
        for q in pts:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(P(*q)); v.SetWidth(mm(d)); v.SetDrill(mm(drill)); v.SetNet(net(n)); b.Add(v)

    # electrode lanes on In2 from the electrode's via up to a staggered via in the gap between REF and PAD6 (y 38..42: a
    # via anywhere else would hit an electrode on the water side), then B.Cu to the resistors
    for k, (n, (x, y)) in enumerate(LANES.items()):
        if n == "PAD1":                                   # its via moves off the battery contact pad
            for t in list(b.GetTracks()):
                if t.GetClass() == "PCB_VIA" and t.GetNetname() == n and xy(t.GetPosition())[1] > 34:
                    b.Delete(t)
            via(n, (16.0, y))
        if n == "PAD_REF":
            continue                                      # short, all on B.Cu: fixroute
        yv = 38.7 + 0.6 * (k % 2)
        via(n, (x, yv))
        track(n, [(x, y), (x, yv)], lay=I2)
        track(n, [(x, yv), (x, 29.9)])
    # water NTC lanes (signal and its own ground return): B.Cu, in the valley between the two cells
    for n, x, xp in (("WATER_NTC", 19.4, 19.51), ("GND", 18.6, 18.49)):
        track(n, [(xp, 93.0), (x, 92.4), (x, 31.0)])
    # battery: contacts -> Q2 -> regulator
    track("CELL_MID", [(13.4, 96.3), (24.6, 96.3)], 1.8)
    track("BATT_IN", [(10.2, 42.9), (6.5, 39.2), (6.5, 30.2), (4.6, 28.3)], 1.0)
    track("GND", [(24.6, 40.6), (31.4, 33.8), (31.4, 29.6)], 1.0)
    via("GND", (31.4, 31.3), (31.4, 30.4), (31.4, 29.5))
    track("VBAT", [(5.55, 26.0), (5.55, 24.4), (4.83, 23.5), (4.65, 21.6), (4.65, 21.0)], 0.8)
    track("VBAT", [(4.65, 21.0), (4.61, 19.6)], 0.3)
    track("VBAT", [(2.19, 19.6), (2.19, 20.8), (2.99, 21.6), (4.65, 21.6)], 0.25)
    track("GND", [(3.65, 26.26), (3.65, 25.2)], 0.3)
    # regulator: inductor, ground, output
    track("LX1", [(4.61, 19.1), (5.6, 19.1), (6.2, 19.67), (7.6, 19.67)], 0.3)
    track("LX2", [(4.61, 18.1), (5.6, 18.1), (6.2, 17.53), (7.6, 17.53)], 0.3)
    track("GND", [(4.61, 18.6), (2.19, 18.6)], 0.3)
    track("GND", [(2.19, 19.1), (3.4, 19.1)], 0.25)
    track("GND", [(2.19, 18.1), (3.4, 18.1)], 0.25)
    via("GND", (3.4, 18.0), (3.4, 19.2), (8.0, 21.6), (8.0, 22.6), (8.0, 15.6), (8.0, 14.6), (8.0, 13.4), (8.0, 23.4), (3.65, 25.0))
    for y in (21.6, 23.4, 15.6, 13.4):
        track("GND", [(6.5, y), (8.0, y)], 0.5)
    track("CFG3", [(2.19, 17.6), (1.75, 17.16), (1.75, 16.41)], 0.2)
    track("+3V3", [(4.61, 17.6), (4.61, 16.6)], 0.3)
    track("+3V3", [(4.65, 16.4), (4.65, 11.4)], 0.8)
    via("+3V3", (4.65, 12.0), (4.65, 11.2), (27.4, 7.0), (27.4, 7.8))
    track("+3V3", [(4.65, 12.0), (4.65, 11.2), (9.45, 6.4), (26.8, 6.4), (27.4, 7.0), (27.4, 7.8)], 0.8, I2)
    track("+3V3", [(27.4, 7.8), (26.7, 8.5), (26.3, 8.65)], 0.4)
    track("+3V3", [(27.4, 7.0), (27.4, 7.8), (27.8, 8.2), (31.6, 8.2), (34.0, 10.6)], 0.6)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    b.Save(B.PCB)
    print("v2 AAA board: rev C copper removed, lanes on In2, power section drawn")


if __name__ == "__main__":
    main()
