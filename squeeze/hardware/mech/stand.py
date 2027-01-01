#!/usr/bin/env python3
"""Desk stand: holds a squeeze upright while a normal straight USB-C cable is plugged in from below.

The pebble's base drops into a shallow cup. The plug hangs through the opening, and the cable leaves through a slot
that runs the whole height at the back, so the cable goes in from the side. Nothing locks: lift the pebble and it comes out.
Printed upright without supports. z = 0 is the table.     python3 stand.py  -> out/stand.step, .stl, docs/img/stand.png
"""
import math
import os
import cadquery as cq
import squeeze_unit as U

SEAT = 42.0          # height of the seat: plug grip and strain relief about 28, then room for the cable to bend
CUP = 8.0            # depth of the cup
PLAY = 0.5           # round the pebble (prints are +-0.2 to 0.3)
WALL = 2.4
FOOT = (42.0, 35.0)  # half length and half width on the table
OPEN = (20.0, 13.0)  # half sizes of the opening in the seat
SLOT_W = 8.0         # cables up to 6 mm thick
PLUG = (6.5, 12.35, 28.0)   # largest USB-C plug grip (x, y) and its assumed length with the strain relief


def loft(secs, ruled=False):
    w, z0 = cq.Workplane("XY"), 0.0
    for z, a, b in secs:
        w = w.workplane(offset=z - z0).ellipse(a, b)
        z0 = z
    return w.loft(ruled=ruled)


def pebble_half(h):
    """Half length and width of the pebble h above its underside."""
    z = U.FOOT_Z + h
    b = U.outside().intersect(U.slab(z - 0.01, z + 0.01)).val().BoundingBox()
    return b.xmax, b.ymax


def outer(f=0.0, top=SEAT + CUP):
    t = pebble_half(CUP)
    a1, b1 = t[0] + PLAY + WALL, t[1] + PLAY + WALL
    return [(z, FOOT[0] + (a1 - FOOT[0]) * k - f, FOOT[1] + (b1 - FOOT[1]) * k - f)
            for z, k in ((0, 0.0), (12, 0.45), (26, 0.82), (SEAT + CUP, 1.0))]


def stand():
    s = loft(outer())
    cup = [(SEAT + h, pebble_half(max(h, 2.0))[0] + PLAY, pebble_half(max(h, 2.0))[1] + PLAY) for h in (0.0, 2.0, 5.0, CUP + 1)]
    s = s.cut(loft(cup, True))
    inner = outer(WALL)
    knee = 21.0
    a = [inner[0][i] + (inner[1][i] - inner[0][i]) for i in (1, 2)]
    k = (knee - 12) / 14
    kn = [inner[1][i] + (inner[2][i] - inner[1][i]) * k for i in (1, 2)]
    s = s.cut(loft([(-1, inner[0][1] + 0.4, inner[0][2] + 0.4), (12, a[0] - 0.4, a[1] - 0.4), (knee, kn[0] - 0.4, kn[1] - 0.4), (SEAT - 1.6, *OPEN), (SEAT + 1, *OPEN)], True))
    return s.cut(U.box(0, 40, -1, SLOT_W, 80, 100).edges("|Z").fillet(1.0))


def main():
    s = stand()
    unit = U.outside().translate((0, 0, SEAT - U.FOOT_Z))
    plug = U.box(0, 0, SEAT - PLUG[2], PLUG[0], PLUG[1], PLUG[2])
    v = s.val(); bb = v.BoundingBox()
    print(f"one solid: {s.solids().size() == 1}, valid: {v.isValid()}, {bb.xlen:.0f} x {bb.ylen:.0f} x {bb.zlen:.0f} mm, {v.Volume() / 1000:.0f} cm^3")
    ov = s.intersect(unit); print(f"overlap with the pebble: {sum(q.Volume() for q in ov.solids().vals()):.2f} mm^3; with the plug: {sum(q.Volume() for q in s.intersect(plug).solids().vals()):.2f} mm^3")
    seat = s.intersect(U.slab(SEAT - 0.05, SEAT - 0.03)).intersect(unit.translate((0, 0, -0.1)))
    print(f"seat under the pebble: {seat.val().Volume() / 0.02:.0f} mm^2")
    # worst flat overhang when printed upright, by the triangles that face down (the seat's underside is a cone)
    vs, tr = v.tessellate(0.1, 0.2); worst = 0.0; flat = 0.0
    for t in tr:
        p, q, r = (vs[i] for i in t); n = (q - p).cross(r - p)
        if n.Length > 1e-9 and min(p.z, q.z, r.z) > 0.1:
            d = math.degrees(math.asin(max(-1, min(1, -n.z / n.Length))))
            if d > 55: flat += n.Length / 2
            worst = max(worst, d)
    print(f"steepest overhang {worst:.0f} deg from vertical; {flat:.1f} mm^2 beyond 55 deg")
    # tipping: 128 g pebble (its middle 33 mm above its underside, estimated) on the printed stand (PLA, solid)
    ms, zs, mu, zu = v.Volume() * 1.24e-3, v.Center().z, 128.0, SEAT + 33
    zc = (ms * zs + mu * zu) / (ms + mu); yc = ms * v.Center().y / (ms + mu)
    print(f"stand {ms:.0f} g; tips at {math.degrees(math.atan((FOOT[1] - abs(yc)) / zc)):.0f} deg; "
          f"sideways push at the top that tips it: {(ms + mu) * 9.81e-3 * (FOOT[1] - abs(yc)) / (SEAT + U.H_CYL + U.H_DOME - U.FOOT_Z):.2f} N")
    cq.exporters.export(s, os.path.join(U.OUT, "stand.step")); cq.exporters.export(s, os.path.join(U.OUT, "stand.stl"), tolerance=0.02, angularTolerance=0.1)
    import trimesh
    tm = trimesh.load(os.path.join(U.OUT, "stand.stl"))
    ok = tm.is_watertight and tm.is_winding_consistent and tm.volume > 0
    print(f"print file: {'closed surface' if ok else 'NOT CLOSED'}, {tm.volume / 1000:.1f} cm^3")
    import numpy as np, pyvista as pv
    pv.OFF_SCREEN = True

    def m(w):
        a, f = w.val().tessellate(0.03, 0.06)
        f = np.array(f); return pv.PolyData(np.array([q.toTuple() for q in a]), np.hstack([np.full((len(f), 1), 3), f]).ravel())
    parts = U.all_parts(); up = (0, 0, SEAT - U.FOOT_Z)
    skin, base = (m(parts[k].translate(up)) for k in ("skin", "base"))
    pl = pv.Plotter(shape=(1, 3), window_size=(2100, 800), border=False); pl.set_background("#dfe5ea", all_renderers=True)
    cable = pv.Spline(np.array([(0, 0, SEAT - 27), (0, 1, SEAT - 31), (0, 9, 3.5), (0, 25, 2.2), (0, 70, 2.2)]), 80).tube(radius=1.8)

    def add(mesh, c): pl.add_mesh(mesh, color=c, smooth_shading=True, split_sharp_edges=True, specular=0.2)
    sm = m(s)
    pl.subplot(0, 0); add(sm, "#e9d8b8"); add(skin, "#3f8fc4"); add(base, "#efece6"); pl.camera_position = [(170, -270, 130), (0, 0, 55), (0, 0, 1)]
    pl.subplot(0, 1); add(sm, "#e9d8b8"); add(cable, "#444444"); add(m(plug), "#666666"); pl.camera_position = [(130, 190, 150), (0, 8, 20), (0, 0, 1)]
    half = U.box(-100, 0, -10, 200, 400, 300)
    pl.subplot(0, 2)
    for w, c in ((s, "#e9d8b8"), (parts["skin"].translate(up), "#3f8fc4"), (parts["base"].translate(up), "#efece6")):
        add(m(w.intersect(half)), c)
    add(m(plug), "#666666"); add(cable, "#444444"); pl.camera_position = [(300, 0, 60), (0, 8, 52), (0, 0, 1)]
    pl.screenshot(os.path.join(U.IMG, "stand.png"))


if __name__ == "__main__":
    main()
