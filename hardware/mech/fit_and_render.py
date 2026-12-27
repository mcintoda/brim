#!/usr/bin/env python3
"""Fit check (internal parts vs cup/plug) and renders for the enclosure study.

Internal parts are modeled as simple solids at their real positions:
  PCB 38 x 99.8 x 1.0 (corners R5.5) pressed on the front wall,
  ESP32-S3-MINI-1 module 15.4 x 20.65 x 2.4 (KiCad outline) on the back of the PCB,
  protected LiPo 320 mAh (25.5 x 36 x 4.3) behind the electrode band, Qi coil TDK WR303050 (30 x 29.6 x 0.94) behind the battery,
  0.25 mm plastic shim and 1.25 mm (compressed) foam (swelling buffer) between coil and plug, and a 1.35 mm-tall envelope for all other
  back-side components (0805 is the tallest passive) across the electronics band.

    python3 hardware/mech/fit_and_render.py
"""
import os
import sys

import cadquery as cq
import matplotlib
import numpy as np
import trimesh

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
import enclosure as E  # noqa: E402

Z_PCB = E.T_FRONT
Z_BACK_PCB = Z_PCB + E.PCB_T


SCREW_L = 6.0                                      # M2 x 6 mm flat head (overall length)


def pcb():
    x0, y0 = E.pcb_to_dev(0, 0)
    body = (cq.Workplane("XY").workplane(offset=Z_PCB).center(0, y0 - E.PCB_L / 2)
            .placeSketch(cq.Sketch().rect(E.PCB_W, E.PCB_L).vertices().fillet(5.5)).extrude(E.PCB_T))   # R5.5 all corners
    return body


def box(cx, cy, w, l, z0, h):
    return cq.Workplane("XY").workplane(offset=z0).center(cx, cy).rect(w, l).extrude(h)


def parts():
    mx, my = E.pcb_to_dev(19.0, 20.65 / 2)          # body top on the PCB edge
    bx, by = E.pcb_to_dev(19.0, 68.0)               # coil and foam center
    _, cell_y = E.pcb_to_dev(19.0, E.BATT_Y)
    batt = box(bx, cell_y, E.BATT_W, E.BATT_L, Z_BACK_PCB, E.BATT_T)
    coil = box(bx, by, 30.0, 29.6, Z_BACK_PCB + E.BATT_T, E.COIL_T)          # TDK WR303050-12F5-ID
    shim = (cq.Workplane("XY").workplane(offset=Z_BACK_PCB + E.BATT_T + E.COIL_T).center(bx, by).circle(15.0).extrude(E.SHIM_T)
            if E.SHIM_T else None)
    foam = cq.Workplane("XY").workplane(offset=Z_BACK_PCB + E.BATT_T + E.COIL_GAP - E.COIL_PAD_T).center(bx, by).circle(15.0).extrude(E.FOAM_NOM - 0.05)
    # passives envelope: electronics band (PCB y 4.6..29.5), full width, minus the module footprint
    ex, ey = E.pcb_to_dev(19.0, (4.6 + 29.5) / 2)
    comps = box(ex, ey, E.PCB_W - 0.2, 29.5 - 4.6, Z_BACK_PCB, 1.35).cut(box(mx, my, 15.7, 20.85, Z_BACK_PCB - 0.1, 2))
    # TMP117 (U3, WSON 0.8 mm) and C20 (0603) behind PAD1 since the tab went: PCB x 17.7..24.1, y 95.5..98.5
    tx, ty = E.pcb_to_dev(20.9, 97.0)
    comps = comps.union(box(tx, ty, 6.4, 3.0, Z_BACK_PCB, 0.95))
    # TH1 (0402 thermistor, 0.55 mm) at PCB (25, 52.5): must not sit under the cell
    hx, hy = E.pcb_to_dev(25.0, 52.5)
    comps = comps.union(box(hx, hy, 1.9, 1.0, Z_BACK_PCB, 0.55))
    # C20 is centered at y 94.3
    kx, ky = E.pcb_to_dev(22.1, 94.3)
    comps = comps.union(box(kx, ky, 3.0, 1.6, Z_BACK_PCB, 0.95))
    # piezo sounder: 20 mm disc (0.45 mm incl. adhesive) bonded to the plug's inner face, between the
    # module clamp posts and the battery; leads go to the BZ1 pads (PCB 25.3, 27.9)
    zx, zy = E.pcb_to_dev(19.0, 23.5)
    z_in = E.DEPTH - E.T_BACK
    piezo = cq.Workplane("XY").workplane(offset=z_in - 0.46).center(zx, zy).circle(10.0).extrude(0.45)
    # retention screws: M2 x 6 mm flat head thread-forming (head flush with the outside); the last ~1.5 mm
    # reaches past the plug skirt into the cavity, so they are checked against the internal parts as well
    screws = None
    for sy in E.SCREW_Y:
        for side in (-1, 1):
            s = (cq.Workplane("YZ").workplane(offset=side * E.OUT_W / 2).center(sy, E.SCREW_Z)
                 .circle(1.0).extrude(-side * SCREW_L))
            screws = s if screws is None else screws.union(s)
    out = {"pcb": pcb(), "module": box(mx, my, 15.5, 20.65, Z_BACK_PCB, 2.4), "parts": comps,
            "battery": batt, "coil": coil, "foam": foam, "piezo": piezo, "screws": screws}
    if shim is not None:
        out["shim"] = shim
    return out


def vol(a, b):
    r = a.intersect(b)
    return sum(v.Volume() for v in r.vals()) if r.vals() else 0.0


def plug_checks(plug):
    """v2: the weak spots of the ordered v1 parts, measured on the finished solids. True = all pass."""
    ok = True
    body = mesh(plug)

    def solid(p, d, length, step=0.02):
        """Unbroken plastic along a line from p in direction d, mm."""
        k = (np.arange(int(length / step)) + 0.5) * step
        gap = np.flatnonzero(~body.contains(np.array(p, float) + k[:, None] * np.array(d, float)))
        return (gap[0] if len(gap) else len(k)) * step

    pw = E.CAV_W / 2 - E.PLUG_CLR
    for sy in E.SCREW_Y:
        for side in (-1, 1):
            end = side * (pw - E.PILOT_DEPTH)
            wall = [solid((end, sy, E.SCREW_Z), (-side, 0, 0), 1.5)]
            for dep in (2.4, 3.2, 3.9):           # around the hole, behind the skirt
                for d in ((0, 0, -1), (0, 1, 0), (0, -1, 0)):
                    r = E.SCREW_PILOT / 2
                    wall.append(solid((side * (pw - dep), sy + d[1] * r, E.SCREW_Z + d[2] * r), d, 1.5))
            good = min(wall) >= 0.79
            ok &= good
            print(f"screw hole y {sy:.0f} side {side:+d}: thinnest plastic between it and the inside {min(wall):.2f} mm{'' if good else '  <- TOO THIN'}")
    lip = solid((pw - 0.3, 0, E.GROOVE_Z0), (0, 0, -1), 3)
    land = solid((pw - 0.3, E.SCREW_Y[1], E.GROOVE_Z0 + E.GLAND_W), (0, 0, 1), 3)
    rim = E.DEPTH - E.SCREW_Z - 2.0
    back = min(v for v in (solid((x, E.pcb_to_dev(19, y)[1], E.DEPTH - E.T_BACK), (0, 0, 1), E.T_BACK) for x in np.arange(-15, 15.1, 1.0) for y in range(5, 98, 3)) if v > 0)
    cs = E.ORING_CS * (1 - 0.5 * (oring_stretch()))
    sq = [(cs - E.GLAND_DEPTH - c) / cs for c in (2 * E.PLUG_CLR, E.PLUG_CLR, 0)]
    fill = np.pi / 4 * cs ** 2 / ((E.GLAND_DEPTH + E.PLUG_CLR) * E.GLAND_W)
    print(f"O-ring lip {lip:.2f} mm, groove to screw hole {land:.2f} mm, screw head recess to edge {rim:.2f} mm, clearance {E.PLUG_CLR:.2f} mm per side")
    print(f"O-ring squeeze {sq[1]:.0%} centered, {sq[0]:.0%}-{sq[2]:.0%} pushed fully to one side; groove {fill:.0%} full")
    print(f"thinnest back wall found under the lettering {back:.2f} mm")
    return ok and lip >= 0.8 and land >= 0.55 and rim >= 0.75


def oring_stretch():
    return E.oring_groove_perimeter()[0] / (np.pi * E.ORING_ID) - 1


def mesh(wp):
    path = f"/tmp/_part{os.getpid()}.stl"
    cq.exporters.export(wp, path, tolerance=0.05, angularTolerance=0.2)
    return trimesh.load(path)


def main():
    cup, plug, br = E.make_cup(), E.make_plug(), E.make_bracket()
    inner = parts()
    print("Interference check [mm3] (must be 0):")
    bad = False
    for name, p in inner.items():
        # screws cut their own thread into the plug: check them against the internal parts instead
        against = ([(k, v) for k, v in inner.items() if k != "screws"] if name == "screws"
                   else [("cup", cup), ("plug", plug)] + ([("parts", inner["parts"])] if name == "battery" else []))
        for shell_name, shell in against:
            v = vol(p, shell)
            bad |= v > 1e-3
            print(f"  {name:8s} vs {shell_name:5s}: {v:.3f}")
    # clamping: gap between the stack and the plug back wall / posts
    print("PCB pressed on front wall: PCB front face Z =", Z_PCB, "(front wall inner face Z =", E.T_FRONT, ")")
    print(f"Stack back face Z = {Z_BACK_PCB + E.BATT_T + E.COIL_GAP - E.COIL_PAD_T + E.FOAM_NOM - 0.05:.2f}, plug face behind it Z = {E.DEPTH - E.T_BACK - E.COIL_PAD_T:.2f}")
    sw = E.BATT_T * E.BATT_SWELL
    print(f"Battery swelling: +{sw:.2f} mm (+{E.BATT_SWELL:.0%}) -> foam {E.FOAM_NOM:.2f} -> {E.FOAM_SWOLLEN:.2f} mm "
          f"({1 - E.FOAM_SWOLLEN / E.FOAM_FREE:.0%} compression of {E.FOAM_FREE} mm free; limit 50 %)")

    # ---- cross-section through the battery/coil (Y = battery center) ----
    bx, by = E.pcb_to_dev(19.0, 68.0)
    fig, axes = plt.subplots(2, 1, figsize=(9, 6.2))
    colors = {"cup": "#9bb7d4", "plug": "#3b6fb6", "pcb": "#2e7d32", "module": "#666", "battery": "#d4a017",
              "coil": "#b45309", "foam": "#e5e7eb", "parts": "#a3a3a3", "shim": "#7dd3fc", "piezo": "#eab308", "screws": "#475569"}
    for ax, (yy, title) in zip(axes, ((by, "Section across the electrode band (battery + coil)"),
                                      (E.pcb_to_dev(19, 12.0)[1], "Section across the electronics band (module + clamp posts)"))):
        for name, wp in [("cup", cup), ("plug", plug)] + list(inner.items()):
            m = mesh(wp)
            sec = m.section(plane_origin=[0, yy, 0], plane_normal=[0, 1, 0])
            if sec is None:
                continue
            for ent in sec.discrete:
                ax.fill(ent[:, 0], ent[:, 2], color=colors[name], ec="k", lw=0.4, alpha=0.95)
        ax.set_aspect("equal"); ax.invert_yaxis()
        ax.set_title(title, fontsize=9); ax.set_xlabel("X [mm]", fontsize=8); ax.set_ylabel("Z [mm]\n(water side up)", fontsize=8)
        ax.tick_params(labelsize=7)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in colors.values()]
    fig.legend(handles, list(colors), ncol=7, fontsize=7, loc="lower center", frameon=False)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(os.path.join(E.IMG, "enclosure_section.png"), dpi=150); plt.close(fig)

    # ---- O-ring gland close-up ----
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for name, wp in (("cup", cup), ("plug", plug)):
        sec = mesh(wp).section(plane_origin=[0, 0, 0], plane_normal=[0, 1, 0])
        for ent in sec.discrete:
            ax.fill(ent[:, 0], ent[:, 2], color=colors[name], ec="k", lw=0.5)
    gx = -(E.CAV_W / 2 - E.PLUG_CLR - E.GLAND_DEPTH)
    cs = E.ORING_CS * 0.98
    ax.add_patch(plt.Circle((gx - (E.GLAND_DEPTH + E.PLUG_CLR) / 2, E.GROOVE_Z0 + E.GLAND_W / 2), cs / 2,
                            color="k", alpha=0.85))
    ax.text(gx + 1.2, E.GROOVE_Z0 + 1.2, "NBR O-ring 82 x 1.5\n(shown uncompressed;\n22 % squeeze when fitted)", fontsize=7)
    ax.annotate("M2 screw axis\n(outboard of seal)", xy=(-E.OUT_W / 2, E.SCREW_Z), xytext=(-E.OUT_W / 2 - 7, E.SCREW_Z + 2.8),
                fontsize=7, arrowprops=dict(arrowstyle="->", lw=0.6))
    ax.set_xlim(-E.OUT_W / 2 - 9, -E.OUT_W / 2 + 9); ax.set_ylim(E.DEPTH + 1, -1)
    ax.set_aspect("equal"); ax.set_title("Radial O-ring gland (section, left wall)", fontsize=9)
    ax.set_xlabel("X [mm]", fontsize=8); ax.set_ylabel("Z [mm]", fontsize=8); ax.tick_params(labelsize=7)
    fig.tight_layout(); fig.savefig(os.path.join(E.IMG, "enclosure_gland.png"), dpi=170); plt.close(fig)

    # ---- isometric line drawings of the three printed parts ----
    import cairosvg
    views = [("cup", cup, (1, -1, -1.2)), ("plug", plug, (-1, -1, 1.4)), ("bracket", br, (-1, -1, -1.2))]
    for name, wp, d in views:
        svg = f"/tmp/_{name}.svg"
        cq.exporters.export(wp, svg, opt={"projectionDir": d, "showHidden": False, "strokeWidth": 0.25,
                                          "width": 420, "height": 520, "marginLeft": 20, "marginTop": 20})
        cairosvg.svg2png(url=svg, write_to=f"/tmp/_{name}.png", output_width=420, background_color="white")
    import matplotlib.image as mpimg
    fig, axes = plt.subplots(1, 3, figsize=(10, 4.6))
    for ax, (name, _, _) in zip(axes, views):
        ax.imshow(mpimg.imread(f"/tmp/_{name}.png")); ax.set_axis_off()
        ax.set_title({"cup": "Cup (front wall = sensing face)", "plug": "Plug with O-ring groove (Qi face)",
                      "bracket": "Tub bracket (2 suction cups)"}[name], fontsize=9)
    fig.tight_layout(); fig.savefig(os.path.join(E.IMG, "enclosure_parts.png"), dpi=140); plt.close(fig)
    print("renders written to docs/img/enclosure_*.png")
    return not bad


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
