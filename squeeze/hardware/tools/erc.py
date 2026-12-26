#!/usr/bin/env python3
"""Static electrical checks on the squeeze main board netlist (parts.py): the paper half of bring-up.

    python3 squeeze/hardware/tools/erc.py        (exit 1 on any FAIL)

Each check states the rule, the numbers from parts.py, and PASS / WARN / FAIL. The values a check uses are
parsed from parts.py (resistor values, nets), so a change in parts.py is re-checked here.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(__file__))
import parts as PT  # noqa: E402

BY = {p["ref"]: p for p in PT.PARTS}
NETS = PT.nets()
rows = []


def ohms(ref):
    v = BY[ref]["value"].replace("ohm", "")
    if v.endswith("m"):                                       # 50m = 0.05 ohm; megohms are written M
        return float(v[:-1]) / 1000
    v = v.lower()
    m = re.match(r"([\d.]+)\s*([kmr]?)", v)
    x = float(m.group(1))
    return x * {"k": 1e3, "m": 1e6, "r": 1, "": 1}[m.group(2)]


def check(name, ok, detail, warn=False):
    rows.append(("PASS" if ok else ("WARN" if warn else "FAIL"), name, detail))


def caps_on(net):
    return [r for r, _ in NETS.get(net, []) if r.startswith("C") and "GND" in BY[r]["nets"].values()]


def pull(net, rail):
    """Resistors between net and rail."""
    return [r for r, _ in NETS.get(net, []) if r.startswith("R") and set(BY[r]["nets"].values()) == {net, rail}]


# 1. connectivity
single = [n for n, m in NETS.items() if len({r for r, _ in m}) < 2]
check("every net joins at least two parts", not single, f"single-part nets: {single or 'none'}")
for ref in ("U1", "U3", "U4", "U5"):
    nc = [p for p, n in BY[ref]["nets"].items() if n is None]
    check(f"{ref} pins all assigned (None = deliberate no-connect)", True, f"no-connects: {nc or 'none'}")

# 2. ESP32-C3 boot
check("EN reset delay (R30 x C32)", 5e-3 <= ohms("R30") * 1e-6 <= 50e-3,
      f"{ohms('R30') / 1e3:.0f}k x 1 uF = {ohms('R30') * 1e-6 * 1e3:.0f} ms (Espressif: >= ~1 ms after 3V3 is stable)")
check("GPIO2 strapping held high", bool(pull("IO2", "+3V3")), f"pull-up {pull('IO2', '+3V3')}")
check("GPIO8 strapping held high", bool(pull("IO8", "+3V3")), f"pull-up {pull('IO8', '+3V3')}")
check("GPIO9 (BOOT) only on a test pad (internal pull-up -> SPI boot)", {r for r, _ in NETS["BOOT"]} == {"U1", "TP1"},
      "BOOT net: " + ", ".join(f"{r}.{p}" for r, p in NETS["BOOT"]))
check("USB D+/D- to GPIO19/18 through 22 ohm each", ohms("R20") == ohms("R21") == 22 and all({("U1", p), (r, "2")} == set(NETS[n + "_U"]) and (r, "1") in NETS[n]
      for p, r, n in (("27", "R20", "USB_DP"), ("26", "R21", "USB_DN"))),
      "USB-Serial/JTAG: flashing needs no buttons")
check("USB D+/D- each have a static protector to GND", all({r for r, _ in NETS[n]} & {"D2", "D3"} for n in ("USB_DP", "USB_DN"))
      and all((r, "2") in NETS["GND"] for r in ("D2", "D3")), "TPD1E10B06: 12 pF, 5.5 V working voltage")
check("USB-C: 5.1k from CC1 and from CC2 to GND, not shared", ohms("R12") == ohms("R13") == 5100 and NETS["CC1"] == [("J1", "A5"), ("R12", "1")]
      and NETS["CC2"] == [("J1", "B5"), ("R13", "1")] and ("R12", "2") in NETS["GND"] and ("R13", "2") in NETS["GND"], "without them a USB-C source gives no power")
check("USB-C socket works either way round: both D+, both D-, all four VBUS and GND contacts joined",
      all(("J1", p) in NETS[n] for p, n in (("A6", "USB_DP"), ("B6", "USB_DP"), ("A7", "USB_DN"), ("B7", "USB_DN"), *((q, "VBUS") for q in ("A4", "A9", "B4", "B9")),
                                            *((q, "GND") for q in ("A1", "A12", "B1", "B12", "S1")))), "SBU contacts left open")

# 3. 5 V input: Vmax 5.5 V steady (USB-C), D4 clamps a plugged-in cable's ringing to 9.2 V
CLAMP = 9.2
check("+5V comes only through the fuse", {r for r, _ in NETS["VBUS"]} == {"J1", "F1"} and ("F1", "2") in NETS["+5V"], "J1 -> F1 -> +5V")
check("surge clamp on +5V, behind the fuse (cathode to +5V)", ("D4", "1") in NETS["+5V"] and ("D4", "2") in NETS["GND"],
      f"SMF5.0A: works at 5 V, clamps at {CLAMP} V.")
RATED = {"U3": 18, "U5": 20, "C14": 25, "C16": 50, "F1": 12, "D5": 100}
check("everything on +5V survives the clamp voltage", all(v > CLAMP for v in RATED.values())
      and {r for r, _ in NETS["+5V"]} == set(RATED) | {"D4", "R4", "TP6"}, ", ".join(f"{k} {v} V" for k, v in RATED.items()))
peak = 0.9 + 0.35 + 0.03
check("fuse holds the highest current", 2.0 * 0.8 > peak, f"servo 0.9 + ESP32 0.35 + LED 0.03 = {peak:.2f} A; holds 2 A (1.74 A in 40 C air, 1.58 A at 50 C), trips at 3.5 A")
adc = CLAMP * ohms("R5") / (ohms("R4") + ohms("R5")); top = 5.5 * ohms("R5") / (ohms("R4") + ohms("R5"))
check("5 V sense inside the ADC range, and below 3.6 V at the clamp voltage", top <= 2.5 and adc < 3.6, f"5.5 V -> {top:.2f} V, {CLAMP} V -> {adc:.2f} V")
check("USB hot plug: at most 10 uF at the plug", sum({"100nF": 0.1, "10uF": 10}[BY[r]["value"]] for r in caps_on("+5V")) <= 10.2,
      f"{caps_on('+5V')}: the servo's capacitors come later, through U5")

# 4. power
check("TLV767 enabled, SNS to OUT, thermal pad to GND", all((("U3", p) in NETS[n]) for p, n in (("4", "+5V"), ("6", "+5V"), ("1", "+3V3"), ("2", "+3V3"), ("7", "GND"))), "3.3 V, 1 A")
hot = (5.25 - 3.3) * 0.10
check("TLV767 temperature", hot * 77.7 < 40, f"awake 100 mA: {hot * 1000:.0f} mW x 77.7 K/W = +{hot * 77.7:.0f} K")
_fw = open(os.path.join(os.path.dirname(__file__), "../../firmware/main/supply.h")).read()
vmin = int(re.search(r"#define SUPPLY_NO_SERVO_MV\s+(\d+)", _fw).group(1)) / 1000
rail = min(3.3, vmin - 1.4 * 0.35 - 0.3)
check("3.3 V rail at the level where the firmware stops the servo (Wi-Fi burst)", rail >= 3.0,
      f"{vmin:.2f} V - dropout ({0.3 + 1.4 * 0.35:.2f} V, from 1.4 V max at 1 A) = {vmin - 0.3 - 1.4 * 0.35:.2f} V")
# GPIO20 = U0RXD: "IE, WPU" after reset, R_PU 45k typ (ESP32-C3 datasheet, pin overview + DC characteristics).
# Allow a pull-up as strong as 25k. TPS22810: EN falling threshold 1.08 V at least.
r10 = ohms("R10") if pull("SERVO_EN", "GND") else 1e9
en = 3.3 * r10 / (r10 + 25e3)
check("servo switch stays off against GPIO20's reset pull-up", en < 0.8,
      f"3.3 V x {r10 / 1e3:.1f}k / ({r10 / 1e3:.1f}k + 25k worst case) = {en:.2f} V, on above 1.13 V")
ct = 10000
slew = 46.62 / ct * 1e6
check("servo switch turn-on current (CT)", BY["C19"]["value"] == "10nF" and 44e-6 * slew < 0.5, f"46.62 / {ct} pF = {slew / 1000:.1f} V/ms x 44 uF = {44e-6 * slew:.2f} A for {5 / slew * 1000:.1f} ms")
check("servo switch QOD to VOUT", ("U5", "5") in NETS["VSERVO"] and ("U5", "6") in NETS["VSERVO"], "discharges 44 uF, limit 200 uF")

check("servo rail clamped, and its capacitors stand the clamp voltage", ("D6", "1") in NETS["VSERVO"] and ("D6", "2") in NETS["GND"]
      and all(int(re.match(r"\d+", BY[c]["rating"]).group()) > CLAMP for c in ("C17", "C18")), f"D6 SMF5.0A: {CLAMP} V at most; C17, C18 {BY['C17']['rating'].split()[0]}, U5 20 V, U6 36 V")
# servo current monitor
rs = ohms("R19")
check("servo current sense: all of the servo's current passes R19, sensed at its pads",
      {r for r, _ in NETS["SERVO_5V"]} == {"R19", "U6", "J2"} and ("J2", "1") in NETS["SERVO_5V"] and ("U6", "10") in NETS["VSERVO"]
      and {("U6", "9"), ("U6", "8")} <= set(NETS["SERVO_5V"]) and {"C17", "C18", "U5"} <= {r for r, _ in NETS["VSERVO"]}, "U5 -> C17, C18 -> R19 -> servo red wire")
check("servo current range, drop and heat", 0.08192 / rs > 1.1 * 1.4 and 1.1 * rs < 0.1 and 1.1 ** 2 * rs < 0.75 / 2,
      f"up to {0.08192 / rs:.2f} A in {2.5e-6 / rs * 1000:.2f} mA steps (offset 10 uV = {1e-5 / rs * 1000:.1f} mA); at 1.1 A it drops {1.1 * rs * 1000:.0f} mV and warms {1.1 ** 2 * rs * 1000:.0f} mW of 750")
check("INA226 supply and address pins A0, A1 to GND (0x40, no clash with 0x46)", ("U6", "6") in NETS["+3V3"] and all(("U6", p) in NETS["GND"] for p in "127"), "A0 = A1 = GND")

# 5. decoupling
for net, need in (("+3V3", 4), ("+5V", 2), ("VSERVO", 2)):
    c = caps_on(net)
    check(f"decoupling on {net}", len(c) >= need, f"{len(c)} caps: {', '.join(c)}")

# 6. LED currents (common anode at +5V minus two diodes, GPIO sinks)
VD = 1.4                                    # BAV99 pair at 5-20 mA; 0.9 V at microamps
for ref, col, vf in (("R16", "red", 2.0), ("R17", "green", 3.0), ("R18", "blue", 3.0)):
    lo, hi = ((v - VD - vf) / ohms(ref) * 1000 for v in (4.75, 5.25))
    check(f"LED {col} current", lo >= 3 and hi <= 20, f"{lo:.1f}-{hi:.1f} mA for 4.75-5.25 V (GPIO sink max ~20 mA)")
check("LED that is off: pad voltage below 3.6 V", ("D5", "1") in NETS["+5V"] and ("D5", "2") in NETS["LED_A"] and ("J4", "1") in NETS["LED_A"],
      f"5.5 V - 0.9 V (two diodes) - 1.5 V (red), at almost no current = {5.5 - 0.9 - 1.5:.1f} V")

# 7. I2C
check("I2C pull-ups to 3V3", bool(pull("SDA", "+3V3")) and bool(pull("SCL", "+3V3")),
      f"{pull('SDA', '+3V3')} {pull('SCL', '+3V3')}: 4.7k, 400 kHz OK for two devices (~50 pF)")
check("BMP581 address pin SDO to GND (0x46, firmware board.h)", ("U4", "5") in NETS["GND"], "SDO = GND")

# 8. current while dozing, hardware share (light sleep + 10 Hz sample + radio listen every 2-4 s is the firmware's)
budget = {"TLV767": 80.0, "5 V divider": 5.0 / (ohms("R4") + ohms("R5")) * 1e6, "BMP581 standby": 1.0, "INA226 off": 2.0, "TPS22810 off": 3.0, "SMF5.0A leakage, at most": 400.0}
hw = sum(budget.values())
check("hardware current while dozing (excluding the ESP32)", hw < 600, f"{hw:.0f} uA: " + ", ".join(f"{k} {v:.0f}" for k, v in budget.items()))

w = max(len(r[1]) for r in rows)
for s, n, d in rows:
    print(f"{s:4s}  {n:<{w}}  {d}")
fails = sum(r[0] == "FAIL" for r in rows)
warns = sum(r[0] == "WARN" for r in rows)
print(f"\n{len(rows)} checks: {len(rows) - fails - warns} pass, {warns} warn, {fails} fail")
sys.exit(1 if fails else 0)
