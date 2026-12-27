#!/usr/bin/env python3
"""brim v2 enclosure: fixes found after the v1 parts were ordered (README.md in this folder).

Same generator as v1 (hardware/mech/enclosure.py), with only the values below changed.

    python3 hardware/v2/build.py   ->  hardware/v2/out/{cup,plug,bracket}.step, .stl, and the fit check
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mech"))
import cadquery as cq  # noqa: E402
import brand  # noqa: E402
import enclosure as E  # noqa: E402
import fit_and_render as F  # noqa: E402

E.COIL_PAD_T = E.COIL_GAP - E.COIL_T    # 0.26 mm raised pad behind the coil: the foam is squeezed to 1.25 mm without a shim
E.SHIM_T = 0.0
E.KEY_Y = (11.0, 61.0)                  # keyholes 50 mm apart (v1: 36), for 40 mm cups
E.KEY_SIDE = (1, -1)                    # sideways slots, one each way: lifting brim out can't slide the bracket off its cups
E.DRAIN_Y = (31.0, 41.0)                # drain windows between the keyholes (v1: the upper one cut into a keyhole pocket)
E.BR_CORNER = 1.0                       # v1: 3 mm left a 0.5 mm sliver where the side wall meets the plate
brand.RING_Y = 68.0                     # Qi ring over the coil center (v1: 2 mm low)
brand.RATING_Y = 92.0                   # rating line back on the plug (v1: off the end of the shorter case)

brand.RATING = "Li-ion 3.7 V 320 mAh   rev C"   # no IP68 until units pass the leak test

# weak spots and leak path found in the 2026-12-27 check of the ordered parts
E.T_BACK = 2.0                          # v1: 1.5. Room for the seal lip and screws below, and for deeper lettering
E.DEPTH = E.T_FRONT + E.STACK + E.T_BACK
E.PLUG_CLR, E.GLAND_DEPTH = 0.20, 0.95  # v1: 0.10, 1.05. More room for print error, same O-ring squeeze when centered
E.GLAND_W = 2.0                         # v1: 2.3
E.SKIRT_Z0 = E.DEPTH - 7.1
E.GROOVE_Z0 = E.SKIRT_Z0 + 0.9          # lip under the O-ring: v1 0.6
E.SCREW_Z = E.DEPTH - 2.8               # v1: 2.1, which left 0.1 mm between the screw head recess and the edge
E.SCREW_Y = (-40.0, 30.0)               # lower pair clear of the coil
E.SCREW_BOSS = 5.0                      # screw holes end in solid plastic (v1: open into the case)
brand.GRIP_Z_END = 5.0                  # grip grooves stay clear of the screw heads
BACK_DEBOSS = 0.5                       # lettering depth on the back (v1: 0.35)
brand.FONT_SMALL = brand.FONT_LOGO      # bold small text


def make_plug():
    old, brand.DEBOSS = brand.DEBOSS, BACK_DEBOSS
    try:
        return E.make_plug()
    finally:
        brand.DEBOSS = old


CUP_PRESSED = 47.0                      # estimate: a 40 mm cup pressed on (one 30 mm listing gives 35)


def main():
    out = os.path.join(HERE, "out")
    os.makedirs(out, exist_ok=True)
    made = {"cup": E.make_cup(), "plug": make_plug(), "bracket": E.make_bracket()}
    for name, wp in made.items():
        cq.exporters.export(wp, os.path.join(out, f"{name}.step"))
        cq.exporters.export(wp, os.path.join(out, f"{name}.stl"), tolerance=0.02, angularTolerance=0.1)
        bb = wp.val().BoundingBox()
        print(f"{name}: {bb.xlen:.1f} x {bb.ylen:.1f} x {bb.zlen:.2f} mm, {wp.val().Volume() / 1000:.2f} cm3, "
              f"{wp.solids().size()} solid, valid {wp.val().isValid()}")
    bad = False
    inner = F.parts()
    pairs = [("cup", "plug", made["cup"], made["plug"]), ("cup", "bracket", made["cup"], made["bracket"]),
             ("plug", "bracket", made["plug"], made["bracket"])]
    pairs += [(n, s, p, made[s]) for n, p in inner.items() if n != "screws" for s in ("cup", "plug")]
    pairs += [("battery", "parts", inner["battery"], inner["parts"])]
    pairs += [("screws", n, inner["screws"], p) for n, p in inner.items() if n != "screws"]
    for a, b, pa, pb in pairs:
        v = F.vol(pa, pb)
        bad |= v > 1e-3
        if v > 1e-3:
            print(f"OVERLAP {a} vs {b}: {v:.3f} mm3")
    bad |= not F.plug_checks(made["plug"])
    foam = E.FOAM_NOM
    print(f"foam {E.FOAM_FREE} -> {foam:.2f} mm ({1 - foam / E.FOAM_FREE:.0%}), swollen cell {E.FOAM_SWOLLEN:.2f} mm "
          f"({1 - E.FOAM_SWOLLEN / E.FOAM_FREE:.0%}, limit 50 %)")
    gap = E.KEY_Y[1] - E.KEY_Y[0] - CUP_PRESSED
    pocket = (E.KEY_HEAD_D + 1) / 2
    clear = min(E.DRAIN_Y[0] - 2.5 - (E.KEY_Y[0] + pocket), E.KEY_Y[1] - pocket - (E.DRAIN_Y[1] + 2.5))
    print(f"gap between pressed 40 mm cups {gap:.1f} mm; drain window to keyhole pocket {clear:.2f} mm")
    bad |= gap <= 0 or clear < 2
    print("FIT CHECK", "FAILED" if bad else "ok: no overlaps")
    return not bad


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
