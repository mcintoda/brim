#!/usr/bin/env python3
"""What the FDC1004 should read on the potted v3 probe, from the board file: hardware/tools/electrode_sim3d.py's field model with
potting, water all round the probe (front, back, sides), and the water as its own conductor instead of assumed circuit ground.

    probe_sim.py CASE      dry | <water height above PAD1's bottom edge, mm>[-noground]     adds to out/probe_sim.json
    probe_sim.py report

Water states: "grounded" = tied hard to circuit ground; "isolated" = only the probe's own copper ties it (worst case; the cable
in the water and the box add more). -noground leaves out E9 and the In1 ground behind it."""
import fcntl
import json
import os
import sys

import numpy as np

import sch
import electrode_sim3d as S

OUT = os.path.join(sch.V3, "out", "probe_sim.json"); H = 0.5
S.PCB = os.path.join(sch.V3, "kicad", "brim_probe.kicad_pcb"); S.BOARD = (100.0, 138.0, 50.0, 125.8); Y1 = 125.0      # PAD1's bottom edge
S.COND = {"SHIELD": ["SHIELD"], "PAD1": ["PAD1"], "PAD5": ["PAD5"], "PAD6": ["PAD6"], "REF": ["PAD_REF"], "WATER": []}
S.NAMES = list(S.COND); S.NET2C = {n: i + 1 for i, c in enumerate(S.NAMES) for n in S.COND[c]}
PADS = ("PAD1", "PAD5", "PAD6", "REF"); RIB, WALL, ER_CASE, POT, ER_POT, BACK, SIDE = 0.3, 1.2, 2.9, 5.0, 3.5, 1.5, 1.9
FRONT = RIB + WALL      # potting under the board's front, then the case wall


def solve(level, ground=True):
    g = S.load_board()
    if not ground:
        g["rects"] = [r for r in g["rects"] if r[6] != "E9"]
        g["polys"] = [p for p in g["polys"] if not (p[0] == "In1.Cu" and p[2] == "GND" and min(q[1] for q in p[1]) > 85)]
    c = S.Case(g, h=H, wall=(FRONT, ER_CASE), boundary="open").build(); x, y, z = c.x, c.y, c.z
    x0, x1, y0, y1 = S.BOARD; zb = -0.89 - POT - BACK
    xc, yc, zc = (x[1:] + x[:-1]) / 2, (y[1:] + y[:-1]) / 2, (z[1:] + z[:-1]) / 2
    inn = (xc[:, None] > x0 - SIDE) & (xc[:, None] < x1 + SIDE) & (yc[None] > y0 - SIDE) & (yc[None] < y1 + SIDE)
    brd = (xc[:, None] > x0) & (xc[:, None] < x1) & (yc[None] > y0) & (yc[None] < y1)
    for k, q in enumerate(zc):
        if zb < q < FRONT:
            case = q > RIB or q < -0.89 - POT
            c.E[:, :, k] = np.where(inn, np.where(brd, c.E[:, :, k] if -0.89 < q < 0 else (ER_CASE if case else ER_POT), ER_CASE), 1.0)
        elif q > FRONT:
            c.E[:, :, k] = 1.0
    if level is not None:
        X, Y, Z = np.meshgrid(x, y, z, indexing="ij")
        body = (X > x0 - SIDE - 1e-6) & (X < x1 + SIDE + 1e-6) & (Y < y1 + SIDE + 1e-6) & (Z > zb) & (Z < FRONT - 1e-6)
        c.cid[(Y >= Y1 - level) & ~body] = S.NAMES.index("WATER") + 1
    C = c.maxwell()
    if level is None:                                     # no water nodes: keep the matrix solvable
        C[-1, -1] = 1.0
    return C


def read(C, pad, water, others=0.0):
    n = len(S.NAMES); V = np.zeros(n); V[S.NAMES.index("SHIELD")] = 1.0
    for p in PADS:
        V[S.NAMES.index(p)] = 1.0 if p == pad else others
    V[-1] = 0.0 if water == "grounded" else -(C[-1, :-1] @ V[:-1]) / C[-1, -1]
    return float(C[S.NAMES.index(pad)] @ V)


def report():
    M = {k: np.array(v) for k, v in json.load(open(OUT)).items()}
    C = M["dry"]; print("dry readings [pF]:", {p: round(read(C, p, "grounded"), 2) for p in PADS}, "| shield to ground and grounded pads:",
                        f"{C[0, 0]:.0f} pF dry, {max(m[0, 0] for m in M.values()):.0f} pF at worst (FDC1004 drives 400)")
    for tag, name in (("", "with the water ground E9"), ("-noground", "without it")):
        d = M["dry" + tag]; print(f"\nchange from dry [pF], {name}:   " + "   ".join(f"{p:>6s}" for p in PADS) + "   (water isolated / grounded)")
        for k in sorted((k for k in M if k != "dry" + tag and k.endswith("noground") == bool(tag) and not k.startswith("dry")), key=lambda k: float(k.split("-")[0])):
            print(f"  water at {k.split('-')[0]:>5s} mm   " + "   ".join(f"{read(M[k], p, 'isolated') - read(d, p, 'grounded'):5.2f}/{read(M[k], p, 'grounded') - read(d, p, 'grounded'):5.2f}" for p in PADS)
                  + f"   water-to-circuit {M[k][-1, -1]:.0f} pF")


if __name__ == "__main__":
    a = sys.argv[1]
    if a == "report":
        report()
    else:
        lv = a.split("-")[0]; C = solve(None if lv == "dry" else float(lv), "noground" not in a)
        with open(OUT + ".lock", "w") as l:
            fcntl.flock(l, fcntl.LOCK_EX); d = json.load(open(OUT)) if os.path.exists(OUT) else {}
            d[a] = C.round(4).tolist(); json.dump(d, open(OUT, "w"))
