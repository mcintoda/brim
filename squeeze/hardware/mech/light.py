"""The light at the top of the unit, drawn from the board file and the part drawings, for pictures and the 3D page.

    python3 light.py OUTDIR       writes one STEP file per piece and checks that nothing overlaps

squeeze_unit.py keeps its simple outline of the same parts ("led") for the fit checks. From the real data: the tab's
outline, the place and turn of the LED and socket (kicad/squeeze.kicad_pcb), the LED's 1.6 x 1.5 x 0.6 mm (LCSC), the socket's
6.0 x 4.25 x 2.95 mm (JST SM04B-SRSS-TB). Approximate: the plug, the LED's inside, and the cable's path. The real cable is
100 mm long: its slack, tucked beside the post, is not drawn.
"""
import math
import os
import sys

import cadquery as cq
import numpy as np
import squeeze_unit as U
import trimesh

TOP = 63.5                                   # top of the post = underside of the light's board
BOARD = (-3.0, 9.3, 8.4)                     # x from, x to, width. The LED's middle is over the post, x = 0
SOCKET = (4.525, 8.775, 6.0, 2.95)           # x from, x to (its mouth), width, height
WIRES = ("black", "red", "blue", "yellow")   # across the plug, 1 mm apart
WIRE_R = 0.3
# middle of the ribbon, and the direction across it: plug -> past the cam housing -> opening in the floor -> plug on the main board
PATH = [((11.3, 0, 62.0), (0, 1, 0)), ((13.6, -0.6, 61.2), (0, 1, 0)), ((15.9, -4.5, 56.5), (0, 1, 0)), ((16.0, -7.0, 50.0), (0, 1, 0)),
        ((15.6, -6.8, 43.0), (0, 1, 0)), ((13.6, -4.5, 34.0), (0.5, 0.86, 0)), ((12.6, -3.0, 24.0), (0.86, 0.5, 0)),
        ((12.0, -3.6, 13.0), (1, 0, 0)), ((11.2, -2.0, 7.0), (1, 0, 0)), ((11.0, 0.9, 6.1), (1, 0, 0))]


def bx(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def tube(curve, rings=22, sides=8):
    """A faceted tube along a curve. Flat faces only: a swept spline is lost in some viewers."""
    q = [curve.positionAt(k / (rings - 1)) for k in range(rings)]
    t = [curve.tangentAt(k / (rings - 1)).normalized() for k in range(rings)]
    u, R = cq.Vector(0, 0, 1), []
    for a, d in zip(q, t):
        u = (u - d * u.dot(d)).normalized()                       # carried along, so the tube does not twist
        v = d.cross(u)
        R.append([a + u * (WIRE_R * math.cos(2 * math.pi * k / sides)) + v * (WIRE_R * math.sin(2 * math.pi * k / sides)) for k in range(sides)])
    face = lambda *c: cq.Face.makeFromWires(cq.Wire.makePolygon(list(c), close=True))
    f = [face(*R[0][::-1]), face(*R[-1])]
    for a, b in zip(R, R[1:]):
        for k in range(sides):
            n = (k + 1) % sides
            f += [face(a[k], a[n], b[n]), face(a[k], b[n], b[k])]
    return cq.Solid.makeSolid(cq.Shell.makeShell(f))


def parts():
    p = {}
    x0, x1, w = BOARD
    zt = TOP + U.PCB_T
    p["led"] = bx(x0, x1, -w / 2, w / 2, TOP, zt)
    # LED: a white carrier with four contacts at its corners, and clear resin on top
    chip = bx(-0.75, 0.75, -0.8, 0.8, zt, zt + 0.25)
    for sx in (-1, 1):
        for sy in (-1, 1):
            chip = chip.union(cq.Workplane("XY").box(0.55, 0.5, 0.06, centered=(True, True, False)).translate((sx * 0.475, sy * 0.72, zt)))
    p["led_chip"] = chip
    p["led_lens"] = bx(-0.7, 0.7, -0.75, 0.75, zt + 0.25, zt + 0.6)
    # socket under the board, its mouth towards the outer edge; tails and side tabs are soldered to the board
    a, b, sw, sh = SOCKET
    zs = TOP - sh
    s = bx(a, b, -sw / 2, sw / 2, zs, TOP).edges("|X").fillet(0.25).cut(bx(b - 3.0, b + 1, -2.6, 2.6, zs + 0.4, zs + 2.4))
    for i in range(4):
        y = 1.5 - i
        s = s.union(bx(a - 1.0, a + 0.3, y - 0.1, y + 0.1, TOP - 0.2, TOP))
    p["led_socket"] = s.union(bx(b - 1.6, b - 0.2, 2.9, 3.4, TOP - 0.8, TOP)).union(bx(b - 1.6, b - 0.2, -3.4, -2.9, TOP - 0.8, TOP))
    plug = bx(b - 2.5, 11.3, -2.5, 2.5, zs + 0.5, zs + 2.3).edges("|X").fillet(0.2)
    p["led_plug"] = plug.union(bx(b + 0.5, 10.6, -1.6, 1.6, zs + 2.3, zs + 2.65))
    z_mid = zs + 1.4
    for i, name in enumerate(WIRES):
        o = 1.5 - i
        pts = [cq.Vector(x + o * d[0] * k, y + o * d[1] * k, z if n else z_mid)
               for n, ((x, y, z), d) in enumerate(PATH) for k in ((1.0 if n in (0, len(PATH) - 1) else 0.85),)]
        p[f"led_wire_{name}"] = cq.Workplane(obj=tube(cq.Edge.makeSpline(pts, tangents=[cq.Vector(1, 0, 0), cq.Vector(0, 1, 0)])))
    return p


def mesh(shape, tol=0.03):
    v, t = shape.val().tessellate(tol, 0.2)
    return trimesh.Trimesh([q.toTuple() for q in v], t)


def main(out):
    p = parts()
    os.makedirs(out, exist_ok=True)
    # the exported print files (squeeze_unit.py), plates in and 3 mm out, and the servo
    unit = {n: trimesh.load(os.path.join(U.OUT, n + ".stl")) for n in ("chassis", "servo_bar", "base", "plate_pos", "plate_neg")}
    unit.update({n + " out": unit[n].copy().apply_translation((0, d, 0)) for n, d in (("plate_pos", 3), ("plate_neg", -3))})
    unit["servo"] = mesh(U.servo_body())
    m, bad = {n: mesh(s) for n, s in p.items()}, 0
    for n, a in m.items():
        assert p[n].val().isValid() and p[n].solids().size() == 1, n
        pts = np.vstack([a.vertices, trimesh.sample.sample_surface(a, 300, seed=1)[0]])
        pts = pts[:: max(1, len(pts) // 500)]
        gap = 99.0
        for k, b in list(unit.items()) + [(k, b) for k, b in m.items() if k != n]:
            lo, hi = b.bounds                                          # only points near this body; > 0: inside
            near = pts[((pts > lo - 1) & (pts < hi + 1)).all(axis=1)]
            d = max([trimesh.proximity.signed_distance(b, near[i:i + 60]).max() for i in range(0, len(near), 60)], default=-1.0)
            if k in unit:
                gap = min(gap, -d)
            if d > 0.03:
                bad += 1
                print(f"OVERLAP {n} / {k}: {d:.2f} mm deep")
        cq.exporters.export(p[n], os.path.join(out, f"{n}.step"))
        print(f"{n}: {p[n].val().Volume():.1f} mm^3, {gap:.2f} mm or more from the case and servo")
    print("no overlaps" if not bad else f"{bad} overlap(s)")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main(sys.argv[1])
