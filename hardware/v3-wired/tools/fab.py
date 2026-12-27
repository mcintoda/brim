#!/usr/bin/env python3
"""JLCPCB files for a v3 board (hardware/tools/jlc_outputs.py does the work).   fab.py probe|box  ->  fab/<name>/

Rotations for the FDC1004 and accelerometer are the ones JLC confirmed for the same parts on v1's back, the module's is v1's too.
All others are KiCad's own and unconfirmed: check every part in JLC's placement preview."""
import importlib
import os
import sys

name = sys.argv.pop(1)
import sch  # noqa: E402
importlib.import_module(name + "_sch")
import jlc_outputs as J  # noqa: E402

J.PCB = os.path.join(sch.V3, "kicad", f"brim_{name}.kicad_pcb"); J.OUT = os.path.join(sch.V3, "fab", name); J.DNP = set(); J.VARIANT = name
J.S.PARTS = sch.PARTS
J.NOT_PLACED = ("E", "TP", "J1", "BZ", "BT", "H", "#"); J.ROT_FIX_REF = {"U5": 90, "U7": 90} if name == "probe" else {"U1": 180}
if name == "box":
    J.LAYERS = J.LAYERS.replace("In1.Cu,In2.Cu,", "")
J.main()
os.replace(os.path.join(J.OUT, "bath_monitor-gerbers.zip"), os.path.join(J.OUT, f"brim_{name}-gerbers.zip"))
import shutil  # noqa: E402
shutil.rmtree(os.path.join(J.OUT, "gerbers"))
