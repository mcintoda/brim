#!/usr/bin/env python3
"""KiCad design rule check of the v2 AAA board: counts, then the errors that matter.   drc.py [max errors listed]"""
import collections
import os
import re
import sys

import pcbnew

V2 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RPT = os.path.join(V2, "kicad", "route", "drc.rpt")
QUIET = {"lib_footprint_issues", "lib_footprint_mismatch", "silk_over_copper", "silk_overlap", "silk_edge_clearance"}
os.makedirs(os.path.dirname(RPT), exist_ok=True)
b = pcbnew.LoadBoard(sys.argv[2] if len(sys.argv) > 2 else os.path.join(V2, "kicad", "brim_aaa.kicad_pcb"))
pcbnew.WriteDRCReport(b, RPT, pcbnew.EDA_UNITS_MILLIMETRES, True)
t = open(RPT).read()
items = re.findall(r"^\[(\w+)\]: (.*)\n.*\n((?:    @.*\n?)*)", t, re.M)
print(dict(collections.Counter(k for k, _, _ in items)))
for k, m, w in [i for i in items if i[0] not in QUIET][:int(sys.argv[1]) if len(sys.argv) > 1 else 20]:
    print(k, "|", m[-40:], "|", " / ".join(x.strip() for x in w.strip().split("\n")))
