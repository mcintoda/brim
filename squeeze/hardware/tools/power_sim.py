#!/usr/bin/env python3
"""Does the servo pull the 5 V input down far enough to restart the ESP32? 20 000 random units per cable.

A servo starting (or stalled) draws its stall current for tens of ms, far longer than the capacitors can help, so each case
is a steady state: USB source -> cable, contacts, fuse -> 5 V rail -> 3.3 V regulator -> ESP32, and -> load switch ->
servo. Taken from datasheets: TLV767 (1.4 V dropout at most at 1 A), TPS22810 (79 mohm), ESP32-C3-MINI-1U. The servo's
current and the source's sag are assumptions: measure at bring-up (docs/design.md section 9).

    python3 power_sim.py [--tx MA] [--n 20000]
"""
import argparse

import numpy as np

BROWNOUT = 2.51                       # V, ESP-IDF level 7 on the C3 (CONFIG_ESP_BROWNOUT_DET_LVL)
CABLES = (("1 m, 20 AWG power wires", 0.07), ("1 m, 24 AWG", 0.17), ("2 m, 24 AWG", 0.34), ("2 m, 28 AWG (thin)", 0.85),
          ("3 m, 28 AWG", 1.28), ("very bad", 2.0))          # copper, out and back

ap = argparse.ArgumentParser()
ap.add_argument("--tx", type=float, default=350, help="ESP32 current while sending, mA (350 at 20.5 dBm)")
ap.add_argument("--n", type=int, default=20000)
a = ap.parse_args()

if __name__ == "__main__":
    u = np.random.default_rng(1).uniform
    n = a.n
    print(f"radio sending ({a.tx:.0f} mA) while the servo starts, source set to 4.75-5.25 V")
    print(f"{'cable':>26} | ohm  | 5 V rail, median / worst 1 % | restarts | input current, median / 99 %")
    for name, r_cable in CABLES:
        src, sag = u(4.75, 5.25, n), u(0.02, 0.10, n)         # source: set point, and V lost per A inside it
        r = r_cable + u(0.06, 0.20, n) + sag                  # + four USB contacts, 15 cm tail (rev B; none now), solder, fuse (up to 50 mohm)
        stall = u(0.6, 1.1, n) / 5.0                          # A per V: a stalled motor is a resistor
        i33 = a.tx / 1000 + 0.03                              # + LED
        v = (src - r * i33) / (1 + r * stall)
        i = i33 + stall * v
        v33 = np.minimum(3.3, v - (0.3 + 1.4 * i33))
        print(f"{name:>26} | {r_cable:.2f} | {np.median(v):13.2f} / {np.percentile(v, 1):.2f} V      | {100 * np.mean(v33 < BROWNOUT):5.1f} % |"
              f" {np.median(i):.2f} / {np.percentile(i, 99):.2f} A")
