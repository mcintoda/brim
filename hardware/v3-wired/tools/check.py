#!/usr/bin/env python3
"""Every check on one v3 board: KiCad's design rules, schematic file against board both ways, acute joints, copper notches.
    check.py probe|box     exit 1 if anything needs a look"""
import collections
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

import sch

name = "brim_" + sys.argv[1]; path = os.path.join(sch.V3, "kicad", name + ".kicad_pcb"); bad = 0
b = pcbnew.LoadBoard(path); rpt = tempfile.mktemp(); pcbnew.WriteDRCReport(b, rpt, pcbnew.EDA_UNITS_MILLIMETRES, True)
items = re.findall(r"^\[(\w+)\]: (.*)\n.*\n((?:    @.*\n?)*)", open(rpt).read(), re.M)
print("design rules:", dict(collections.Counter(k for k, _, _ in items)))
for k, m, w in items:
    if k not in ("lib_footprint_issues", "lib_footprint_mismatch"):
        bad += not k.startswith("silk"); print("  ", k, "|", m[-45:], "|", " / ".join(x.strip().replace(" mm", "") for x in w.strip().split("\n")))
net = sch.netlist(os.path.join(sch.V3, "kicad", name + ".kicad_sch"))
pads = {(f.GetReference(), p.GetNumber()): p.GetNetname() for f in b.GetFootprints() for p in f.Pads() if p.GetNumber()}
ok = {("U3", "7"): "GND"}                                 # thermal pad, no pin on KiCad's symbol
diff = [(k, v, pads.get(k)) for k, v in net.items() if not v.startswith("unconnected-") and pads.get(k) != v] + \
       [(k, None, v) for k, v in pads.items() if v and (k not in net or net[k].startswith("unconnected-")) and ok.get(k) != v]
print(f"netlist: {len(net)} schematic pins, {len(pads)} pads, differences:", diff or "none"); bad += len(diff)
refs = {k[0] for k in net}; miss = refs - {f.GetReference() for f in b.GetFootprints()}
print("parts missing on the board:", miss or "none"); bad += len(miss)
for cmd in (["../../v2-aaa/tools/angles.py", path], ["../../tools/acid_traps.py", path, "--list"]):
    r = subprocess.run([sys.executable] + cmd, capture_output=True, text=True, cwd=os.path.dirname(os.path.abspath(__file__)))
    print(os.path.basename(cmd[0]) + ":", (r.stdout + r.stderr)[-1500:].strip()); bad += bool(r.returncode)
sys.exit(bool(bad))
