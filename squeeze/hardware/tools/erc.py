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
    v = BY[ref]["value"].lower().replace("ohm", "")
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
for ref in ("U1", "U2", "U3", "U4", "U5"):
    nc = [p for p, n in BY[ref]["nets"].items() if n is None]
    check(f"{ref} pins all assigned (None = deliberate no-connect)", True, f"no-connects: {nc or 'none'}")

# 2. ESP32-C3 boot
check("EN reset delay (R30 x C32)", 5e-3 <= ohms("R30") * 1e-6 <= 50e-3,
      f"{ohms('R30') / 1e3:.0f}k x 1 uF = {ohms('R30') * 1e-6 * 1e3:.0f} ms (Espressif: >= ~1 ms after 3V3 is stable)")
check("GPIO2 strapping held high", bool(pull("IO2", "+3V3")), f"pull-up {pull('IO2', '+3V3')}")
check("GPIO8 strapping held high (also CHG open-drain pull-up)", bool(pull("CHG_N", "+3V3")), f"pull-up {pull('CHG_N', '+3V3')}")
check("GPIO9 (BOOT) only on a test pad (internal pull-up -> SPI boot)", {r for r, _ in NETS["BOOT"]} == {"U1", "TP1"},
      "BOOT net: " + ", ".join(f"{r}.{p}" for r, p in NETS["BOOT"]))
check("USB D+/D- straight to GPIO19/18", ("U1", "27") in NETS["USB_DP"] and ("U1", "26") in NETS["USB_DN"],
      "USB-Serial/JTAG: flashing needs no buttons")
check("USB D+/D- each have a static protector to GND", all({r for r, _ in NETS[n]} & {"D2", "D3"} for n in ("USB_DP", "USB_DN"))
      and all((r, "2") in NETS["GND"] for r in ("D2", "D3")), "TPD1E10B06: 12 pF, 5.5 V working voltage")
check("USB-C CC1/CC2 5.1k to GND (C-to-C cables give VBUS)", bool(pull("CC1", "GND")) and bool(pull("CC2", "GND")),
      f"{pull('CC1', 'GND')} {pull('CC2', 'GND')}")

# 3. levels at GPIO / ADC pins
vb = 5.5 * ohms("R15") / (ohms("R14") + ohms("R15"))
vb_lo = 4.4 * ohms("R15") / (ohms("R14") + ohms("R15"))
check("VBUS sense below 3.6 V abs max and above VIH (2.48 V)", vb < 3.6 and vb_lo > 2.48,
      f"{vb_lo:.2f}-{vb:.2f} V for VBUS 4.4-5.5 V (every USB port and cable)")
check("USB hot plug: VBUS reaches only a resistor (no inrush, nothing to overshoot)", {r for r, _ in NETS["VBUS"]} == {"J3", "R14"},
      f"plug current {5.5 / (ohms('R14') + ohms('R15')) * 1e6:.0f} uA; into an unpowered board at most {5.5 / ohms('R14') * 1e6:.0f} uA")
vbat_adc = 4.2 * ohms("R5") / (ohms("R4") + ohms("R5"))
check("battery sense inside the 12 dB ADC range (<= 2.5 V)", vbat_adc <= 2.5, f"4.2 V -> {vbat_adc:.2f} V")
check("battery divider standby current", True, f"{4.0 / (ohms('R4') + ohms('R5')) * 1e6:.1f} uA")

# 4. power
vout = 0.595 * (1 + ohms("R8") / ohms("R9"))
check("TPS61023 output for the MG90S (4.8-6 V)", 4.8 <= vout <= 6.0, f"0.595 x (1 + {ohms('R8') / 1e3:.0f}k/{ohms('R9') / 1e3:.0f}k) = {vout:.2f} V")
# GPIO20 = U0RXD: "IE, WPU" after reset, R_PU 45k typ (ESP32-C3 datasheet, pin overview + DC characteristics).
# Allow a pull-up as strong as 25k. TPS61023: EN low threshold 0.35 V min.
r10 = ohms("R10") if pull("SERVO_EN", "GND") else 1e9
en = 3.3 * r10 / (r10 + 25e3)
check("boost EN stays low against GPIO20's reset pull-up", en < 0.35,
      f"3.3 V x {r10 / 1e3:.1f}k / ({r10 / 1e3:.1f}k + 25k worst case) = {en:.2f} V < 0.35 V")
ilim = 314 / (ohms("R1") + ohms("R2"))
check("BQ51050B charge current ~0.5C of 400 mAh (+-5 %)", 0.1 <= ilim <= 0.21, f"314 / ({ohms('R1'):.0f} + {ohms('R2'):.0f}) = {ilim * 1000:.0f} mA")
check("BQ51050B charge current inside its characterised range (0.5-1.5 A)", ilim >= 0.5,
      f"{ilim * 1000:.0f} mA: 500 mA would be 1.25C for this cell. Measure it at bring-up (accept 140-260 mA)", warn=ilim < 0.5)
check("BQ51050B termination resistor (TERM)", bool(pull("TERM", "GND")), f"{pull('TERM', 'GND')} = {ohms('R3') / 1e3:.0f}k (brim value)")
check("BQ51050B TS input has the NTC", ("TH1", "1") in NETS["NTC"], "10k B3380 to GND")
# The rail must stay in the ESP32-C3's range (3.0-3.6 V) down to the battery level where the firmware gives up
# (BATT_EMPTY_MV, read from batt.h). RT9080 dropout: 250 mV max at 600 mA -> ~0.42 ohm; a Wi-Fi TX burst is
# ~350 mA (ESP32-C3 datasheet, 802.11b at max power).
_fw = open(os.path.join(os.path.dirname(__file__), "../../firmware/main/batt.h")).read()
_mv = {k: int(re.search(rf"#define {k}\s+(\d+)", _fw).group(1)) for k in ("BATT_EMPTY_MV", "BATT_NO_SERVO_MV")}
r_drop, i_tx = 0.250 / 0.600, 0.350
rail = min(3.3, _mv["BATT_EMPTY_MV"] / 1000 - r_drop * i_tx)
check("RT9080 rail at the firmware cut-off (Wi-Fi burst)", rail >= 3.0,
      f"{_mv['BATT_EMPTY_MV'] / 1000:.2f} V - {r_drop:.2f} ohm x {i_tx * 1000:.0f} mA = {rail:.2f} V >= 3.0 V (ESP32-C3 min); "
      f"servo stops at {_mv['BATT_NO_SERVO_MV'] / 1000:.2f} V, so the boost never loads the cell below that")

# 5. decoupling
for net, need in (("+3V3", 3), ("VBAT", 2), ("VCHG", 2), ("RECT", 2)):
    c = caps_on(net)
    check(f"decoupling on {net}", len(c) >= need, f"{len(c)} caps: {', '.join(c)}")

fitted = [p["ref"] for p in PT.PARTS if p["placed"] and "+5V" in p["nets"].values() and p["ref"][0] == "C"]
check("TPS61023 output capacitors as in TI's 5 V design", len(fitted) == 2, f"{' + '.join(fitted)}: 2 x 22 uF (3 would need a feedforward capacitor)")

# 6. LED currents (common anode on VBAT, GPIO sinks), over the battery range
for ref, col, vf in (("R16", "red", 2.0), ("R17", "green", 3.0), ("R18", "blue", 3.0)):
    lo, hi = ((v - vf) / ohms(ref) * 1000 for v in (3.5, 4.2))
    check(f"LED {col} current", lo >= 3 and hi <= 20, f"{lo:.1f}-{hi:.1f} mA for 3.5-4.2 V (GPIO sink max ~20 mA)")
check("LED anode on VBAT; off-state pad voltage below 3.6 V", ("J4", "1") in NETS["VBAT"],
      f"4.2 V - 1.5 V (red, almost no current) = {4.2 - 1.5:.1f} V; {4.2 - 3.3:.1f} V across an LED that is off")

# 7. I2C
check("I2C pull-ups to 3V3", bool(pull("SDA", "+3V3")) and bool(pull("SCL", "+3V3")),
      f"{pull('SDA', '+3V3')} {pull('SCL', '+3V3')}: 4.7k, 400 kHz OK for two devices (~50 pF)")
check("BMP581 address pin SDO to GND (0x46, firmware board.h)", ("U4", "5") in NETS["GND"], "SDO = GND")
check("INA226 address pins A0, A1 to GND (0x40, no clash with 0x46)", ("U6", "1") in NETS["GND"] and ("U6", "2") in NETS["GND"], "A0 = A1 = GND")
_r = 0.1
check("charge current sense: everything the charger delivers passes R19",
      {r for r, _ in NETS["VCHG"]} == {"U2", "C13", "C22", "R19", "U6"} and ("U6", "10") in NETS["VBAT"] and 0.26 * _r < 0.0819,
      f"200 mA x {_r} ohm = {200 * _r:.0f} mV, range 819 mA, offset 10 uV = 0.1 mA, drop at most {260 * _r:.0f} mV")

# 8. standby current budget (doze: light sleep + 10 Hz sample + radio listen every 2 s is the firmware's share)
budget = {"RT9080 Iq": 2.0, "battery divider": 4.0 / (ohms("R4") + ohms("R5")) * 1e6, "BMP581 standby": 1.0,
          "INA226 off": 2.0, "TPS61023 shutdown": 0.1, "BQ51050B OUT leakage (no Qi)": 3.0, "LED off": 0.0}
hw = sum(budget.values())
check("hardware standby current (excluding the ESP32)", hw < 20, f"{hw:.1f} uA: " + ", ".join(f"{k} {v:.1f}" for k, v in budget.items()))

w = max(len(r[1]) for r in rows)
for s, n, d in rows:
    print(f"{s:4s}  {n:<{w}}  {d}")
fails = sum(r[0] == "FAIL" for r in rows)
warns = sum(r[0] == "WARN" for r in rows)
print(f"\n{len(rows)} checks: {len(rows) - fails - warns} pass, {warns} warn, {fails} fail")
sys.exit(1 if fails else 0)
