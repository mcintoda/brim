#!/usr/bin/env python3
"""Can the STL files in out/ be 3D printed (SLA resin)? Run after squeeze_unit.py. Needs: pip install trimesh rtree scipy

Limits: JLC3DP's SLA page (0.8 mm wall, 1.0 mm hole, 0.2 mm assembly clearance, +-0.2 mm tolerance).
Walls: rays inward from random surface points to the parallel surface behind. Fits: each part is nudged by the play it
must have, and may not touch its neighbour.
"""
import os
import sys
from multiprocessing import Pool

import numpy as np
import trimesh

import squeeze_unit as U

WALL = 0.8
PRINTED = ("base", "cable_clamp", "servo_bar", "chassis", "plate_pos", "plate_neg", "cam", "cam_gauge", "mold_half_a", "mold_half_b", "mold_core")


def line(ok, what, info):
    return f"{'PASS' if ok else 'FAIL'}  {what:58} {info}"


def mesh(name):
    m = trimesh.load(os.path.join(U.OUT, f"{name}.stl"))
    bodies = m.split(only_watertight=False)
    out = [line(m.is_watertight and m.is_winding_consistent and m.volume > 0, f"{name}: closed surface, facing outward",
                f"{len(m.faces)} triangles, {m.volume / 1000:.1f} cm^3, {' x '.join(f'{x:.0f}' for x in m.extents)} mm"),
           line(len(bodies) == 1, f"{name}: one body, no sealed hollow", f"{len(bodies)} surface(s)")]
    p, f = trimesh.sample.sample_surface(m, 20000, seed=1)
    n = m.face_normals[f]
    o = p - n * 1e-3
    loc, ray, tri = m.ray.intersects_location(o, -n, multiple_hits=False)
    d = np.linalg.norm(loc - o[ray], axis=1)
    d = np.where(np.einsum("ij,ij->i", m.face_normals[tri], n[ray]) < -0.8, d, np.inf)   # only parallel walls
    k = int(np.argmin(d))
    out.append(line(d[k] >= WALL - 0.02, f"{name}: walls >= {WALL} mm",
                    f"thinnest {d[k]:.2f} at ({', '.join(f'{x:.0f}' for x in p[ray[k]])})"))
    return "\n".join(out)


def fit(what):
    vol = lambda a, b: sum(s.Volume() for s in a.intersect(b).solids().vals())
    nudge = lambda part, other, moves: max(vol(part.translate(v), other) for v in moves)
    if what == "slides":
        c, a = U.chassis(), 0.35
        hit = max(nudge(U.plate(s, 1.5), c, [(a, 0, 0), (-a, 0, 0), (0, 0, a), (0, 0, -0.2)]) for s in (1, -1))
        return line(hit < 0.01, "plate bosses slide freely in the tunnels", f"{a} mm play each way: overlap {hit:.2f} mm^3")
    if what == "servo":
        hit = nudge(U.servo_body(), U.chassis(), [(0.2, 0, 0), (-0.2, 0, 0), (0, 0.2, 0), (0, -0.09, 0)])
        return line(hit < 0.01, "servo drops into the cradle", f"0.2 mm play each end: overlap {hit:.2f} mm^3")
    if what == "base":
        a = 0.25
        hit = nudge(U.chassis(), U.base(), [(a, 0, 0.01), (-a, 0, 0.01), (0, a, 0.01), (0, -a, 0.01)])
        e = U.electronics()["pcb"]
        h2 = nudge(e, U.base(), [(0.4, 0, 0), (-0.4, 0, 0), (0, 0.4, 0), (0, -0.4, 0)])
        g = max(nudge(U.cable_clamp(d), U.base(), [(0.18, 0, 0), (-0.18, 0, 0), (0, 0.18, 0), (0, -0.18, 0)]) for d in U.CABLE_RANGE)
        print(line(g < 0.01, "cable clamp fits its pocket", f"0.18 mm play: overlap {g:.2f} mm^3"), flush=True)
        return line(hit < 0.01, "chassis fits into the base", f"{a} mm play: overlap {hit:.2f} mm^3") + "\n" + \
            line(h2 < 0.01, "circuit board fits into the base", f"0.4 mm play: overlap {h2:.2f} mm^3")
    a, b, core = U.mold()
    t = 0.13
    h1 = nudge(core, a.union(b), [(t, 0, 0), (-t, 0, 0), (0, t, 0), (0, -t, 0)])
    h2 = nudge(a, b, [(t, 0.001, 0), (-t, 0.001, 0), (0, 0.001, t), (0, 0.001, -t)])
    return line(h1 < 0.05 and h2 < 0.05, "mold pins and keys go in", f"{t} mm play: overlap {h1:.2f}, {h2:.2f} mm^3")


def job(j):
    return globals()[j[0]](j[1])


if __name__ == "__main__":
    jobs = [("fit", w) for w in ("slides", "servo", "base", "mold")] + [("mesh", n) for n in PRINTED]
    with Pool(min(4, os.cpu_count() or 1)) as pool:
        out = "\n".join(pool.map(job, jobs, chunksize=1))
    n = out.count("FAIL")
    print(out + (f"\n\n{n} failure(s)" if n else "\n\nall print checks pass"))
    sys.exit(1 if n else 0)
