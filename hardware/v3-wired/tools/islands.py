#!/usr/bin/env python3
"""Filled ground areas on a board that no via, pad or plated hole ties to the rest.   islands.py BOARD [layers...]"""
import sys

from pcb import *  # noqa: F401,F403


def islands(b, net="GND"):
    out = []
    v = [Point(*xy(t.GetPosition())) for t in b.GetTracks() if t.GetClass() == "PCB_VIA" and t.GetNetname() == net]
    v += [Point(*xy(p.GetPosition())) for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == net and p.GetDrillSize().x]
    for z in b.Zones():
        if z.GetNetname() == net and not z.GetIsRuleArea():
            for g in getattr(poly_of(z.GetFilledPolysList(z.GetLayer())), "geoms", None) or [poly_of(z.GetFilledPolysList(z.GetLayer()))]:
                if not any(g.contains(q) for q in v):
                    out.append((b.GetLayerName(z.GetLayer()), z.GetLayer(), g))
    return out


if __name__ == "__main__":
    for n, _, g in islands(pcbnew.LoadBoard(sys.argv[1])):
        print(n, [round(q, 1) for q in g.bounds], f"{g.area:.1f} mm2")
