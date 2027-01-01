#!/usr/bin/env python3
"""Pictures of the balloon version (docs/balloon_skin.md) -> docs/img/balloon_version.png. The parts inside are the real CAD;
the balloon, foam, cloth and syringe are sketched to the sizes in the guide.

    xvfb-run -a python3 squeeze/hardware/mech/render_balloon.py
"""
import math
import os
import pickle
import sys

import numpy as np
import pyvista as pv
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import squeeze_unit as U  # noqa: E402

COL = dict(base="#e4dfd6", chassis="#8f9bb3", plate_pos="#4d78b8", plate_neg="#4d78b8", cam="#e8b92f", servo_bar="#4fa39a",
           socket="#555b66", pcb="#2f7d4f", parts="#333333", servo="#2f5fc0", led="#ffffff", horn="#f4f4f4", screws="#777777")
W, H = 1000, 1080
TOP = 67.0 + U.RISE                                            # top of the cotton cover


def mesh(wp, tol=0.08):
    v, f = [], []
    for s in wp.vals():
        a, b = s.tessellate(tol, 0.12)
        f += [(3, i + len(v), j + len(v), k + len(v)) for i, j, k in b]
        v += [(q.x, q.y, q.z) for q in a]
    return pv.PolyData(np.array(v), np.hstack(f))


def cover_axes(z, t=0.0):
    """Half width and depth of the pumped cover: 140 mm around in the middle, drawn in to the base's groove."""
    a, b = 23.9, 20.6
    if z < 14:
        k = np.clip((z - 7.2) / 6.8, 0, 1); k = k * k * (3 - 2 * k)
        a, b = 23.0 + (a - 23.0) * k, 18.3 + (b - 18.3) * k
    z0 = 43.0 + U.RISE
    if z > z0:
        k = math.sqrt(max(0.0, 1 - ((z - z0) / (TOP - z0)) ** 2.4))
        a, b = a * k, b * k
    return max(a - t, 0.001), max(b - t, 0.001)


def loft(axes, z0, z1, n=140, m=180, wrinkle=0.0):
    zs = z1 - (z1 - z0) * np.linspace(0, 1, n) ** 1.8   # dense near the top
    th = np.linspace(0, 2 * np.pi, m)
    P = np.zeros((n, m, 3))
    for i, z in enumerate(zs):
        a, b = axes(z)
        r = 1 + wrinkle * np.sin(26 * th) * np.clip((13 - z) / 6, 0, 1)
        P[i] = np.c_[a * r * np.cos(th), b * r * np.sin(th), np.full(m, z)]
    return pv.StructuredGrid(P[..., 0], P[..., 1], P[..., 2]).extract_surface(algorithm="dataset_surface").triangulate()


def pebble_axes(z):
    return max(U.half_width(z), 0.001), max(U.half_depth(z) + 1.5 * math.sqrt(min(1, max(0, (U.H_CYL + U.H_DOME - z) / 8))), 0.001)


def ring(z, a, b, r):
    t = np.linspace(0, 2 * np.pi, 160)
    return pv.Spline(np.c_[a * np.cos(t), b * np.sin(t), np.full_like(t, z)], 320).tube(radius=r)


def scene(cam, focus, zoom=1.0):
    p = pv.Plotter(off_screen=True, window_size=(W, H), lighting="none")
    p.set_background("#f6f4ef")
    p.add_light(pv.Light(position=(-120, -220, 260), focal_point=(0, 0, 30), intensity=0.75))
    p.add_light(pv.Light(position=(240, -160, 90), focal_point=(0, 0, 30), intensity=0.35))
    p.add_light(pv.Light(position=(0, 200, 160), focal_point=(0, 0, 30), intensity=0.3))
    p.enable_anti_aliasing("ssaa")
    p.camera_position = [cam, focus, (0, 0, 1)]
    p.camera.view_angle = 24 / zoom
    return p


def add(p, m, color, **k):
    k = dict(dict(smooth_shading=True, split_sharp_edges=True, feature_angle=35, specular=0.15, specular_power=15, ambient=0.18), **k)
    p.add_mesh(m, color=color, **k)


def shot(p, points):
    img = p.screenshot(return_img=True)
    out = {}
    for n, q in points.items():
        p.renderer.SetWorldPoint(*q, 1); p.renderer.WorldToDisplay()
        x, y, _ = p.renderer.GetDisplayPoint(); out[n] = (x, H - y)
    p.close()
    return Image.fromarray(img).convert("RGB"), out


def main():
    cache = os.environ.get("BALLOON_CACHE")               # optional: reuse the parts' meshes between runs
    if cache and os.path.exists(cache):
        parts = {n: pv.PolyData(v, f) for n, (v, f) in np.load(cache, allow_pickle=True).items()}
    else:
        parts = {n: mesh(s) for n, s in U.all_parts(0.0).items() if n != "skin"}
        if cache:
            with open(cache, "wb") as fh:
                pickle.dump({n: (np.array(m.points), np.array(m.faces)) for n, m in parts.items()}, fh)
    core = np.vstack([parts[n].points for n in ("chassis", "plate_pos", "plate_neg", "servo_bar")])
    core = core[core[:, 2] > 11]
    worst = max(math.hypot(x / cover_axes(z)[0], y / cover_axes(z)[1]) for x, y, z in core)
    print(f"parts reach {100 * worst:.0f} % of the way to the cover")
    t = np.linspace(0, 2 * np.pi, 2000); a, b = cover_axes(30)
    print(f"cover {np.hypot(np.diff(a * np.cos(t)), np.diff(b * np.sin(t))).sum():.0f} mm around")

    cover = loft(lambda z: tuple(v + (0.35 if z < 9 else 0) for v in cover_axes(z)), 5.2, TOP, wrinkle=0.012)
    balloon = loft(lambda z: cover_axes(z, 0.8), 5.8, TOP - 0.8)
    oring = ring(7.2, 24.0, 19.2, 0.95)
    foams = []
    for s in (1, -1):                                   # a strip over each plate and the top, 1.6 mm thick
        X, Z = np.meshgrid(np.linspace(-13, 13, 40), np.linspace(14, 58 + U.RISE, 30))
        t0 = U.SKIN + U.GAP                             # the plates' outer face
        Y = s * np.vectorize(lambda x, z: (U.half_depth(z) - t0) * math.sqrt(1 - (x / (U.A - t0)) ** 2))(X, Z)
        g = np.stack([np.stack([X, Y + s * 0.05, Z], -1), np.stack([X, Y + s * 1.65, Z], -1)], 2)
        foams.append(pv.StructuredGrid(g[..., 0], g[..., 1], g[..., 2]).extract_surface(algorithm="dataset_surface").triangulate())
    led = parts["led"].bounds                            # xmin xmax ymin ymax zmin zmax
    print("light at", [round(q, 1) for q in led])

    def neck_ax(z):
        k = np.clip((z - TOP + 1.2) / 5, 0, 1)
        r = 6.0 * (1 - k) + 3.6 * k + (0.7 if z > TOP + 15 else 0)
        return r, r
    neck = loft(neck_ax, TOP - 1.2, TOP + 17)
    shots = []

    # 1 pumping
    p = scene((-150, -300, 130), (0, 0, 77), 0.77)
    add(p, parts["base"], COL["base"]); add(p, cover, "#fbfaf6", specular=0.02); add(p, oring, "#23262b"); add(p, neck, "#e9c9a0", opacity=0.9)
    zt = TOP + 8
    tip = pv.Cone(center=(0, 0, zt + 9), direction=(0, 0, -1), height=26, radius=5, resolution=60, capping=True)
    add(p, tip, "#dfe9f2", ambient=0.5)
    zb = zt + 20
    add(p, pv.Cylinder(center=(0, 0, zb + 22), direction=(0, 0, 1), radius=14.5, height=44, resolution=80), "#cfe2f1", opacity=0.35)
    add(p, pv.Cylinder(center=(0, 0, zb + 1), direction=(0, 0, 1), radius=14.5, height=2, resolution=80), "#cfe2f1", opacity=0.6)
    add(p, pv.Cylinder(center=(0, 0, zb + 17), direction=(0, 0, 1), radius=13.8, height=6, resolution=80), "#2b2e34")
    add(p, pv.Cylinder(center=(0, 0, zb + 37), direction=(0, 0, 1), radius=4, height=36, resolution=40), "#eef3f7")
    for k in range(1, 5):
        add(p, ring(zb + 8 * k + 2, 14.6, 14.6, 0.18), "#4a5a68")
    shots.append(("1  Pump it with a syringe", *shot(p, {"60 ml syringe\n(about 15-20 ml in)": (14, -3, zb + 24), "Balloon's neck\nis the valve": (3.6, -2, TOP + 4),
                  "Woven cotton\ncover": (20, -11, 40), "O-ring in the\nbase's groove": (21, -8, 7.2)})))

    # 2 cutaway, front half of every layer removed
    p = scene((-70, -340, 70), (0, 0, 33), 1.22)
    keep = lambda m: m.clip_closed_surface("y", origin=(0, 0, 0)) if m.is_manifold else m.clip("y", origin=(0, 0, 0), invert=False)
    for n, m in parts.items():
        if n in ("plate_neg", "servo_bar", "parts"):
            continue
        whole = n in ("servo", "cam", "horn", "led", "pcb", "parts", "socket", "screws")
        add(p, m if whole and n not in ("pcb",) else keep(m.clean()) if n != "pcb" else m, COL.get(n, "#999999"))
    for m, c, o in ((balloon, "#e6b980", 1),):
        add(p, m.clip("y", origin=(0, 0, 0), invert=False), c, opacity=o)
    def prof2(t0):
        zz = 5.8 + (TOP - 5.8) * (1 - np.linspace(1, 0, 200) ** 2)
        left = [(-max(cover_axes(z)[0] - t0, 0), -0.05, z - t0 * max(0, (z - 43 - U.RISE) / (TOP - 43 - U.RISE)) ** 2) for z in zz]
        return np.array(left + [(-x, y, z) for x, y, z in left[::-1]])
    add(p, pv.lines_from_points(prof2(0.0)).tube(radius=0.5), "#ffffff", ambient=0.5); add(p, pv.lines_from_points(prof2(1.1)).tube(radius=0.45), "#d99a4e")
    add(p, foams[0], "#f3dc6b")
    shots.append(("2  Cut open", *shot(p, {"Cotton cover": (-23.6, 0, 40), "Balloon": (-22.7, 0, 30), "Light": (led[1] - 1, led[2], (led[4] + led[5]) / 2), "Foam over\neach plate": (-12.7, 16, 52),
                  "Cam pushes\nplates out": (6, -4, U.Z_CAM + 2), "Servo": (0, -6, 28), "Main board,\nair sensor": (12, -8, U.Z_PCB + 1.6)})))

    # 3 cotton only, 4 with the soft sleeve
    p = scene((-150, -315, 95), (0, 0, 32), 1.18)
    add(p, parts["base"], COL["base"]); add(p, cover, "#fbfaf6", specular=0.02); add(p, oring, "#23262b")
    fold = loft(lambda z: (7.5 * math.sqrt(max(0.001, 1 - ((z - TOP + 1.2) / 2.6) ** 2)), 5.5 * math.sqrt(max(0.001, 1 - ((z - TOP + 1.2) / 2.6) ** 2))), TOP - 1.2, TOP + 1.4).translate((-9, 0, -1.5))
    add(p, fold, "#fbfaf6", specular=0.02)
    shots.append(("3  Ready for the first test", *shot(p, {"Neck folded and\ntucked under": (-9, -4, TOP - 0.6), "USB-C is\nunderneath": (14, -19, -3)})))
    p = scene((-150, -315, 95), (0, 0, 32), 1.18)
    pe = loft(pebble_axes, 5.0, U.H_CYL + U.H_DOME)
    add(p, parts["base"], COL["base"])
    c = np.tile(np.array([92, 150, 214.0]), (pe.n_points, 1))
    g = np.exp(-((pe.points[:, 2] - U.H_CYL - U.H_DOME) / 17) ** 2)[:, None] * 0.75
    pe["c"] = (c * (1 - g) + np.array([190, 230, 255]) * g).astype(np.uint8)
    p.add_mesh(pe, scalars="c", rgb=True, smooth_shading=True, specular=0.03, ambient=0.25)
    shots.append(("4  With the soft sleeve", *shot(p, {"Sock over\nside foam": (33, -8, 38), "Light glows\nthrough": (-6, -9, 65)})))

    font = lambda s, b=False: ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf" % ("-Bold" if b else ""), s)
    sheet = Image.new("RGB", (2 * W, 2 * H + 90), "#f6f4ef")
    side = [{"60 ml syringe\n(about 15-20 ml in)": "R", "Balloon's neck\nis the valve": "R", "Woven cotton\ncover": "R", "O-ring in the\nbase's groove": "R"},
            {"Cotton cover": "L", "Balloon": "L", "Light": "R", "Foam over\neach plate": "L", "Cam pushes\nplates out": "R", "Servo": "R", "Main board,\nair sensor": "R"},
            {"Neck folded and\ntucked under": "L", "USB-C is\nunderneath": "R"}, {"Sock over\nside foam": "R", "Light glows\nthrough": "L"}]
    for i, (title, im, pts) in enumerate(shots):
        d = ImageDraw.Draw(im); d.text((36, 28), title, font=font(42, True), fill="#22262c")
        for n, (x, y) in pts.items():
            f = font(29); bb = d.multiline_textbbox((0, 0), n, font=f, spacing=4); w, h = bb[2], bb[3]
            tx = 24 if side[i][n] == "L" else W - w - 24
            ty = min(max(y - h / 2, 100), H - h - 20)
            ex = tx + w + 10 if side[i][n] == "L" else tx - 10
            d.line([(ex, ty + h / 2), (x, y)], fill="#22262c", width=3); d.ellipse([x - 7, y - 7, x + 7, y + 7], fill="#c8372d", outline="white", width=2)
            d.multiline_text((tx, ty), n, font=f, fill="#22262c", spacing=4)
        sheet.paste(im, ((i % 2) * W, (i // 2) * H))
    d = ImageDraw.Draw(sheet)
    d.line([(W, 20), (W, 2 * H - 20)], fill="#d5d0c5", width=3); d.line([(20, H), (2 * W - 20, H)], fill="#d5d0c5", width=3)
    d.text((36, 2 * H + 24), "Computer drawing, not a photo. Inside: the real part designs. Balloon, foam and cloth: sketched to size.", font=font(30), fill="#555b66")
    out = os.path.join(U.IMG, "balloon_version.png"); sheet.save(out, optimize=True); print(out)


if __name__ == "__main__":
    main()
