#!/usr/bin/env python3
"""Run the shared rev C tools (hardware/tools/) on the v2 AAA project.

    board.py schematic     generate the schematic, check its netlist, run KiCad's ERC
    board.py TOOL [args]   run hardware/tools/TOOL.py with its board, schematic map and output folder pointed here
"""
import importlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
V2 = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(V2, "..", "tools"))
sys.path.insert(0, HERE)
import gen_schematic  # noqa: E402  loaded first: the shared tools put their own folder first and would find rev C's
assert os.path.dirname(os.path.abspath(gen_schematic.__file__)) == HERE
PCB = os.path.join(V2, "kicad", "brim_aaa.kicad_pcb")
os.makedirs(os.path.join(V2, "kicad", "route"), exist_ok=True)


def tool(name, *args):
    sys.argv = [name] + list(args)
    m = importlib.import_module(name)
    for k, v in {"PCB": PCB, "RPT": os.path.join(V2, "kicad", "route", "drc.rpt")}.items():
        if hasattr(m, k):
            setattr(m, k, v)
    if name == "jlc_outputs":
        m.NOT_PLACED += ("BT",)                # battery contacts are soldered by hand
    return m


def main():
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "schematic":
        g = gen_schematic
        g.main()
        rpt = os.path.join(V2, "kicad", "route", "erc.rpt")
        subprocess.run(["kicad-cli", "sch", "erc", "-o", rpt, g.OUT], capture_output=True)
        if os.path.exists(rpt):
            print(open(rpt).read()[-3000:])
        try:
            importlib.import_module("verify_netlist")
        except SystemExit as e:
            sys.exit(e.code)
    else:
        tool(cmd, *args).main()


if __name__ == "__main__":
    main()
