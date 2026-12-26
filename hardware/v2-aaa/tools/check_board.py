#!/usr/bin/env python3
"""Independent check: every pad net on the board against the netlist KiCad exports from the schematic FILE, both ways,
plus power track widths and what lies on the back copper under the cells."""
import collections
import os
import subprocess
import sys
import tempfile

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__)); V2 = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(V2, "..", "tools"))
from sexp import find, parse  # noqa: E402

out = tempfile.mktemp()
subprocess.run(["kicad-cli", "sch", "export", "netlist", "-o", out, os.path.join(V2, "kicad", "brim_aaa.kicad_sch")], check=True, capture_output=True)
sch = {}
for n in find(find(parse(open(out).read()), "nets")[0], "net"):
    nodes = [(find(x, "ref")[0][1], find(x, "pin")[0][1]) for x in find(n, "node")]
    for k in nodes:
        sch[k] = nodes and frozenset(nodes)
b = pcbnew.LoadBoard(os.path.join(V2, "kicad", "brim_aaa.kicad_pcb"))
groups = collections.defaultdict(set)
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNumber():
            groups[p.GetNetname() or f"NC {f.GetReference()}.{p.GetNumber()}"].add((f.GetReference(), p.GetNumber()))
for g in groups.values():
    g.discard(("U3", "7"))                     # TMP117 thermal pad: grounded on the board, no pin on KiCad's symbol (as on v1)
pcb = {k: frozenset(v) for v in groups.values() for k in v}
bad = [(k, "board only") for k in pcb if k not in sch and len(pcb[k]) > 1] + [(k, "schematic only") for k in sch if k not in pcb] + \
      [(k, "net differs", sorted(sch[k] ^ pcb[k])[:6]) for k in sch if k in pcb and sch[k] != pcb[k]]
print(f"{len(sch)} schematic pins, {len(pcb)} board pads, differences: {bad or 'none'}")
w = collections.defaultdict(lambda: collections.Counter())
for t in b.GetTracks():
    if t.GetClass() != "PCB_VIA":
        w[t.GetNetname()][round(t.GetWidth() / 1e6, 2)] += round(t.GetLength() / 1e6, 1)
for n in ("BATT_IN", "CELL_MID", "VBAT", "LX1", "LX2", "+3V3"):
    print(n, {k: round(v, 1) for k, v in sorted(w[n].items(), reverse=True)})
near = [(t.GetNetname(), round(t.GetPosition().x / 1e6 - 100, 1), round(t.GetPosition().y / 1e6 - 50, 1)) for t in b.GetTracks()
        if t.IsOnLayer(pcbnew.B_Cu) for q in ([t.GetPosition()] if t.GetClass() == "PCB_VIA" else [t.GetStart(), t.GetEnd()])
        if 46.0 < q.y / 1e6 - 50 < 91.5 and min(abs(q.x / 1e6 - 113.4), abs(q.x / 1e6 - 124.6)) < 3]
print("back copper within 3 mm of the lines where the cells touch:", near or "none")
bad += near
sys.exit(1 if bad else 0)
