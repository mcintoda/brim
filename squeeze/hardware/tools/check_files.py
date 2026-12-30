#!/usr/bin/env python3
"""Do the files we order from come from today's design? Makes them again in a temporary folder and compares; changes nothing.

    /usr/bin/python3 squeeze/hardware/tools/check_files.py board     gerbers, drill files, BOM, placement (needs KiCad's Python)
    python3 squeeze/hardware/tools/check_files.py case               every printed part and the stand (needs CadQuery)

Exit code 1 if anything differs or is missing.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

HW = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
bad = 0


def say(good, name, note=""):
    global bad
    bad += not good
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + note if note else ''}")


def plain(b):
    """A gerber or drill file without its dates."""
    t = b.decode("latin-1")
    t = re.sub(r"(?m)^; DRILL file .* date .*$", "", t)
    return re.sub(r"(?m)^(.*)\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d\S*", r"\1", t)


def zipped(path):
    with zipfile.ZipFile(path) as z:
        return {n: plain(z.read(n)) for n in z.namelist()}


def board(hw):
    subprocess.run([sys.executable, os.path.join(hw, "tools", "jlc_outputs.py")], check=True, capture_output=True)
    for n in ("bom_jlc.csv", "cpl_jlc.csv", "hand_parts.csv"):
        a, b = (open(os.path.join(d, "fab", n)).read() for d in (HW, hw))
        say(a == b and a.count("\n") > 1, n, f"{a.count(chr(10)) - 1} lines")
    old, new = (zipped(os.path.join(d, "fab", "squeeze-gerbers.zip")) for d in (HW, hw))
    for n in sorted(old.keys() | new.keys()):
        say(n in old and old.get(n) == new.get(n), f"zip: {n}")
    a, b = (open(os.path.join(d, "kicad", "squeeze.kicad_pcb")).read() for d in (HW, hw))
    say(a == b, "the board's part values match parts.py")


def case(hw):
    import numpy as np
    import trimesh
    from scipy.spatial import cKDTree
    names = sorted(n for n in os.listdir(os.path.join(HW, "mech", "out")) if n.endswith(".stl"))
    shutil.rmtree(os.path.join(hw, "mech", "out"))
    jobs = [subprocess.Popen([sys.executable, "-c", code], cwd=os.path.join(hw, "mech"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for code in (
        "import runpy; runpy.run_path('squeeze_unit.py', run_name='__main__')",
        "import os, squeeze_unit as U, stand; os.makedirs(U.OUT, exist_ok=True); U.write_stl(stand.stand(), 'stand', 0.02, 0.1)")]
    if any(j.wait() for j in jobs):
        sys.exit("FAIL  the case could not be made again")
    fresh = {n for n in os.listdir(os.path.join(hw, "mech", "out")) if n.endswith(".stl")}
    for n in sorted(fresh | set(names)):
        if n not in fresh or n not in names:
            say(False, n, "not made by the design" if n not in fresh else "missing from out/")
            continue
        a, b = (trimesh.load(os.path.join(d, "mech", "out", n)) for d in (HW, hw))
        off = max(cKDTree(p.vertices).query(q.vertices)[0].max() for p, q in ((a, b), (b, a)))     # the corner furthest from any in the other file
        dv = abs(a.volume - b.volume)
        say(off < 0.02 and dv < 0.5 and np.isfinite(off), n, f"{a.volume:.0f} mm3, largest difference {off:.3f} mm")


if __name__ == "__main__":
    if sys.argv[1:] not in (["board"], ["case"]):
        sys.exit(__doc__)
    with tempfile.TemporaryDirectory() as tmp:
        hw = os.path.join(tmp, "hardware")
        shutil.copytree(HW, hw, ignore=shutil.ignore_patterns("__pycache__", "logs"))
        (board if sys.argv[1] == "board" else case)(hw)
    print(f"{sys.argv[1]} files:", f"FAIL, {bad} not from this design" if bad else "all from this design")
    sys.exit(bad > 0)
