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


NAMES = ("base", "chassis", "bottom", "servo_bar", "plate_pos", "plate_neg", "cam", "skin", "mold_half_a", "mold_half_b", "mold_core")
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
    (x, y), tip = U.FRONT_SCREW, U.SEAL_SEAT - U.SEAL_H + U.FRONT_SCREW_L
    bite = [z / 10 for z in range(85, 125) if all(solid(P["chassis"], x + dx, y, z / 10) for dx in (-1.2, 1.2)) and not solid(P["chassis"], x, y, z / 10)
            and z / 10 <= tip]
    check("front screw: thread in the chassis >= 2.7 mm", len(bite) / 10 >= 2.7 and U.FRONT_PILOT > tip + 0.3, f"{len(bite) / 10:.1f} mm")
    check("front screw: O-ring seat all round", all(solid(P["base"], x + dx, y + dy, U.SEAL_SEAT + 0.1) for dx, dy in ((1.7, 0), (-1.7, 0), (0, 1.7), (0, -1.7))))
    g = min(U.plate(-1, l).val().distance(P["chassis"].intersect(U.box(x, -16.8, 11.9, 5.4, 4.4, 2)).val()) for l in (0.0, 3.0))
    check("front plate passes over the third screw's boss", g > 0.25, f"{g:.2f} mm")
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
    check("servo + horn + cam slide in from +Y", hit < 0.5, f"worst overlap {hit:.2f} mm^3")


def group_3():
    for n, s in (("plate_pos", 1), ("plate_neg", -1)):
        hit = max(vol(P[n].translate((0, s * y, 0)), P["chassis"].union(P["cam"]).union(P["servo_bar"])) for y in range(1, 20, 3))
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
    s = E["servo"].val().BoundingBox()
    cable = U.box(s.xmax + 2.5, 0, U.Z_SERVO + 0.5, 4.6, 4.0, 4.5)
    check("servo cable leaves the cradle at the shaft end", vol(cable, P["chassis"]) < 0.01, "4 x 4.5 mm free")
    check("servo with its cable slides in", max(vol(cable.translate((0, y, 0)), P["chassis"]) for y in range(0, 20, 2)) < 0.01)
    bar = P["servo_bar"]
    check("servo bar: 0.1-0.5 mm off the servo, clear of its cable",
          0.1 < bar.val().distance(E["servo"].val()) < 0.5 and vol(bar, cable) < 0.01, f"{bar.val().distance(E['servo'].val()):.2f} mm")
    x, z = U.BAR_SCREW
    for sx in (-1, 1):
        bite = [y / 10 for y in range(-3, 43) if solid(P["chassis"], sx * x + 1.2, y / 10, z) and solid(P["chassis"], sx * x - 1.2, y / 10, z)
                and not solid(P["chassis"], sx * x, y / 10, z)]
        check(f"servo bar screw at x = {sx * x}: thread >= 3.5 mm", len(bite) / 10 >= 3.5, f"{len(bite) / 10:.1f} mm")
    check("servo bar goes on from +Y", max(vol(bar.translate((0, y, 0)), P["chassis"]) for y in range(0, 16, 3)) < 0.01)


def group_7():
    # a grip pushes below the housing: the plate tips inwards until its foot meets the chassis post
    c, b = P["chassis"], P["servo_bar"]
    for n, s in (("plate_pos", 1), ("plate_neg", -1)):
        lean = lambda mm: P[n].rotate((0, s * U.HOUSING_Y, U.Z_BOSS + 0.5), (1, s * U.HOUSING_Y, U.Z_BOSS + 0.5),
                                      -s * math.degrees(math.atan(mm / (U.Z_BOSS + 0.5 - U.POST_TOP))))
        check(f"{n} leaning inwards is caught by its post", vol(lean(U.FOOT_GAP - 0.1), c) < 0.05 and vol(lean(U.FOOT_GAP + 0.15), c) > 0.05)
    g = 99.0
    for lift in (0.0, 3.0):                                # 0.4 mm of printing error on top of the gap; plates in, then out
        w = U.plate(1, lift).rotate((0, U.HOUSING_Y + lift, U.Z_BOSS + 0.5), (1, U.HOUSING_Y + lift, U.Z_BOSS + 0.5),
                                    -math.degrees(math.atan((U.FOOT_GAP + 0.4 + lift) / (U.Z_BOSS + 0.5 - U.POST_TOP))))
        g = min(g, w.val().distance(b.val()))
    check("leaning plate stays off the servo bar, 0.4 mm print error", g > 0.15, f"{g:.2f} mm left")


def group_8():
    # USB-C socket board, upright: screwed to the bottom plate's bracket, mouth at the bottom
    base, plate, sock = P["base"], P["bottom"], E["socket"]
    s = U.SOCK
    check("socket board clear of the base and the bottom plate", vol(sock, base) < 0.01 and vol(sock, plate) < 0.01,
          f"{vol(sock, base):.2f}, {vol(sock, plate):.2f} mm^3")
    check("socket board goes onto its bracket from the front", max(vol(sock.translate((0, -d, 0)), plate) for d in (0.5, 1.5, 3, 6)) < 0.01)
    unit = plate.union(sock)
    check("bottom plate and socket go in from below, 0.1 mm or more off the table", max(vol(unit.translate((0, 0, -z)), base) for z in (0, 1, 3, 6, 10)) < 0.01
          and plate.val().BoundingBox().zmin > U.FOOT_Z + 0.1, f"overlap {vol(plate, base):.2f} mm^3")
    a = vol(sock.translate((0, 0, 0.4)), base) / (0.4 - (0 - U.SOCK_Z - s["l"]))
    check("plug pushed in: the board ends on the base's floor", a > 15, f"over {a:.0f} mm^2")
    a = vol(sock.translate((0, 0, -0.3)), plate) / 0.3
    check("plug pulled out: the board sits on the plate, beside its screws", a > 4, f"over {a:.0f} mm^2")
    a = vol(sock.translate((0, 0.15, 0)), plate) / 0.1
    check("board lies flat against the bracket", a > 40, f"{a:.0f} mm^2")
    grip = U.box(0, 0, U.SOCK_Z - 20, 12.35, 6.5, 20).edges("|Z").fillet(3.0)
    g = min(grip.val().distance(base.val()), grip.val().distance(plate.val()))
    check("largest USB-C plug grip reaches the socket's mouth", vol(grip, base) + vol(grip, plate) < 0.01 and g > 0.3,
          f"{g:.2f} mm round it, mouth {U.SOCK_Z - U.FOOT_Z:.1f} mm deep")
    zh, ye = U.SOCK_Z + s["hole"][1], U.SOCK_BACK - s["t"] + U.SOCK_SCREW_L
    for sx in (-1, 1):
        x = sx * s["hole"][0]
        bite = [y / 10 for y in range(33, 90) if all(solid(plate, x + d, y / 10, zh) for d in (-1.2, 1.2)) and not solid(plate, x, y / 10, zh) and y / 10 <= ye]
        check(f"socket screw at x = {x}: M2 x 6 bites >= 3.5 mm", len(bite) / 10 >= 3.5 and U.SOCK_BACK + U.SOCK_PILOT > ye + 0.2, f"{len(bite) / 10:.1f} mm")
        tool = cq.Workplane("XZ").center(x, zh).circle(2.0).extrude(40).translate((0, U.SOCK_BACK - s["t"], 0))
        check(f"socket screw at x = {x}: head and screwdriver get there", vol(tool, plate) + vol(tool, sock) < 0.01, f"{vol(tool, plate):.2f}, {vol(tool, sock):.2f} mm^3")
    tip = U.PLATE_B[0] + U.HEAD_SEAT + U.FOOT_SCREW_L
    for x, y in U.FOOT_SCREWS:
        bite = [z / 10 for z in range(-150, 0) if all(solid(base, x + d, y, z / 10) for d in (-1.2, 1.2)) and not solid(base, x, y, z / 10) and z / 10 <= tip]
        check(f"bottom screw at ({x}, {y}): M2 x 6 bites >= 3 mm", len(bite) / 10 >= 3.0 and tip < U.FOOT_PILOT - 0.2, f"{len(bite) / 10:.1f} mm")
        check(f"bottom screw at ({x}, {y}): hole ends below the floor", all(solid(base, x, y, z) for z in (U.FOOT_PILOT + 0.2, -1.0, 0.5, 1.1)))
    # slot: open right through, closed all round over the seal length
    x0, y0, w, d, z0 = U.WIRE_SLOT
    zs = [z0 + 0.05 + 0.1 * i for i in range(int((U.BASE_FLOOR - z0) * 10))]
    xs = [x0 + k for k in (-3.0, -1.5, 0, 1.5, 3.0)]
    check("wire slot 7 x 2.2 mm open from the foot to the board", all(not solid(base, x, y0, z) for x in xs for z in zs))
    ring = [(x, y0 + s_ * (d / 2 + 0.5)) for x in xs for s_ in (-1, 1)] + [(x0 + s_ * (w / 2 + 0.5), y0) for s_ in (-1, 1)]
    seal = sum(all(solid(base, x, y, z) for x, y in ring) for z in zs) / 10
    check("wire slot walled all round for >= 4 mm (silicone plug)", seal >= 4.0, f"{seal:.1f} mm")
    # nothing else opens the sealed air into the foot: the floor is whole apart from the slot and the three sealed screws
    leaks = [(x, y) for x in range(-21, 22) for y in range(-16, 17) if (x / 21.5) ** 2 + (y / 16.5) ** 2 < 1
             and abs(x - x0) > w / 2 + 0.3 or abs(y - y0) > d / 2 + 0.3 and (x / 21.5) ** 2 + (y / 16.5) ** 2 < 1]
    leaks = [(x, y) for x, y in leaks if min(math.hypot(x - a, y - b) for a, b in U.SCREWS + [U.FRONT_SCREW]) > 2.6 and not solid(base, x, y, 0.8)]
    check("floor closed everywhere else", not leaks, f"{leaks[:3] if leaks else ''}")
    # room for the board, its solder and the wires
    for i, (x, y) in enumerate(U.USB_PADS):
        joint = cq.Workplane("XY").center(x, y).circle(1.2).extrude(2 * U.SOLDER + U.PCB_T).translate((0, 0, U.Z_PCB - U.SOLDER))
        g = min(joint.val().distance(P[n].val()) for n in ("base", "chassis"))
        check(f"USB wire joint {i + 1} clear of the case", g > 0.3, f"{g:.2f} mm")
    lead = max(vol(E["wires"], P[n]) for n in ("base", "chassis", "bottom"))
    check("wires reach their pads clear of the case", lead < 0.01, f"overlap {lead:.2f} mm^3")
    board = E["pcb"]
    under = [vol(board.translate((0, 0, -0.1)).intersect(cq.Workplane(o)), base) / 0.1 for o in
             (U.box(sx * 30, sy * 30, 0, 60, 60, 20).val() for sx in (-1, 1) for sy in (-1, 1))]
    check("board rests on all four ledges", vol(board, base) < 0.01 and min(under) > 2.0, f"{min(under):.1f} mm^2 each or more")
    check("board drops in from above", max(vol(board.translate((0, 0, z)), base) for z in (0.5, 1.5, 3, 5)) < 0.01)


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
