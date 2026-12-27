#!/usr/bin/env python3
"""Estimate of how the light looks from outside: docs/img/light_look.png. A calculation from the real shapes, not a photo.

    xvfb-run -a python3 light_look.py SLEEVE.step       (needs embreex)

Assumed, not measured: LED 140 / 400 / 65 mcd (red / green / blue, typical for its size), layers let 85 % (latex), 35 % (cotton) and
40 % (thin pale sock) of the light through. From the design: 61 % through ring and rod, firmware colors and levels, tip's place, shapes.
"""
import math
import os
import sys

import cadquery as cq
import matplotlib
import numpy as np
import pyvista as pv
import squeeze_unit as U
import trimesh
from scipy.spatial import cKDTree

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

LM = np.pi * np.array([0.14, 0.40, 0.065])                                  # lumens per color, straight up as a matt source
LAYERS, PIPE = 0.85 * 0.35 * 0.40, 0.61 * 0.90
WEIGHT = np.array([0.2126, 0.7152, 0.0722])                                 # screen colors, near enough to the LED's
SOCK, BASE = np.array([0.72, 0.74, 0.74]), np.array([0.55, 0.52, 0.48])     # share of room light they send back
TIP = np.array([*U.LIGHT, U.PIPE_Z[1]])


def glow(p, n, area, rgb, level, chassis):
    """Luminance in cd/m2 per screen color at outer points p (mm)."""
    g = 0.03 + 0.97 * level ** 2                                            # hw.c: led_rgb()
    lm = LM * np.array(rgb) / 255 * g * PIPE
    out = np.zeros(len(p))
    k = [(0, 0)] + [(r * math.cos(a), r * math.sin(a)) for r in (0.8, 1.3) for a in np.arange(0, 2 * np.pi, np.pi / 3)]
    for dx, dy in k:                                                        # points across the rod's tip
        v = p - (TIP + [dx, dy, 0.05])
        d = np.linalg.norm(v, axis=1); u = v / d[:, None]
        e = np.clip(u[:, 2], 0, 1) * np.clip((u * n).sum(1), 0, 1) / (np.pi * (d / 1000) ** 2)
        near = np.where((e > 0) & (d < 40))[0]
        hit = np.zeros(len(p), bool)
        if len(near):
            hit[near] = chassis.ray.intersects_any(np.repeat([TIP + [dx, dy, 0.05]], len(near), 0), u[near])
        out += np.where(hit, 0, e) / len(k)
    top = np.where((p[:, 2] > 40) & (((p - [0, 0, 35]) * n).sum(1) > 0))[0]                                         # light spreads sideways between the layers: blur over about 2 mm
    tree = cKDTree(p[top]); near = tree.query_ball_point(p[top], 5.0); soft = out.copy()
    for i, q in zip(top, near):
        w = area[top[q]] * np.exp(-((p[top[q]] - p[i]) ** 2).sum(1) / 8)
        soft[i] = (w * out[top[q]]).sum() / w.sum()
    out = soft
    return out[:, None] * lm * LAYERS / np.pi / WEIGHT


def main(step):
    sh = cq.importers.importStep(step)
    v, t = sh.val().tessellate(0.03, 0.08)
    m = trimesh.Trimesh([q.toTuple() for q in v], t)
    m = m.subdivide_to_size(1.2, max_iter=12)
    base = trimesh.load(os.path.join(U.OUT, "base.stl")).subdivide_to_size(3, max_iter=12)
    chassis = trimesh.load(os.path.join(U.OUT, "chassis.stl"))
    views = [((-0.25, -1.0, 0.75), "front"), ((-0.25, -1.0, 0.75), "front"), ((0, -0.12, 1), "from above")]
    lights = [((0, 128, 255), 0.8, "You squeeze: blue"), ((255, 128, 0), 1.0, "The other hand squeezes: orange"), ((255, 128, 0), 1.0, "The same, from above")]
    rooms = [(200, 0.62, "Living room, evening lamps (200 lux)"), (5, 0.16, "Dim bedroom (5 lux)")]
    sun = np.array([-0.45, -0.55, 0.75]); sun /= np.linalg.norm(sun)
    fig, ax = plt.subplots(2, 3, figsize=(13, 9.4), facecolor="white")
    gl = {}
    for r, (lux, white, room) in enumerate(rooms):
        for c, ((cam, _), (rgb, level, name)) in enumerate(zip(views, lights)):
            pl = pv.Plotter(off_screen=True, window_size=(840, 860)); ref = lux * 0.72 / np.pi
            tone = lambda L: np.clip(1 - np.exp(-L / ref * -math.log(1 - white)), 0, 1)     # noqa: E731, B023
            for body, col in ((m, SOCK), (base, BASE)):
                n = body.vertex_normals
                shade = 0.45 + 0.55 * np.clip(n @ sun, 0, 1)
                L = lux * col[None] / np.pi * shade[:, None]
                if body is m:
                    if (c > 1, rgb) not in gl:
                        gl[(c > 1, rgb)] = glow(body.vertices, n, np.bincount(body.faces.ravel(), np.repeat(body.area_faces / 3, 3), len(body.vertices)), rgb, level, chassis)
                    g = gl[(c > 1, rgb)]
                    L = L + g
                    if c < 2:
                        print(f"{room}: {name}: glow {(g @ WEIGHT).max():.0f} cd/m2 at its brightest, cloth {(lux * col @ WEIGHT) / np.pi:.1f}")
                    if r == 0:
                        lum = g @ WEIGHT; half = body.vertices[lum > lum.max() / 2]
                        print(f"   patch (half brightness) {np.ptp(half[:, 0]):.0f} x {np.ptp(half[:, 1]):.0f} mm, brightest at", body.vertices[lum.argmax()].round(1))
                top = L.max(axis=1, keepdims=True); s = L / top * tone(top); s = np.where(s <= 0.0031308, 12.92 * s, 1.055 * s ** (1 / 2.4) - 0.055)
                pl.add_mesh(pv.wrap(body), scalars=(s * 255).astype(np.uint8), rgb=True, lighting=False)
            bg = 1.055 * float(tone(np.array(lux * 0.35 / np.pi))) ** (1 / 2.4) - 0.055
            pl.set_background([bg, bg, bg]); pl.enable_anti_aliasing("ssaa")
            f = np.array([0, 0, 32.0]); d = np.array(cam) / np.linalg.norm(cam)
            pl.camera_position = [tuple(f + d * 330), tuple(f), (0, 1, 0) if c == 2 else (0, 0, 1)]; pl.camera.view_angle = 17
            im = pl.screenshot(return_img=True); pl.close()
            ax[r, c].imshow(im); ax[r, c].set_xticks([]); ax[r, c].set_yticks([]); [q.set_visible(False) for q in ax[r, c].spines.values()]
            if r == 0:
                ax[r, c].set_title(name, fontsize=13)
            if c == 0:
                ax[r, c].set_ylabel(room, fontsize=13)
    fig.text(0.5, 0.012, "Calculated estimate, not a photo. Thin pale sock over the cotton and balloon. Brightness and the cloths' effect are assumed.", ha="center", fontsize=11, color="#444")
    fig.tight_layout(rect=(0, 0.03, 1, 1)); fig.savefig(os.path.join(U.HERE if hasattr(U, "HERE") else os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "img", "light_look.png"), dpi=110)


if __name__ == "__main__":
    main(sys.argv[1])
