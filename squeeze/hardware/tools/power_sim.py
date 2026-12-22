#!/usr/bin/env python3
"""Does the servo's start pull the battery down far enough to restart the ESP32? 20 000 random units per battery level.

A servo starting (or stalled) draws its stall current for tens of ms, far longer than the capacitors can help (22 uF at
1 A: 0.02 ms/V), so each case is a steady state: cell -> resistance -> boost converter (a constant-power load: the lower the
battery sags, the more current it draws) and 3.3 V regulator -> ESP32. Figures: TPS61023, RT9080, ESP32-C3-MINI-1U
datasheets; servo and cell ranges are assumptions (neither has a real datasheet): measure at bring-up.

    python3 power_sim.py [--tx MA] [--n 20000]
"""
import argparse

import numpy as np

BROWNOUT = 2.51                       # V, ESP-IDF level 7 on the C3 (CONFIG_ESP_BROWNOUT_DET_LVL)
ap = argparse.ArgumentParser()
ap.add_argument("--tx", type=float, default=350, help="ESP32 current while sending, mA (350 at 20.5 dBm)")
ap.add_argument("--n", type=int, default=20000)
a = ap.parse_args()


def units(n, rng, cold):
    u = rng.uniform
    return dict(r=u(0.18, 0.40, n) * (u(1.5, 2.2, n) if cold else 1),    # cell (DC) + protection board + wires
                stall=u(0.6, 1.1, n), eff=u(0.84, 0.91, n), ilim=u(2.7, 4.2, n) + 0.4,   # valley limit + half the ripple
                ron=u(0.45, 0.88, n), bo=BROWNOUT + rng.normal(0, 0.04, n), adc=rng.normal(0, 0.02, n))


def sag(mv, p, i33):
    """3.3 V rail and battery current with the servo stalled, the firmware reading `mv` at rest."""
    r = p["r"]
    voc = mv / 1000 + p["adc"] + 0.09 * r         # it was read awake, radio on: ~90 mA
    v = voc - r * i33
    for _ in range(200):                          # damped iteration; ends at the current limit when it collapses
        i = np.minimum(5.0 * p["stall"] / p["eff"] / np.maximum(v, 0.5), p["ilim"]) + i33
        v += 0.2 * (np.maximum(voc - r * i, 0.3) - v)
    return np.minimum(3.3, v - p["ron"] * i33), i


if __name__ == "__main__":
    print(f"radio sending: {a.tx:.0f} mA. Share of units that restart when the servo starts, by battery reading at rest")
    print("   mV | 20 C, radio listening | 20 C, sending | 5 C, listening | 5 C, sending | battery current, median / 99 %")
    for mv in (3400, 3450, 3500, 3550, 3600, 3650, 3700, 3800, 3950):
        row, cur = [], None
        for cold in (False, True):
            p = units(a.n, np.random.default_rng(1), cold)
            for i33 in (0.090, a.tx / 1000):
                v33, i = sag(mv, p, i33)
                row.append(f"{100 * np.mean(v33 < p['bo']):6.1f} %")
                cur = i if cur is None else cur
        print(f" {mv} | {row[0]:>21} | {row[1]:>13} | {row[2]:>14} | {row[3]:>12} | {np.median(cur):.1f} / {np.percentile(cur, 99):.1f} A")
