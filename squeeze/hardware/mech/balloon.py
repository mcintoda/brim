#!/usr/bin/env python3
"""The balloon version's soft parts as solids (docs/balloon_skin.md): foam pads, balloon, cotton cover, O-ring, outer sleeve.
Bought or cut by hand, so these are for pictures and fit only.

    python3 squeeze/hardware/mech/balloon.py OUTDIR   ->  OUTDIR/*.step, prints the fit
"""
import math
import os
import sys

import cadquery as cq
import numpy as np
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace
from OCP.Geom import Geom_BSplineSurface
from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal, TColStd_Array2OfReal
from OCP.TColgp import TColgp_Array2OfPnt
from OCP.gp import gp_Pnt
from scipy.interpolate import make_interp_spline

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import squeeze_unit as U  # noqa: E402

TOP, DOME = 68.0 + U.RISE, 45.0 + U.RISE                       # top of the cotton cover, and where its dome starts
COVER_A, COVER_B = 24.8, 20.8                # half width and depth when pumped: about 143 mm around
COTTON, LATEX, FOAM = 0.4, 0.3, 1.0          # drawn thicknesses (the foam as squeezed under the balloon)
RING_Z, RING_R = 7.2, 0.75


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def cover_ab(z, t=0.0):
    """Half width and depth of the cover's outside, less t. (On the real one the ring pulls it into the groove; here it runs straight.)"""
    k = smooth((z - 8.0) / 5.5)
    a, b = COVER_A, 19.85 + (COVER_B - 19.85) * k
    top = TOP - t
    d = math.sqrt(max(0.0, 1 - (max(0.0, z - DOME) / (top - DOME)) ** 2.8))
    return (a - t) * d, (b - t) * d


def sleeve_ab(z):
    """The sock over side foam: the pebble's outline, a little deeper front to back."""
    return U.half_width(z), (U.B + 1.5) * math.sqrt(max(0.0, 1 - (max(0.0, z - 46 - U.RISE) / 24) ** 2.6))


def hull(ab, foot, top, n=41):
    """A closed body whose every level is an ellipse (as squeeze_unit._outside)."""
    h = top - foot
    s = np.linspace(0, 1, n)
    f = make_interp_spline(s, np.array([[*ab(top - h * q * q), top - h * q * q] for q in s]), k=3)
    c = f.c.copy()
    c[0], c[1, 2] = (0, 0, top), top
    around = [(0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1)]
    poles, wts = TColgp_Array2OfPnt(1, 9, 1, n), TColStd_Array2OfReal(1, 9, 1, n)
    for i, (x, y) in enumerate(around):
        for j, (a, b, z) in enumerate(c):
            poles.SetValue(i + 1, j + 1, gp_Pnt(x * a, y * b, z))
            wts.SetValue(i + 1, j + 1, 1.0 if i % 2 == 0 else math.sqrt(0.5))

    def knots(v, m):
        kv, km = TColStd_Array1OfReal(1, len(v)), TColStd_Array1OfInteger(1, len(v))
        for i, (q, w) in enumerate(zip(v, m)):
            kv.SetValue(i + 1, float(q)); km.SetValue(i + 1, int(w))
        return kv, km
    ku, mu = knots([0, .25, .5, .75, 1], [3, 2, 2, 2, 3])
    kv, mv = knots(*np.unique(f.t, return_counts=True))
    face = cq.Face(BRepBuilderAPI_MakeFace(Geom_BSplineSurface(poles, wts, ku, kv, mu, mv, 2, 3), 1e-6).Face())
    edge = [e for e in face.Edges() if e.geomType() != "OTHER" and abs(e.Center().z - foot) < 1e-3 and e.Length() > 1]
    body = cq.Solid.makeSolid(cq.Shell.makeShell([face, cq.Face.makeFromWires(cq.Wire.assembleEdges(edge))]))
    if body.Volume() < 0:
        body = cq.Solid(body.wrapped.Reversed())
    assert body.isValid()
    return cq.Workplane().add(body)


def shell(outer, inner, foot, top_out, top_in):
    return hull(outer, foot, top_out).cut(hull(inner, foot - 1.0, top_in))


def parts():
    p = {}
    c, l = COTTON, LATEX
    p["cover"] = shell(cover_ab, lambda z: cover_ab(z, c), 5.3, TOP, TOP - c)
    p["balloon"] = shell(lambda z: cover_ab(z, c), lambda z: cover_ab(z, c + l), 5.4, TOP - c, TOP - c - l)
    def lining(z):                           # the sleeve's inside: clear of the cover, and of the ring lower down
        gap = 0.4 + 1.4 * (1 - smooth((z - 8.1) / 3))
        a, b = cover_ab(z, -0.5)
        return a + gap - 0.4, b + gap - 0.4
    for z in np.linspace(5.2, TOP, 200):
        assert all(o - i > 0.5 for o, i in zip(sleeve_ab(z), lining(z))), f"sleeve too thin at z = {z:.1f}"
    p["sleeve"] = shell(sleeve_ab, lining, 5.2, U.H_CYL + U.H_DOME, TOP + 0.5)
    a, b = cover_ab(RING_Z)
    p["ring"] = cq.Workplane("XZ", origin=(0, 0, RING_Z)).center(a + RING_R, 0).circle(RING_R).sweep(
        cq.Workplane("XY", origin=(0, 0, RING_Z)).ellipse(a + RING_R, b + RING_R))
    t0 = U.SKIN + U.GAP                      # the plates' outer face
    room = lambda t: cq.Workplane("XY").ellipse(U.A - t, U.B - t).extrude(80)
    pad = room(t0 - FOAM).cut(room(t0)).intersect(cq.Workplane("XY").box(23, 80, 28.5, centered=(True, True, False)).translate((0, 0, 15)))
    p["foam_pos"] = pad.intersect(U.half_y(+1)); p["foam_neg"] = pad.intersect(U.half_y(-1))
    return p


def main(out):
    p = parts()
    os.makedirs(out, exist_ok=True)
    t = np.linspace(0, 2 * np.pi, 4000); a, b = cover_ab(30)
    print("cover around: %.1f mm" % np.hypot(np.diff(a * np.cos(t)), np.diff(b * np.sin(t))).sum())
    core = {n: s for n, s in U.all_parts(0.0).items() if n in ("chassis", "plate_pos", "plate_neg", "servo_bar", "pipe", "base")}
    everything = {**core, **p}
    names = list(everything)
    for i, m in enumerate(names):
        for n in names[i + 1:]:
            if m in core and n in core:
                continue
            v = everything[m].intersect(everything[n]).val()      # every pair with a soft part in it
            v = v.Volume() if v else 0
            if v > 0.05:
                print(f"overlap {m} / {n}: {v:.2f} mm3")
    for n, s in p.items():
        assert s.val().isValid() and s.solids().size() == 1, n
        cq.exporters.export(s, os.path.join(out, n + ".step"))
        print(n, "%.1f cm3" % (s.val().Volume() / 1000))


if __name__ == "__main__":
    main(sys.argv[1])
