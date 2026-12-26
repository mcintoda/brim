#!/usr/bin/env python3
"""Hand estimate for the balloon version: how much of a squeeze the sensor sees, and how long the air lasts.
A cylinder of radius R and length L under a wall of stiffness Et (N/mm) grows by dV = 2 pi R L * R^2/Et * dP.
That growth takes pressure away from the squeeze. The ends and the hand's own support are left out."""
import math
R, L = 22.0, 55.0                 # mm, pumped section and height above the base's groove
AIR = 47.6 + 8.0                  # cm3: inside (CAD) + about 1 mm of lift all round
P0 = 101.3                        # kPa
SQUEEZE = 0.51                    # cm3: 0.6 mm over half the plates (design.md section 3)
LATEX = 1.0 * 0.25                # N/mm: 1 MPa x 0.25 mm
print("cover                        wall N/mm  rise from a medium squeeze (starts at 150 Pa)")
for name, et in (("balloon alone", LATEX), ("stretchy sock over it", LATEX + 0.3),
                 ("woven cotton cover, slack weave", 5.0), ("woven cotton cover, tight weave", 20.0)):
    wall = 2 * math.pi * R * L * R * R / et / 1e3 * 1e-3      # cm3 per kPa
    print(f"{name:32s} {et:5.2f}  {1000 * SQUEEZE / (AIR / P0 + wall):6.0f} Pa")
for kpa in (1, 2, 3):
    print(f"pumped to {kpa} kPa: skin tension {kpa * 1e-3 * R:.3f} N/mm, lift on the ring {kpa * 1e-3 * math.pi * 21 ** 2:.1f} N")
perm = 10e-10                     # cm3 cm / (cm2 s cmHg), air through natural rubber, rough
print("lost through the latex at 2 kPa: %.1f cm3 a day" % (perm * 80 * 1.5 / 0.025 * 86400))
