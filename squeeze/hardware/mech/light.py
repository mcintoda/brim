"""The light: the RGB LED on the main board and the clear acrylic rod over it, for pictures and the 3D page.

    python3 light.py OUTDIR       writes one STEP file per piece and checks that nothing overlaps

The LED's size (1.6 x 1.5 x 0.6 mm) is from LCSC; its inside is approximate. Its place is checked against kicad/squeeze.kicad_pcb.
"""
import os
import re
import sys

import cadquery as cq
import squeeze_unit as U


def bx(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def parts():
    x, y = U.LIGHT
    zt = U.Z_PCB + U.PCB_T
    chip = bx(-0.75, 0.75, -0.8, 0.8, zt, zt + 0.25)                      # white carrier, four contacts at its corners
    for sx in (-1, 1):
        for sy in (-1, 1):
            chip = chip.union(cq.Workplane("XY").box(0.55, 0.5, 0.06, centered=(True, True, False)).translate((sx * 0.475, sy * 0.72, zt)))
    lens = bx(-0.7, 0.7, -0.75, 0.75, zt + 0.25, zt + U.LED_H)            # clear resin
    return dict(led_chip=chip.translate((x, y, 0)), led_lens=lens.translate((x, y, 0)), light_pipe=U.electronics()["pipe"])


def main(out):
    pcb = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kicad", "squeeze.kicad_pcb")).read()
    d1 = next(f for f in pcb.split("\n  (footprint ") if re.search(r'fp_text reference "D1"', f))
    kx, ky = map(float, re.search(r"\n    \(at ([-\d.]+) ([-\d.]+)", d1).groups())
    assert abs(kx - 100 - U.LIGHT[0]) < 0.01 and abs(100 - ky - U.LIGHT[1]) < 0.01, "the rod is not over the LED"
    os.makedirs(out, exist_ok=True)
    e, bad = U.electronics(), 0
    unit = {n: cq.importers.importStep(os.path.join(U.OUT, n + ".step")) for n in ("chassis", "servo_bar", "base", "plate_pos", "plate_neg")}
    unit.update({"plate_neg 3 mm out": unit["plate_neg"].translate((0, -3, 0)), "servo": e["servo"], "board": e["pcb"], "board parts": e["parts"]})
    for n, s in parts().items():
        near = {k: round(s.val().distance(b.val()), 2) for k, b in unit.items()}
        for k, b in unit.items():
            v = sum(q.Volume() for q in s.intersect(b).vals())
            if v > 0.01:
                bad += 1
                print(f"OVERLAP {n} / {k}: {v:.2f} mm^3")
        cq.exporters.export(s, os.path.join(out, f"{n}.step"))
        print(f"{n}: {s.val().Volume():.1f} mm^3; gaps", {k: v for k, v in near.items() if v < 3})
    pipe = parts()["light_pipe"]
    for dx in (-0.15, 0.15):                                       # pushed to either side of its hole, the ring must still catch it
        v = sum(q.Volume() for q in pipe.translate((dx, 0, -0.1)).intersect(unit["chassis"]).vals())
        bad += v < 0.1
        print(f"rod {dx:+.2f} mm off center, pressed 0.1 mm down: {v:.2f} mm^3 of the ring in its way")
    print("no overlaps" if not bad else f"{bad} fault(s)")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main(sys.argv[1])
