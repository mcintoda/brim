#!/usr/bin/env python3
"""Can it be printed, screwed together and sealed? What an interference check cannot see (loose bodies, parts that
touch nothing, screws that do not reach). Reads the exported files in out/, exits 1 on any failure.

    python3 squeeze/hardware/mech/squeeze_unit.py && python3 squeeze/hardware/mech/check_build.py
"""
import contextlib
import io
import math
import multiprocessing
import os
import sys

import cadquery as cq
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.gp import gp_Pnt
from OCP.TopAbs import TopAbs_State

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import squeeze_unit as U  # noqa: E402

def check(name, ok, detail=""):
    print(f"{'PASS' if ok else 'FAIL'}  {name:58s} {detail}")


def vol(a, b):
    try:
        return a.intersect(b).val().Volume()
    except Exception:
        return 0.0


def load(n):
    return cq.importers.importStep(os.path.join(U.OUT, n + ".step"))


_CLS = {}


def solid(w, x, y, z):
    """Is the point inside the part? One classifier per part (building it is the slow step)."""
    if id(w) not in _CLS:
        _CLS[id(w)] = (w, BRepClass3d_SolidClassifier(w.val().wrapped))
    c = _CLS[id(w)][1]
    c.Perform(gp_Pnt(x, y, z), 1e-4)
    return c.State() == TopAbs_State.TopAbs_IN


NAMES = ("base", "chassis", "guard_a", "guard_b", "plate_pos", "plate_neg", "cam", "skin", "mold_half_a", "mold_half_b", "mold_core")
P = {n: load(n) for n in NAMES}
E = U.electronics()
E["servo"], E["horn"], E["screws"] = U.servo_body(), U.horn(), U.screws()



def group_0():
    for n in NAMES:
        k = P[n].solids().size()
        check(f"{n} is one piece", k == 1, f"{k} solid(s)")

    # chassis stands on the base
    d = P["base"].val().distance(P["chassis"].val())
    ring = U.slab(U.BASE_TOP - 0.02, U.BASE_TOP + 0.02)
    low = P["chassis"].translate((0, 0, -0.02))
    contact = vol(low, P["base"]) / 0.02
    span = [solid(low, x, y, U.BASE_TOP - 0.01) and solid(P["base"], x, y, U.BASE_TOP - 0.01)
            for x, y in ((0, 18.2), (0, -18.2), (23.2, 0), (-23.2, 0))]
    check("chassis stands on the base rim, all 4 sides", d < 0.01 and all(span), f"gap {d:.2f} mm, contact {contact:.0f} mm^2")

    # screws: reach, pilot, head recess, seal
    tip = U.SEAL_SEAT - U.SEAL_H + U.SCREW_L
    for x, y in U.SCREWS:
        bite = [z / 10 for z in range(90, 200) if solid(P["chassis"], x + 1.3, y, z / 10)
                and not solid(P["chassis"], x, y, z / 10) and z / 10 <= tip]
        check(f"screw at x = {x}: thread in the chassis >= 3.5 mm", len(bite) / 10 >= 3.5, f"{len(bite) / 10:.1f} mm")
        check(f"screw at x = {x}: pilot deeper than the tip", U.PILOT_TOP > tip + 0.5, f"tip {tip:.2f}, pilot {U.PILOT_TOP}")
        seat = all(solid(P["base"], x + dx, y + dy, U.SEAL_SEAT + 0.1) for dx, dy in ((1.7, 0), (-1.7, 0), (0, 1.7), (0, -1.7)))
        check(f"screw at x = {x}: O-ring seat all round", seat)
    check("screw heads below the flat bottom", U.SEAL_SEAT - U.SEAL_H - U.SCREW_HEAD_H > 0.2,
          f"{U.SEAL_SEAT - U.SEAL_H - U.SCREW_HEAD_H:.2f} mm")


def group_1():
    # drive: the horn cannot spin in the cam, wherever the epoxy is
    spin = max(vol(U.horn(a), P["cam"]) for a in (20, 40))
    check("horn fits the cam pocket", vol(E["horn"], P["cam"]) < 0.01)
    check("horn is keyed to the cam (turning it hits the pocket)", spin > 1.0, f"{spin:.1f} mm^3 of overlap at 20-40 deg")
    check("cam wall around the pocket >= 0.7 mm at the lobes", solid(P["cam"], 7.0, 0, U.Z_CAM + 3.5) and solid(P["cam"], 0, 4.4, U.Z_CAM + 1))

    # grip force path at rest: plates sit on the housing, not on the cam
    for n in ("plate_pos", "plate_neg"):
        g = P[n].val().distance(P["cam"].val()); h = P[n].val().distance(P["chassis"].val())
        check(f"{n} at rest sits on the housing, clear of the cam", h < 0.02 and 0.05 < g < 0.4, f"housing {h:.2f}, cam {g:.2f} mm")


def group_2():
    # assembly paths (sampled every 2 mm): servo with horn + cam turned a quarter, from +Y; then each plate from outside
    top = E["servo"].union(U.horn(90)).union(P["cam"].rotate((0, 0, 0), (0, 0, 1), 90))
    hit = max(vol(top.translate((0, y, 0)), P["chassis"]) for y in range(2, 44, 3))
    check("servo + horn + cam slide in from the battery side", hit < 0.5, f"worst overlap {hit:.2f} mm^3")


def group_3():
    for n, s in (("plate_pos", 1), ("plate_neg", -1)):
        hit = max(vol(P[n].translate((0, s * y, 0)), P["chassis"].union(P["cam"]).union(P["guard_a"]).union(P["guard_b"])) for y in range(1, 20, 3))
        check(f"{n} slides in from outside", hit < 0.5, f"worst overlap {hit:.2f} mm^3")


def group_4():
    foot = P["chassis"].intersect(U.slab(0, 14))      # only this end comes near the base
    hit = max(vol(foot.translate((0, 0, z)), P["base"]) for z in (1, 4, 8))
    check("chassis lowers onto the base", hit < 0.5, f"worst overlap {hit:.2f} mm^3")

    # antenna: a flat enough strip on the +X column
    x0, w = U.ANT
    zs = [U.Z_ANT[0] + 0.3 + i * x0 / 12 for i in range(13)]
    face = []
    col = P["chassis"].intersect(U.box(27, 0, 0, 20, 12, 70))
    for z in zs:
        e = [max([x / 20 for x in range(342, 460, 2) if solid(col, x / 20, y, z)], default=0) for y in (-3.5, 0, 3.5)]
        face.append(e)
    ok = all(min(e) > 17 for e in face) and max(max(e) - min(e) for e in face) < 1.2
    check("antenna 45.2 x 7.2 mm fits the +X column", ok, f"face x {face[-1][1]:.1f}..{max(e[1] for e in face):.1f} mm")


def group_6():
    # wires and air get from the upper space down to the board (no part may close the floor)
    z = U.Z_FLOOR[1] - 0.5
    pts = [(x, y) for x in range(-20, 21) for y in range(-15, 16)
           if (x / 21) ** 2 + (y / 16) ** 2 < 1 and not solid(P["chassis"], x, y, z)
           and not any(solid(P["chassis"], x, y, zz) for zz in (9.8, 10.2, 11.8, 13.0))]
    check("chassis floor: open for wires and air, >= 90 mm^2", len(pts) >= 90, f"{len(pts)} mm^2")
    b = E["battery"].val().BoundingBox()
    free = [p for p in pts if p[1] < b.ymin or p[0] > b.xmax]
    check("the openings are not under the battery", len(free) >= 90, f"{len(free)} mm^2")
    s = E["servo"].val().BoundingBox()
    cable = U.box(s.xmax + 2.5, 0, U.Z_SERVO + 0.5, 4.6, 4.0, 4.5)
    check("servo cable leaves the cradle at the shaft end", vol(cable, P["chassis"]) < 0.01, "4 x 4.5 mm free")
    check("servo with its cable slides in", max(vol(cable.translate((0, y, 0)), P["chassis"]) for y in range(0, 20, 2)) < 0.01)
    check("battery 32.5 x 31 x 5.3 mm: clear of the chassis and the plate",
          vol(E["battery"], P["chassis"]) < 0.01 and E["battery"].val().distance(P["plate_pos"].val()) > 0.25,
          f"plate {E['battery'].val().distance(P['plate_pos'].val()):.2f} mm")


def group_7():
    # a grip pushes below the housing: the plate tips inwards until its foot meets the chassis post
    b, c = E["battery"], P["chassis"]
    for n, s in (("plate_pos", 1), ("plate_neg", -1)):
        lean = lambda mm: P[n].rotate((0, s * U.HOUSING_Y, U.Z_BOSS + 0.5), (1, s * U.HOUSING_Y, U.Z_BOSS + 0.5),
                                      -s * math.degrees(math.atan(mm / (U.Z_BOSS + 0.5 - U.POST_TOP))))
        check(f"{n} leaning inwards is caught by its post", vol(lean(U.FOOT_GAP - 0.1), c) < 0.05 and vol(lean(U.FOOT_GAP + 0.15), c) > 0.05)
    g = 99.0
    for lift in (0.0, 3.0):                                # 0.4 mm of printing error on top of the gap; plates in, then out
        w = U.plate(1, lift).rotate((0, U.HOUSING_Y + lift, U.Z_BOSS + 0.5), (1, U.HOUSING_Y + lift, U.Z_BOSS + 0.5),
                                    -math.degrees(math.atan((U.FOOT_GAP + 0.4 + lift) / (U.Z_BOSS + 0.5 - U.POST_TOP))))
        g = min(g, w.val().distance(b.val()))
    check("leaning plate stays off the battery, 0.4 mm print error", g > 0.15, f"{g:.2f} mm left")
    hit = max(vol(b.translate((x, 0, 0)), c) + vol(b.translate((x, 0, 0)), P["guard_a"]) for x in range(0, 56, 5))
    check("battery slides in from the +X side, guard A fitted", hit < 0.01, f"worst overlap {hit:.2f} mm^3")
    way = U.box(b.val().BoundingBox().xmax, b.val().BoundingBox().ymin, 13, 0.02, 0.02, 14).val().distance(c.val())
    check("battery wires (1.3 mm) pass its corner to the opening", way > 1.4, f"{way:.2f} mm")


def group_8():
    # battery guards: nothing pressed in through the skin reaches the battery before it meets a rigid part
    import numpy as np
    import trimesh
    from scipy.spatial import cKDTree
    mesh = lambda w: trimesh.Trimesh(*[np.array(a) for a in (lambda t: ([q.toTuple() for q in t[0]], t[1]))(w.val().tessellate(0.05, 0.1))])
    rig = trimesh.util.concatenate([mesh(w) for w in (P["chassis"], P["guard_a"], P["guard_b"], P["plate_pos"], P["plate_neg"], P["base"], P["cam"], E["servo"])])
    tree = cKDTree(trimesh.sample.sample_surface(rig, 300000, seed=1)[0])
    q = trimesh.sample.sample_surface(mesh(E["battery"]), 1200, seed=2)[0]
    q = q[q[:, 1] > U.BATT_POS[1] - U.BATT[1] / 2 + 0.1]                      # not the face on the servo
    d = np.random.default_rng(1).normal(size=(len(q), 6, 3)); d /= np.linalg.norm(d, axis=2, keepdims=True)
    lo = np.array(U.BATT_POS) - [U.BATT[0] / 2 - 0.1, U.BATT[1] / 2 - 0.1, -0.1]; hi = lo + np.array(U.BATT) - 0.2
    for rad in (2.0, 4.0, 7.0):                                               # 4 mm rod, child's finger, adult's finger
        t = np.arange(rad, 36, 0.5)
        c = q[:, None, None, :] + d[:, :, None, :] * t[None, None, :, None]
        ok = ~np.any(np.all((c[:, :, 2:] > lo) & (c[:, :, 2:] < hi), axis=3), axis=2)   # straight paths from outside
        near = tree.query(c[ok])[0].min(axis=1)
        check(f"a {2 * rad:.0f} mm round tip can't reach the battery", int((near > rad - 0.1).sum()) == 0,
              f"{int((near > rad - 0.1).sum())} of {int(ok.sum())} paths")
    for n in ("guard_a", "guard_b"):
        g = P[n]
        bad = vol(g, P["chassis"]) + vol(g, E["battery"]) + sum(vol(g.translate((0, y, 2.0)), P["chassis"]) for y in (0, 4, 10))
        check(f"{n}: tongue in its slot, goes in from the back and down", bad < 0.01, f"overlap {bad:.2f} mm^3")
        for gx, gz in U.GUARD_SCREWS:
            x = gx * (1 if n == "guard_b" else -1)
            bite = [y / 10 for y in range(-3, 43) if solid(P["chassis"], x + 1.2, y / 10, gz) and solid(P["chassis"], x - 1.2, y / 10, gz) and not solid(P["chassis"], x, y / 10, gz)]
            check(f"{n}: M2 x 6 at z = {gz} bites the column >= 3.5 mm", len(bite) / 10 >= 3.5, f"{len(bite) / 10:.1f} mm")
    plug = U.box(3.0, -9.75, 20.0, 25.0, 4.5, 8.0)
    hit = sum(vol(plug, w) for w in (P["chassis"], P["plate_neg"], P["guard_a"], P["guard_b"], E["servo"]))
    check("battery connector 25 x 8 x 4.5 mm fits in front of the servo", hit < 0.01, f"overlap {hit:.2f} mm^3")


def group_5():
    # mold: the core is located, and the wall it leaves is even
    core, ha, hb = P["mold_core"], P["mold_half_a"], P["mold_half_b"]
    halves = ha.union(hb)
    check("mold closes without overlap", vol(core, halves) < 0.5, f"{vol(core, halves):.2f} mm^3")
    sh = min(vol(core.translate(v), halves) for v in ((0.4, 0, 0), (-0.4, 0, 0), (0, 0.4, 0), (0, -0.4, 0)))
    check("mold core cannot shift sideways", sh > 0.5, f"0.4 mm shift overlaps the pins by {sh:.1f} mm^3")
    sk = vol(P["skin"], core.union(halves))
    check("skin fills the gap left by the mold", sk < 1.0, f"overlap {sk:.2f} mm^3")


def run(k):
    """One group in its own process: its printed lines."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        globals()[f"group_{k}"]()
    return (buf.getvalue(),)


if __name__ == "__main__":
    with multiprocessing.get_context("spawn").Pool(min(4, os.cpu_count() or 1)) as pool:
        res = pool.map(run, range(9), chunksize=1)
    print("".join(r[0] for r in res), end="")
    n = sum(line.startswith("FAIL") for r in res for line in r[0].splitlines())
    print(f"\n{n} failure(s)" if n else "\nall build checks pass")
    sys.exit(1 if n else 0)
