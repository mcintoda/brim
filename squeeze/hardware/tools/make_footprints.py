#!/usr/bin/env python3
"""Write the project footprints into Squeeze.pretty (KiCad 7 format).

ESP32-C3-MINI-1:

Pad geometry is taken from Espressif's official KiCad library (github.com/espressif/kicad-libraries,
footprints/Espressif.pretty/ESP32-C3-MINI-1.kicad_mod, which is KiCad 10 format and does not load in 7).
The numbers below are copied from that file; the module body is 13.2 x 16.6 mm, its antenna in the top 5.4 mm.

Wire_1xN_*: through-hole pads for hand-soldered wires (servo, LED).

    python3 squeeze/hardware/tools/make_footprints.py
"""
import os

LIB = os.path.join(os.path.dirname(__file__), "..", "kicad", "Squeeze.pretty")
OUT = os.path.join(LIB, "ESP32-C3-MINI-1.kicad_mod")

pads = []
for i in range(11):                                   # 1..11 left, 25..35 right (0.4 x 0.8, rotated)
    pads.append((str(1 + i), -5.9, -1.3 + 0.8 * i, 0.8, 0.4))
    pads.append((str(25 + i), 5.9, 6.7 - 0.8 * i, 0.8, 0.4))
for i in range(13):                                   # 12..24 bottom, 36..48 top
    pads.append((str(12 + i), -4.8 + 0.8 * i, 7.6, 0.4, 0.8))
    pads.append((str(36 + i), 4.8 - 0.8 * i, -2.2, 0.4, 0.8))
for x in (-1.975, 0.0, 1.975):                        # 49: 3 x 3 grid of 1.45 mm GND pads
    for y in (0.725, 2.7, 4.675):
        pads.append(("49", x, y, 1.45, 1.45))
for n, x, y in (("50", 5.95, -2.25), ("51", 5.95, 7.65), ("52", -5.95, 7.65), ("53", -5.95, -2.25)):
    pads.append((n, x, y, 0.7, 0.7))


def line(x0, y0, x1, y1, layer, w):
    return f'  (fp_line (start {x0} {y0}) (end {x1} {y1}) (stroke (width {w}) (type solid)) (layer "{layer}"))\n'


def rect(x0, y0, x1, y1, layer, w):
    return "".join(line(*a, layer, w) for a in ((x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)))


s = ['(footprint "ESP32-C3-MINI-1" (version 20221018) (generator pcbnew)\n  (layer "F.Cu")\n',
     '  (descr "ESP32-C3-MINI-1, antenna on the module, 13.2 x 16.6 mm; pads from Espressif kicad-libraries")\n',
     '  (attr smd)\n',
     '  (fp_text reference "REF**" (at 0 -9.4) (layer "F.SilkS") (effects (font (size 0.8 0.8) (thickness 0.12))))\n',
     '  (fp_text value "ESP32-C3-MINI-1" (at 0 9.4) (layer "F.Fab") (effects (font (size 0.8 0.8) (thickness 0.12))))\n',
     rect(-6.6, -8.3, 6.6, 8.3, "F.Fab", 0.1), line(-6.6, -2.9, 6.6, -2.9, "F.Fab", 0.1), rect(-6.85, -8.55, 6.85, 8.55, "F.CrtYd", 0.05),
     line(-6.7, -8.4, -6.7, -3.0, "F.SilkS", 0.12), line(-6.7, -8.4, 6.7, -8.4, "F.SilkS", 0.12), line(6.7, -8.4, 6.7, -3.0, "F.SilkS", 0.12),
     '  (fp_circle (center -6.9 -1.3) (end -6.75 -1.3) (stroke (width 0.3) (type solid)) (fill solid) (layer "F.SilkS"))\n']
for n, x, y, w, h in pads:
    s.append(f'  (pad "{n}" smd rect (at {x:.4g} {y:.4g}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask"))\n')
s.append(")\n")
open(OUT, "w").write("".join(s))
print("wrote", os.path.relpath(OUT), len(pads), "pads")


WIRES = [  # (name, pins, pitch, drill, pad)
    ("Wire_1x03_P2.2mm_D0.9mm", 3, 2.2, 0.9, 1.5),    # servo
    ("Wire_1x04_P1.6mm_D0.6mm", 4, 1.6, 0.6, 1.2),    # LED tab
]
for name, n, pitch, drill, pad in WIRES:
    x0 = -(n - 1) * pitch / 2
    w = (n - 1) * pitch + pad
    s = [f'(footprint "{name}" (version 20221018) (generator pcbnew)\n  (layer "F.Cu")\n',
         f'  (descr "{n} through-hole pads for hand-soldered wires, pitch {pitch} mm, drill {drill} mm")\n',
         '  (attr through_hole exclude_from_pos_files exclude_from_bom)\n',
         f'  (fp_text reference "REF**" (at 0 {-pad / 2 - 0.8:.2f}) (layer "F.SilkS") hide (effects (font (size 0.5 0.5) (thickness 0.08))))\n',
         f'  (fp_text value "{name}" (at 0 {pad / 2 + 0.8:.2f}) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))\n',
         rect(-w / 2 - 0.25, -pad / 2 - 0.25, w / 2 + 0.25, pad / 2 + 0.25, "F.CrtYd", 0.05)]
    for i in range(n):
        shape = "rect" if i == 0 else "circle"
        s.append(f'  (pad "{i + 1}" thru_hole {shape} (at {x0 + i * pitch:.3f} 0) (size {pad} {pad}) (drill {drill}) '
                 f'(layers "*.Cu" "*.Mask"))\n')
    s.append(")\n")
    open(os.path.join(LIB, name + ".kicad_mod"), "w").write("".join(s))
print("wire pad footprints:", ", ".join(w[0] for w in WIRES))

# Bosch BMP581 (BST-BMP581-DS004-13, figures 23, 30 and section 8.2), top view: 10 pads of 0.25 x 0.275 mm, land +0.025
# on each side. Bosch asks for no copper, vias or solder mask under the sensor: rule areas + mask window.
_q = 0.7625
bmp = [("1", .25, -_q, 0), ("2", -.25, -_q, 0), ("3", -_q, -.5, 1), ("4", -_q, 0, 1), ("5", -_q, .5, 1),
       ("6", -.25, _q, 0), ("7", .25, _q, 0), ("8", _q, .5, 1), ("9", _q, 0, 1), ("10", _q, -.5, 1)]
s = ['(footprint "Bosch_LGA-10_2x2mm_BMP581" (version 20221018) (generator make_footprints) (layer "F.Cu")',
     '  (attr smd allow_soldermask_bridges)',
     '  (fp_text reference "REF**" (at 0 -2) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))',
     '  (fp_text value "BMP581" (at 0 2) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))',
     '  (fp_rect (start -1 -1) (end 1 1) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))',
     '  (fp_rect (start -1.25 -1.25) (end 1.25 1.25) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))',
     '  (fp_poly (pts (xy 0.95 -1.2) (xy 1.45 -1.2) (xy 1.2 -0.95)) (stroke (width 0.1) (type solid)) (fill solid) (layer "F.SilkS"))',
     '  (fp_rect (start -1.02 -1.02) (end 1.02 1.02) (stroke (width 0) (type solid)) (fill solid) (layer "F.Mask"))']
for n, x, y, side in bmp:
    w, h = (0.325, 0.30) if side else (0.30, 0.325)
    s.append(f'  (pad "{n}" smd rect (at {x} {y}) (size {w} {h}) (layers "F.Cu" "F.Paste" "F.Mask"))')
for r, tr, pour in ((0.5, "not_allowed", "not_allowed"), (1.0, "allowed", "not_allowed")):   # tracks reach the pads only
    s.append(f'  (zone (net 0) (net_name "") (layer "F.Cu") (hatch edge 0.5) (connect_pads (clearance 0)) (min_thickness 0.1)'
             f' (keepout (tracks {tr}) (vias not_allowed) (pads allowed) (copperpour {pour}) (footprints allowed))'
             f' (fill (thermal_gap 0.5) (thermal_bridge_width 0.5))'
             f' (polygon (pts (xy {-r} {-r}) (xy {r} {-r}) (xy {r} {r}) (xy {-r} {r}))))')
s.append(')')
open(os.path.join(LIB, "Bosch_LGA-10_2x2mm_BMP581.kicad_mod"), "w").write("\n".join(s) + "\n")

# USB-C socket, upright, HRO TYPE-C-31-E-17 (drawing rev A, "recommended PCB layout (top view)"; the same numbers as JLC's own footprint)
s = ['(footprint "USB_C_HRO_TYPE-C-31-E-17" (version 20221018) (generator make_footprints) (layer "F.Cu")',
     '  (descr "HRO TYPE-C-31-E-17, upright USB-C socket with sealing ring, 9.7 x 4.2 mm, 6.0 mm high")', '  (attr smd)',
     '  (fp_text reference "REF**" (at 0 -3.4) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))',
     '  (fp_text value "TYPE-C-31-E-17" (at 0 3.4) (layer "F.Fab") (effects (font (size 0.5 0.5) (thickness 0.08))))',
     '  (fp_rect (start -4.85 -2.1) (end 4.85 2.1) (stroke (width 0.1) (type solid)) (fill none) (layer "F.Fab"))',
     '  (fp_rect (start -5.2 -2.85) (end 5.2 2.85) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))']
for sx in (-1, 1):
    s.append(f'  (fp_line (start {sx * 4.98} -1.2) (end {sx * 4.98} 1.2) (stroke (width 0.15) (type solid)) (layer "F.SilkS"))')
for row, y, names in (("A", -0.805, (1, 4, 5, 6, 7, 8, 9, 12)), ("B", 0.805, (12, 9, 8, 7, 6, 5, 4, 1))):
    for n, x in zip(names, (-2.75, -1.25, -0.75, -0.25, 0.25, 0.75, 1.25, 2.75)):
        s.append(f'  (pad "{row}{n}" smd rect (at {x} {y}) (size 0.3 0.69) (layers "F.Cu" "F.Paste" "F.Mask"))')
for x in (-2.29, 2.29):
    for y in (-2.075, 2.075):
        s.append(f'  (pad "S1" smd rect (at {x} {y}) (size 0.6 1.02) (layers "F.Cu" "F.Paste" "F.Mask"))')
s.append('  (pad "" np_thru_hole circle (at -3.75 0) (size 0.5 0.5) (drill 0.5) (layers "*.Cu" "*.Mask"))')
s.append('  (pad "" np_thru_hole oval (at 3.75 0) (size 0.7 0.5) (drill oval 0.7 0.5) (layers "*.Cu" "*.Mask"))')
s.append(')')
open(os.path.join(LIB, "USB_C_HRO_TYPE-C-31-E-17.kicad_mod"), "w").write("\n".join(s) + "\n")
