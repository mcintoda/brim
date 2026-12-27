#!/usr/bin/env python3
"""Waveforms and timing of every digital line on the board, simulated with ngspice (apt install ngspice).

    python3 squeeze/hardware/tools/timing_sim.py [--plot]      (exit 1 on any FAIL; --plot writes docs/img/timing.png)

The I2C and USB runs drive real bit patterns through the board's resistors, protectors and track capacitance, then decode
and measure what arrives. Resistor values come from parts.py and the I2C clock from firmware/main/board.h, with the
register arithmetic of ESP-IDF v5.3.6 (i2c_ll_master_cal_bus_clk, ledc_calculate_divisor).

Limits: INA232 (TI SBOSAA2, fast mode), BMP581 (standard I2C fast mode), ESP32-C3-MINI-1 v2.3 (tables 4-2, 4-6, 6-3),
USB 2.0 chapter 7 (full speed). Marked "est." = assumed here: pin and track capacitance, driver resistance, cable, slave delay.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parts as PT  # noqa: E402

BY = {p["ref"]: p for p in PT.PARTS}
rows, PLOT = [], {}


def val(ref):
    m = re.match(r"([\d.]+)\s*(k|nF|uF|m)?", BY[ref]["value"])
    return float(m.group(1)) * {"k": 1e3, "nF": 1e-9, "uF": 1e-6, "m": 1e-3, None: 1}[m.group(2)]


def note(name, detail):
    rows.append(("note", name, detail))


def check(name, ok, detail):
    rows.append(("PASS" if ok else "FAIL", name, detail))


def spice(net, t_stop, step, nodes):
    """Run a transient; returns t and one array per node."""
    with tempfile.TemporaryDirectory() as d:
        out = os.path.join(d, "o.txt")
        open(os.path.join(d, "n.cir"), "w").write(
            "* squeeze\n" + net + f"\n.options reltol=1e-3 method=gear\n.control\nset wr_singlescale\ntran {step} {t_stop} 0 {step} uic\n"
            f"wrdata {out} {' '.join(f'v({n})' for n in nodes)}\nquit\n.endc\n.end\n")
        r = subprocess.run(["ngspice", "-b", os.path.join(d, "n.cir")], capture_output=True, text=True, timeout=120)
        if not os.path.exists(out):
            sys.exit("ngspice failed:\n" + r.stdout[-1500:] + r.stderr[-1500:])
        a = np.loadtxt(out)
    return a[:, 0], [a[:, i + 1] for i in range(len(nodes))]


def pwl(ts, vs, edge):
    p, last = [f"0 {vs[0]}"], vs[0]
    for t, v in zip(ts[1:], vs[1:]):
        if v != last:
            p += [f"{t:.6g} {last}", f"{t + edge:.6g} {v}"]
            last = v
    return "PWL(" + " ".join(p) + ")"


def cross(t, v, level, rising):
    a, b = v[:-1], v[1:]
    i = np.where((a < level) & (b >= level) if rising else (a > level) & (b <= level))[0]
    return t[i] + (level - v[i]) / (v[i + 1] - v[i]) * (t[i + 1] - t[i])


# ------------------------------------------------------------------ 1. I2C
VDD = 3.3
I2C_HZ = int(re.search(r"#define I2C_HZ\s+(\d+)", open(os.path.join(HERE, "../../firmware/main/board.h")).read()).group(1))


def idf(hz, src=40e6):
    """i2c_ll_master_cal_bus_clk + i2c_ll_master_set_bus_timing, in seconds. XTAL clock."""
    div = int(src // (hz * 1024)) + 1
    half = int(src / div // hz // 2)
    c = div / src
    return dict(low=half * c, high=half * c, hold=(half // 4) * c, setup=half * c, start=half * c)


def i2c_waves(hz, addr, reg, data):
    """Open-drain switches (1 = pulled low) of a register read: S addr+W reg Sr addr+R data... P. The master follows idf();
    a chip changes SDA at the latest moment allowed (0.9 us after SCL falls, est.)."""
    k = idf(hz)
    m, s, c = [(0.0, 0)], [(0.0, 0)], [(0.0, 0)]
    t = 2e-6
    m.append((t, 1))                                         # START
    t += k["start"]

    def byte(b, by_slave, ack):
        nonlocal t
        for i in range(9):
            c.append((t, 1))                                 # SCL falls
            bit = (b >> (7 - i)) & 1 if i < 8 else ack
            who = by_slave if i < 8 else not by_slave
            m.append((t + k["hold"], 0 if who else 1 - bit))
            s.append((t + 0.9e-6, (1 - bit) if who else 0))
            t += k["low"]
            c.append((t, 0))
            t += k["high"]

    byte(addr << 1, False, 0)
    byte(reg, False, 0)
    c.append((t, 1)); m.append((t + k["hold"], 0)); s.append((t + .9e-6, 0)); t += k["low"]     # repeated START
    c.append((t, 0)); t += k["setup"]
    m.append((t, 1)); t += k["start"]
    byte(addr << 1 | 1, False, 0)
    for i, b in enumerate(data):
        byte(b, True, 1 if i == len(data) - 1 else 0)        # the master acknowledges all but the last
    c.append((t, 1)); m.append((t + k["hold"], 1)); s.append((t + .9e-6, 0)); t += k["low"]     # STOP
    c.append((t, 0)); t += k["setup"]
    m.append((t, 0)); t += 3e-6
    return m, s, c, t


def i2c_run(hz, cap, addr=0x46, reg=0x20, data=(0x5A, 0xC3, 0x18), rp=None):
    m, s, c, T = i2c_waves(hz, addr, reg, data)
    drv = "\n".join(f"V{n} g{n} 0 {pwl(*zip(*w), 5e-9)}\nS{n} {b} 0 g{n} 0 od" for n, w, b in (("m", m, "sda"), ("s", s, "sda"), ("c", c, "scl")))
    net = (f"Vd vdd 0 {VDD}\nR6 vdd sda {rp or val('R6')}\nR7 vdd scl {rp or val('R7')}\nC1 sda 0 {cap} ic={VDD}\nC2 scl 0 {cap} ic={VDD}\n"
           f"{drv}\n.model od sw(vt=0.5 vh=0.1 ron=40 roff=100meg)")
    t, (sda, scl) = spice(net, T, 5e-9, ("sda", "scl"))
    lo, hi = 0.3 * VDD, 0.7 * VDD
    up, dn = cross(t, scl, hi, True), cross(t, scl, lo, False)
    r = {"rise": max((cross(t, scl, hi, True) - cross(t, scl, lo, True)).max(), (cross(t, sda, hi, True) - cross(t, sda, lo, True)).max())}
    r["low"] = min(up[up > d][0] - d for d in dn) - 0            # lows end when the line is high again ...
    r["low"] = min(cross(t, scl, lo, True)[cross(t, scl, lo, True) > d][0] - d for d in dn)   # ... strictly: 30 % to 30 %
    fall = cross(t, scl, hi, False)
    r["high"] = min(f - up[up < f][-1] for f in fall if (up < f).any())
    # decode: START/STOP while SCL is high, bits sampled in the middle of the high time, set-up and hold around it
    H = scl > hi
    ds, conds = np.diff((sda > (hi + lo) / 2).astype(int)), []
    for i in np.where(ds)[0]:
        if H[i] and H[i + 1]:
            conds.append((t[i], "P" if ds[i] > 0 else "S"))
    r["conds"] = "".join(x for _, x in conds)
    edges = np.sort(np.concatenate([cross(t, sda, lo, False), cross(t, sda, hi, True), cross(t, sda, hi, False), cross(t, sda, lo, True)]))
    ct = np.array([x for x, _ in conds])
    bits, su, hd = [], [], []
    for u in up:
        f = fall[fall > u]
        if not len(f) or ((ct > u) & (ct < f[0])).any():
            continue
        bits.append(int(np.interp((u + f[0]) / 2, t, sda) > VDD / 2))
        if (edges < u).any(): su.append(u - edges[edges < u][-1])
        after = edges[edges > f[0]]
        if len(after): hd.append(after[0] - cross(t, scl, lo, False)[cross(t, scl, lo, False) > u][0])
    r["setup"], r["hold"] = min(su), min(hd)
    r["bytes"] = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 8, 9)]
    r["acks"] = [bits[i + 8] for i in range(0, len(bits) - 8, 9)]
    r["want"] = [addr << 1, reg, addr << 1 | 1, *data]
    r["t"], r["sda"], r["scl"], r["T"] = t, sda, scl, T
    return r


def i2c_ok(r):
    return dict(low=r["low"] >= 1.3e-6, high=r["high"] >= 0.6e-6, setup=r["setup"] >= 100e-9, hold=r["hold"] >= 10e-9, rise=r["rise"] <= 300e-9,
                data=r["bytes"] == r["want"] and r["conds"] == "SSP" and r["acks"] == [0] * (len(r["want"]) - 1) + [1])


def i2c():
    # ESP32 + BMP581 + INA232 pins ~12 pF, 63 mm of 0.2 mm track over ground ~8 pF, vias: ~20 pF est. Tried from 10 to 50 pF
    for cap in (10e-12, 20e-12, 50e-12):
        r = i2c_run(I2C_HZ, cap)
        ok = i2c_ok(r)
        check(f"I2C at {I2C_HZ // 1000} kHz, {cap * 1e12:.0f} pF per wire", all(ok.values()),
              f"low {r['low'] * 1e6:.2f} (>= 1.30), high {r['high'] * 1e6:.2f} (>= 0.60), rise {r['rise'] * 1e6:.2f} (<= 0.30), data set-up {r['setup'] * 1e6:.2f} (>= 0.10), "
              f"hold {r['hold'] * 1e6:.2f} us (>= 0.01); decoded {' '.join(f'{b:02X}' for b in r['bytes'])}" + ("" if all(ok.values()) else f"  WRONG: {[k for k, v in ok.items() if not v]}"))
        if cap == 20e-12: PLOT["i2c"] = r
    r = i2c_run(I2C_HZ, 20e-12, 0x40, 0x01, (0x0F, 0xA0))
    check("I2C read of the current monitor", all(i2c_ok(r).values()), f"decoded {' '.join(f'{b:02X}' for b in r['bytes'])}, {r['T'] * 1e6:.0f} us")
    old = i2c_run(400000, 20e-12)
    print(f"for comparison, 400 kHz: SCL low {old['low'] * 1e6:.2f} us, data set-up {old['setup'] * 1e6:.2f} us: "
          + ("within the limits" if all(i2c_ok(old).values()) else "breaks " + ", ".join(k for k, v in i2c_ok(old).items() if not v)))
    sink = (VDD + 0.1 - 0.4) / (val("R6") * 0.99) * 1e3
    check("I2C pull-up strength", sink <= 3.0, f"{sink:.2f} mA to pull a wire down to 0.4 V (every chip can sink 3 mA)")


# ------------------------------------------------------------------ 2. USB full speed, 12 Mbit/s
BIT = 1 / 12e6


def usb_bits():
    """SYNC, then a payload with long runs of ones (bit stuffing) and zeros (fastest edges); NRZI."""
    rng = np.random.default_rng(3)
    raw = [0, 0, 0, 0, 0, 0, 0, 1] + [1] * 12 + [0] * 12 + list(rng.integers(0, 2, 160))
    out, ones, lvl = [1, 1], 0, 1
    for b in raw:
        for x in ([b, 0] if b and ones == 5 else [b]):
            ones = ones + 1 if x else 0
            lvl = lvl if x else 1 - lvl
            out.append(lvl)
    return out


def usb_run(cable, rdrv, edge, up=True, chost=20e-12):
    """up: device to computer; else computer to device. Cable: two 45 ohm lines, 5.2 ns/m, with copper loss."""
    b = usb_bits()
    ts = [i * BIT for i in range(len(b))]
    p, n = [3.3 * x for x in b], [3.3 * (1 - x) for x in b]
    T = len(b) * BIT
    rs = val("R20")
    ctvs, cpad = 12e-12 + 2e-12, 8e-12                       # D2/D3 + socket + track; ESP32 pad (est.)
    net, zc = "", 45
    for q, w in (("p", p), ("n", n)):
        src, dst = ("d", "h") if up else ("h", "d")
        net += f"V{q} s{q} 0 {pwl(ts, w, edge)}\n"
        # device side: pad - 22 ohm - protector - cable; host side: driver or receiver, 15k to ground
        net += f"Rs{q} pad{q} con{q} {rs}\nCt{q} con{q} 0 {ctvs}\nCp{q} pad{q} 0 {cpad}\nRl{q} con{q} c2{q} {0.12 * cable + 0.03}\n"
        net += f"T{q} c2{q} 0 host{q} 0 z0={zc} td={5.2e-9 * cable}\nCh{q} host{q} 0 {chost}\nRh{q} host{q} 0 15k\n"
        net += f"Rd{q} s{q} {'pad' if up else 'host'}{q} {rdrv}\n"
    net += "Rpu vdd padp 1.5k\nVdd vdd 0 3.3\n"
    a = ("hostp", "hostn") if up else ("padp", "padn")
    t, (vp, vn) = spice(net, T, 0.25e-9, a)
    d = vp - vn
    keep = t > 6 * BIT
    z = np.sort(np.concatenate([cross(t, d, 0, True), cross(t, d, 0, False)])); z = z[z > 5 * BIT]
    ph = (z % BIT) / BIT
    mid = np.angle(np.exp(2j * np.pi * ph).mean()) / 2 / np.pi
    jit = (ph - mid + 0.5) % 1 - 0.5
    delay = (mid % 1) * BIT + round(((5.2e-9 * cable + 5e-9) - (mid % 1) * BIT) / BIT) * BIT
    smp = np.array([(i + 0.5) * BIT + delay for i in range(6, len(b) - 1)])
    got = (np.interp(smp, t, d) > 0).astype(int)
    err = int((got != np.array(b[6:len(b) - 1])).sum())
    eye = np.abs(np.interp(smp, t, d)).min()
    vx = np.interp(z, t, (vp + vn) / 2)
    amp = 0.9 * 3.0
    r = lambda lo, hi, up_: np.median((cross(t, vp, hi, True)[:20] - cross(t, vp, lo, True)[:20]))  # noqa: E731
    return dict(err=err, n=len(smp), jit=np.ptp(jit) * BIT, eye=eye, vx=(vx.min(), vx.max()), peak=max(vp[keep].max(), vn[keep].max()),
                low=min(vp[keep].min(), vn[keep].min()), rise=r(0.33, 2.97, 1), t=t, d=d, delay=delay, amp=amp)


def usb():
    for up in (True, False):
        who = "ESP32 to computer" if up else "computer to ESP32"
        worst = None
        for cable in (0.5, 2.0, 3.0):
            for rdrv in ((10, 25, 45) if up else (28, 44)):      # output resistance est.; a computer's port: 28-44 ohm by the standard
                for edge in ((2e-9, 8e-9) if up else (4e-9, 20e-9)):
                    r = usb_run(cable, rdrv, edge, up)
                    ok = r["err"] == 0 and r["eye"] > 0.4 and r["jit"] < 12e-9 and r["low"] > -1.0 and r["peak"] < 4.6
                    if worst is None or (ok, -r["jit"]) < (worst[0], -worst[1]["jit"]): worst = (ok, r, cable, rdrv, edge)
                    if up and (cable, rdrv, edge) == (2.0, 25, 8e-9): PLOT["usb"] = r
        ok, r, cable, rdrv, edge = worst
        check(f"USB data, {who}, 0.5 to 3 m of cable", ok,
              f"worst ({cable} m, {rdrv} ohm, {edge * 1e9:.0f} ns edges): {r['err']} wrong of {r['n']} bits, eye {r['eye']:.1f} V (needs 0.2), edges move {r['jit'] * 1e9:.1f} ns of 83 ns, "
              f"{r['low']:.1f} to {r['peak']:.1f} V at the receiver")


# ------------------------------------------------------------------ 3. power-up, reset, boot pins
def powerup():
    rr, cc = val("R30"), val("C32")
    worst = None
    for ramp in (0.05e-3, 0.5e-3, 3e-3):                      # how fast the 3.3 V comes up (regulator soft start, est.)
        for tol in ((0.99, 0.4), (1.0, 1.0), (1.01, 1.1)):    # C32: 1 uF X5R 0402 loses up to about 60 % with voltage, age and tolerance
            net = (f"V1 v33 0 PWL(0 0 1m 0 {1e-3 + ramp} 3.3)\nR30 v33 en {rr * tol[0]}\nC32 en 0 {cc * tol[1]} ic=0\nR31 v33 io2 10k\nC2 io2 0 10p ic=0\n"
                   "Rb v33 boot 45k\nCb boot 0 10p ic=0\n")
            t, (v, en, io2, boot) = spice(net, 60e-3, 10e-6, ("v33", "en", "io2", "boot"))
            t_ok, t_en = cross(t, v, 3.0, True)[0], cross(t, en, 0.75 * 3.3, True)[0]
            strap = max(cross(t, io2, 0.75 * 3.3, True)[0], cross(t, boot, 0.75 * 3.3, True)[0])
            x = (t_en - t_ok, t_en - strap)
            worst = x if worst is None else (min(worst[0], x[0]), min(worst[1], x[1]))
            if tol[1] == 1 and ramp == 0.5e-3: PLOT["pwr"] = (t, v, en, io2)
    check("Reset released after the 3.3 V is steady", worst[0] >= 50e-6, f"at least {worst[0] * 1e3:.1f} ms later (needs 0.05 ms), with C32 as low as 0.4 uF")
    check("Boot pins (GPIO2, 8, 9) high before the chip reads them", worst[1] >= 0, f"{worst[1] * 1e3:.1f} ms before; they stay high afterwards (needs 3 ms)")
    # Unplugged for a moment. 3.3 V rail: 20 uF, and C14 (10 uF) behind the regulator; the running chip draws 90 mA down to
    # its brownout level, then almost nothing (3 kohm, est.). The source is cut off first, then only the parts empty the capacitors.
    res = []
    for gap in (0.2e-3, 1e-3, 5e-3, 20e-3, 100e-3, 500e-3):
        t0, t1 = 60e-3, 60e-3 + gap
        net = (f"V1 src 0 3.3\nS1 src v33 ctl 0 sw1\nVc ctl 0 PWL(0 1 {t0} 1 {t0 + 1e-6} 0 {t1} 0 {t1 + 1e-6} 1)\n"
               f".model sw1 sw(vt=0.5 vh=0.1 ron=0.5 roff=100meg)\nC1 v33 0 30u ic=3.3\nR30 v33 en {rr}\nC32 en 0 {cc} ic=3.3\nD1 en v33 dd\n.model dd d(is=1e-9)\n"
               "Rl v33 0 3k\nB1 v33 0 I=0.09*max(0,min(1,(V(v33)-2.4)*10))\n")
        t, (v, en) = spice(net, t1 + 5e-3, 5e-6, ("v33", "en"))
        w = (t > t0) & (t < t1)
        res.append((gap, v[w].min(), en[w].min()))
    note("Unplugged for a moment", "; ".join(f"{g * 1e3:g} ms: 3.3 V falls to {v:.1f}, EN to {e:.1f}" for g, v, e in res)
         + ". EN alone (reset below 0.8 V) misses the short ones, so the chip's brownout detector (2.51 V, on in ESP-IDF by default) has to restart it")


# ------------------------------------------------------------------ 4. servo and LED pulses
def ledc(freq, bits, src=80e6):
    """ledc_calculate_divisor: 8 fractional bits."""
    d = int((src * 256 + freq * 2 ** bits / 2) // (freq * 2 ** bits))
    return d / 256, src * 256 / d / 2 ** bits


def pwm():
    hw = open(os.path.join(HERE, "../../firmware/main/hw.c")).read()
    d1, f1 = ledc(50, 14)
    d2, f2 = ledc(5000, 10)
    check("PWM clock dividers fit the hardware (1 to 1023)", all(1 < d < 1023 for d in (d1, d2)) and ".freq_hz = 50," in hw and ".freq_hz = 5000," in hw, f"servo {d1:.2f} -> {f1:.3f} Hz, LED {d2:.2f} -> {f2:.0f} Hz")
    step = 1e6 / 50 / 2 ** 14
    err = max(abs(round((500 + 1900 * a / 180) * 2 ** 14 / 20000) * 20000 / 2 ** 14 - (500 + 1900 * a / 180)) for a in np.arange(45, 136, 0.25))
    check("Servo pulse resolution", err < 2, f"steps of {step:.2f} us = {step / 1900 * 180:.2f} deg; rounding error at most {err:.2f} us")
    r11 = val("R11")
    worst = 0
    for cw in (30e-12, 300e-12):                              # servo wire 0.1 m and its input, est.
        net = f"V1 a 0 PWL(0 0 1u 0 1.005u 3.3 976u 3.3 976.005u 0)\nR0 a b 25\nR11 b s {r11}\nC1 s 0 {cw} ic=0\nR2 s 0 50k\n"
        t, (s,) = spice(net, 1000e-6, 0.05e-6, ("s",))
        w = cross(t, s, 1.65, False)[0] - cross(t, s, 1.65, True)[0]
        worst = max(worst, abs(w * 1e6 - 975))
    check("Servo pulse width at the servo", worst < 1, f"off by {worst:.2f} us at most; high level {s.max():.2f} V")
    # switching on: the servo's 5 V rises (4.7 V/ms, 0.2 ms delay) at any point of the 20 ms frame. The new width is latched at the next frame.
    rng = np.random.default_rng(1)
    ph = rng.uniform(0, 20e-3, 200000)
    first = 1000e-6                                           # 45 deg + one 12 deg step at most: ~1.0 ms
    cut = (ph + 1.2e-3 > 20e-3 + 0) & (ph + 1.2e-3 < 20e-3 + first)
    note("Servo's 5 V still rising during its first pulse", f"in {cut.mean() * 100:.0f} % of starts. It then sees one shortened pulse; the next one, 20 ms later, is right. At 600 deg/s that is a twitch of 12 deg at most, 0.2 mm at the plates")
    duty = lambda b, c: round(c / 255 * (0.03 + 0.97 * b * b) * 1023)  # noqa: E731
    lo = min(duty(0.10, 0x80), duty(0.12, 0x80), duty(0.15, 0x80))
    check("Faintest light: pulse long enough for the LED", lo * 1e6 / 5000 / 1024 > 0.5, f"{lo} of 1023 = {lo * 1e6 / 5000 / 1024:.1f} us; 5 kHz, no flicker to the eye")


# ------------------------------------------------------------------ 5. slow lines, loop budget, radio wake-up
def slow():
    tau = val("R4") * val("R5") / (val("R4") + val("R5")) * val("C24")
    check("5 V reading settles before it counts", 5 * tau < 0.4, f"time constant {tau * 1e3:.1f} ms; the firmware waits 400 ms after a push")
    dip = 4e-12 / val("C24") * 8 * 3.3                        # 4 pF sampling capacitor, est.
    at5 = dip * (val("R4") + val("R5")) / val("R5") * 1e3
    check("Reading the 5 V does not disturb it", at5 < 30, f"8 readings move the result by {at5:.1f} mV at most (the limits, 4.5 and 4.2 V, are 300 mV apart)")
    k = 1e6 / I2C_HZ
    t = {"pressure read": 60 + (3 + 9 * 6) * k, "current read": 60 + (3 + 9 * 5) * k, "radio send": 150 * 4, "calculations": 1000, "5 V reading (once a second)": 8 * 40}
    check("Main loop fits its 20 ms", sum(t.values()) < 10000, f"{sum(t.values()) / 1000:.1f} ms used at most (est.): " + ", ".join(f"{a} {b / 1000:.2f}" for a, b in t.items()))
    check("I2C wires in use", (t["pressure read"] + t["current read"]) / 20000 < 0.2, f"{(t['pressure read'] + t['current read']) / 200:.1f} % of the time")


def radio():
    """Waking a dozing partner: it listens 30 ms every 2 s (later 4 s); the caller sends every 20 ms for 5.5 s. Clocks and
    phases are random. Only matters without SQZ_STAY_AWAKE."""
    rng = np.random.default_rng(2)
    n = 100000
    out = []
    for period, loss in ((2.0, 0.0), (4.0, 0.0), (4.0, 0.1), (4.0, 0.3)):
        start, miss = rng.uniform(0, period, n), np.ones(n)
        for w in range(int(5.5 / 2) + 1):
            t0 = start + w * (period + 0.065)                 # + radio start 35 ms and the window itself
            k = np.floor((t0 + 0.028) / 0.02) - np.ceil(t0 / 0.02) + 1      # whole frames (2 ms) in the window
            miss *= np.where(t0 + 0.03 < 5.5, loss ** np.maximum(k, 0), 1)
        out.append((period, loss, miss.mean()))
    check("A call reaches a dozing partner (no frame loss)", max(m for p, x, m in out if x == 0) < 1e-3,
          "missed calls: " + "; ".join(f"every {p:.0f} s, {x * 100:.0f} % loss: {m * 100:.1f} %" for p, x, m in out))


def plot():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink, a, b = "#333333", "#2a78d6", "#d9622b"
    plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#999999", "axes.labelcolor": ink, "text.color": ink, "xtick.color": ink, "ytick.color": ink,
                         "axes.spines.top": False, "axes.spines.right": False})
    f, ax = plt.subplots(3, 1, figsize=(9, 9.5), layout="constrained")
    r = PLOT["i2c"]
    ax[0].plot(r["t"] * 1e6, r["scl"] + 4.2, color=a, lw=1.2); ax[0].plot(r["t"] * 1e6, r["sda"], color=b, lw=1.2)
    ax[0].text(-1, 5.8, "clock", ha="right", color=a); ax[0].text(-1, 1.6, "data", ha="right", color=b)
    ax[0].set(title=f"Reading the pressure sensor: {' '.join(f'{x:02X}' for x in r['bytes'])}, {I2C_HZ // 1000} kHz", xlabel="microseconds", yticks=[], xlim=(0, r["T"] * 1e6))
    ax[0].spines["left"].set_visible(False)
    r = PLOT["usb"]
    x = ((r["t"] - r["delay"]) / BIT) % 1
    ok = r["t"] > 6 * BIT
    k = np.where(np.abs(np.diff(x)) > 0.5)[0]
    for i, j in zip(k[:-1], k[1:]):
        if ok[i]: ax[1].plot(x[i + 1:j] * BIT * 1e9, r["d"][i + 1:j], color=a, lw=0.6, alpha=0.45)
    ax[1].axhspan(-0.2, 0.2, color=b, alpha=0.18, lw=0); ax[1].text(BIT * 0.5e9, 0, "must stay clear here", ha="center", va="center", color=ink)
    ax[1].set(title="USB data at the computer, 2 m cable: every bit on top of the others", xlabel="nanoseconds within one bit", ylabel="D+ minus D−, V")
    t, v, en, io2 = PLOT["pwr"]
    for y, c, n, at in ((v, ink, "3.3 V supply", (2.2, 3.42)), (io2, a, "boot pins", (1.7, 2.65)), (en, b, "reset pin", (9.5, 1.5))):
        ax[2].plot(t * 1e3, y, color=c, lw=2 if c != a else 1.2); ax[2].text(*at, n, color=c)
    ax[2].axhline(0.75 * 3.3, color="#999999", lw=0.8, ls=":"); ax[2].text(39.8, 2.2, "chip starts above this", ha="right", color="#666666")
    ax[2].set(title="Plugging in", xlabel="milliseconds", ylabel="V", xlim=(0, 40), ylim=(0, 3.8))
    f.savefig(os.path.join(HERE, "../../docs/img/timing.png"), dpi=160)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--plot", action="store_true")
    a = ap.parse_args()
    for f in (i2c, usb, powerup, pwm, slow, radio): f()
    w = max(len(r[1]) for r in rows)
    for s, n, d in rows: print(f"{s}  {n:<{w}}  {d}")
    fails = sum(r[0] == "FAIL" for r in rows)
    n = sum(r[0] != "note" for r in rows)
    print(f"\n{n} checks: {n - fails} pass, {fails} fail")
    if a.plot: plot()
    sys.exit(1 if fails else 0)
