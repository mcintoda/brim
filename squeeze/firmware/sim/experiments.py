#!/usr/bin/env python3
"""Run the virtual bring-up and usability experiments on ./sim and print the measurements.

    make && python3 experiments.py [--tag before|after] [--only NAME]

Results: out/<tag>/results.json and a readable summary on stdout (docs/virtual-experiments.md quotes them).
"""
import argparse
import concurrent.futures
import csv
import json
import os
import random
import statistics
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = "sim"


def run(scn_text, name, outdir):
    path = os.path.join(outdir, name + ".txt")
    open(path, "w").write(scn_text)
    out = subprocess.run([os.path.join(HERE, SIM), path, os.path.join(outdir, name)], capture_output=True,
                         text=True, timeout=900)
    if out.returncode:
        sys.exit(f"sim failed on {name}: {out.stderr[-500:]}")
    ev = list(csv.reader(open(os.path.join(outdir, name + ".events.csv"))))[1:]
    log = open(os.path.join(outdir, name + ".log")).read()
    return ev, log, out.stdout


def scenario(name):
    return open(os.path.join(HERE, "scenarios", name + ".txt")).read()


# ---------------- event analysis ----------------
def intervals(ev, unit, start, end):
    out, cur = [], None
    for r in ev:
        if r[1] != unit:
            continue
        if r[2] == start:
            cur = float(r[0])
        elif r[2] == end and cur is not None:
            out.append((cur, float(r[0])))
            cur = None
    return out


def planned(ev, unit):
    return [tuple(map(float, r[3:6])) for r in ev if r[1] == unit and r[2] == "squeeze_planned"]


def held_ok(scn, unit, t):
    for line in scn.splitlines():
        p = line.split("#")[0].split()
        if len(p) == 4 and p[0] == unit and p[1] == "held":
            return float(p[2]) <= t < float(p[3])
    return True


WINDOW = 4.0   # s from a squeeze to its felt start (pattern mode: --window 8, it waits for the whole pattern)


def fidelity(ev, scn, frm, to):
    """Rhythm as felt vs as squeezed: median |felt duration - squeeze duration| and |felt gap - squeezed gap|
    (consecutive squeezes < 3 s apart), in ms."""
    felt = intervals(ev, to, "felt_start", "felt_end")
    used, pairs = set(), []
    for (t, dur, f) in planned(ev, frm):
        if not held_ok(scn, frm, t):
            continue
        hit = next((i for i, (a, b) in enumerate(felt) if i not in used and t - 0.05 <= a <= t + WINDOW), None)
        if hit is not None:
            used.add(hit)
            pairs.append((t, dur, felt[hit]))
    d = [abs((b - a) - dur) for _, dur, (a, b) in pairs]
    g = [abs((p2[2][0] - p1[2][0]) - (p2[0] - p1[0])) for p1, p2 in zip(pairs, pairs[1:]) if p2[0] - p1[0] < 3]
    med = lambda x: round(1000 * statistics.median(x)) if x else None
    return {"dur_err_ms": med(d), "gap_err_ms": med(g)}


def delivery(ev, scn, frm, to, window=None):
    window = WINDOW if window is None else window
    """For each planned squeeze of `frm` (while held), the first felt_start on `to` within the window."""
    felt = intervals(ev, to, "felt_start", "felt_end")
    used, res = set(), []
    for (t, dur, f) in planned(ev, frm):
        if not held_ok(scn, frm, t):
            continue
        hit = next((i for i, (a, b) in enumerate(felt) if i not in used and t - 0.05 <= a <= t + window), None)
        if hit is None:
            res.append((t, None))
        else:
            used.add(hit)
            res.append((t, felt[hit][0] - t))
    return res


def leds(ev, unit, t0=0, t1=1e9):
    out = []
    for r in ev:
        if r[1] == unit and r[2] == "led" and t0 <= float(r[0]) <= t1:
            name = r[3]
            if not out or out[-1][1] != name:
                out.append((float(r[0]), name))
    return out


def led_summary(ev, unit, t0, t1):
    """Collapse breathing/brightness changes into colour episodes: [(t_start, colour, max level)]."""
    eps = []
    for t, name in leds(ev, unit, t0, t1):
        col, _, lvl = name.partition(":")
        if eps and eps[-1][1] == col:
            continue
        eps.append((round(t, 2), col, lvl))
    return eps


def kinds(ev, unit, kind):
    return [float(r[0]) for r in ev if r[1] == unit and r[2] == kind]


def summary_mah(ev, unit):
    for r in ev:
        if r[1] == unit and r[2] == "summary":
            return float(r[3])
    return None


# ---------------- experiments ----------------
def exp_bringup(outdir, R):
    ev, log, _ = run(scenario("bringup_usb"), "bringup_usb", outdir)
    R["B1_usb"] = {
        "PASS: never dozes on a computer (the console stays up)": "idle: dozing" not in log,
        "selftest": [l.split(") ", 1)[1] for l in log.splitlines() if "(selftest)" in l],
        "selftest_servo_moved": any(r[1] == "A" and r[2] == "servo_power" and r[3] == "1" for r in ev),
        "sensor_errors": [l for l in log.splitlines() if " E (" in l and " A " in l][:5],
        "first_log_lines": [l.strip() for l in log.splitlines() if " A " in l][:8],
        "servo_powered": len(kinds(ev, "A", "servo_power")),
        "led": led_summary(ev, "A", 0, 20),
    }
    ev, log, _ = run(scenario("thin_cable_bench"), "thin_cable_bench", outdir)
    R["B6_cable_and_adapter"] = {
        "PASS: the self-test names a cable that is too thin": "FAIL (expected more than 4.3 V" in log and "SELF-TEST FAILED" in log,
        "PASS: on a wall adapter no self-test, awake within 2 s": " B I (selftest)" not in log
        and any(float(l.split()[0]) < 2 for l in log.splitlines() if " B I (squeeze) awake" in l),
    }
    ev, log, _ = run(scenario("bringup_nosensor"), "bringup_nosensor", outdir)
    R["B2_no_sensor"] = {
        "errors": [l.strip() for l in log.splitlines() if " A E " in l][:5],
        "still_receives": [d for _, d in delivery(ev, scenario("bringup_nosensor"), "B", "A")],
        "led_A": led_summary(ev, "A", 0, 20),
    }
    scn = scenario("bringup_pair")
    ev, log, _ = run(scn, "bringup_pair", outdir)
    pw = [(float(r[0]), r[1], r[3]) for r in ev if r[2] == "servo_power"]
    R["B3_pair"] = {
        "A_to_B": delivery(ev, scn, "A", "B"),
        "B_to_A": delivery(ev, scn, "B", "A"),
        "servo_power_events": pw[:8],
        "doze_or_sleep_times": {u: ([float(l.split()[0]) for l in log.splitlines() if f" {u} " in l and "idle:" in l]
                                    + kinds(ev, u, "sleep"))[:2] for u in "AB"},
        "mAh": {u: summary_mah(ev, u) for u in "AB"},
    }


def exp_usability(outdir, R, seeds=5):
    # U1 the game from sleep
    rows = []
    for s in range(seeds):
        scn = scenario("game_from_sleep") + f"\nseed {s + 1}\n"
        ev, _, _ = run(scn, f"game_{s}", outdir)
        ab, ba = delivery(ev, scn, "A", "B"), delivery(ev, scn, "B", "A")
        fa, fb = fidelity(ev, scn, "A", "B"), fidelity(ev, scn, "B", "A")
        rows.append({"parent_to_child": ab, "child_to_parent": ba,
                     "rhythm_err_ms(dur/gap)": f"{fa['dur_err_ms']}/{fa['gap_err_ms']} and {fb['dur_err_ms']}/{fb['gap_err_ms']}",
                     "patterns_sent": len([r for r in ev if r[2] == "pattern_sent"]),
                     "replies": len([r for r in ev if r[2] == "reply_planned"])})
    R["U1_game"] = rows
    # U2 the child starts from sleep
    scn = scenario("child_wakes")
    ev, _, _ = run(scn, "child_wakes", outdir)
    R["U2_child_wakes"] = {"delivered": delivery(ev, scn, "B", "A"), "led_B": led_summary(ev, "B", 125, 160),
                           "led_A": led_summary(ev, "A", 125, 160), "wake_A": [t for t in kinds(ev, "A", "wake") if t > 125][:3]}
    # U3 partner not holding
    scn = scenario("not_holding")
    ev, _, _ = run(scn, "not_holding", outdir)
    R["U3_not_holding"] = {"led_A": led_summary(ev, "A", 125, 200), "led_B": led_summary(ev, "B", 125, 200),
                           "A_reply_delivered": delivery(ev, scn, "A", "B")}
    # U4 quick squeeze while asleep: how often does a 0.25 s squeeze wake the unit?
    rnd = random.Random(7)
    n = 30
    at = [110 + rnd.random() * 20 for _ in range(n)]

    def woke_up(i):
        t = at[i]
        scn = f"duration {t + 6:.2f}\nseed {i + 3}\nA start 0\nB start 0.4\nB squeeze {t:.3f} 0.25 8\n"
        ev, _, _ = run(scn, f"quick_{i}", outdir)
        # woke by the squeeze = the unit started calling (transmitted WAKE, type 3) within 3 s
        return any(r[1] == "B" and r[2] == "tx" and r[3] == "3" and t <= float(r[0]) <= t + 3 for r in ev)
    with concurrent.futures.ThreadPoolExecutor(3) as ex:
        woke = sum(ex.map(woke_up, range(n)))
    R["U4_quick_squeeze_wakes"] = {"woke": woke, "of": n}
    # U5 overlap
    scn = scenario("overlap")
    ev, _, _ = run(scn, "overlap", outdir)
    R["U5_overlap"] = {"A_to_B": delivery(ev, scn, "A", "B"), "B_to_A": delivery(ev, scn, "B", "A")}
    # U6 out of range
    scn = scenario("out_of_range")
    ev, _, _ = run(scn, "out_of_range", outdir)
    R["U6_out_of_range"] = {"led_B": led_summary(ev, "B", 25, 60), "delivered": delivery(ev, scn, "B", "A")}
    # U7 weak supply
    scn = scenario("weak_supply")
    ev, log, _ = run(scn, "weak_supply", outdir)
    R["U7_weak_supply"] = {"A_to_B": delivery(ev, scn, "A", "B"), "led_B": led_summary(ev, "B", 0, 30),
                           "led_A": led_summary(ev, "A", 0, 30)}
    scn = scenario("weak_supply") + "B supply 4.1\n"
    ev, log, _ = run(scn, "bad_supply", outdir)
    R["U7_bad_supply_4.1V"] = {"PASS: plates stay off": not kinds(ev, "B", "felt_start"), "led_B": led_summary(ev, "B", 0, 30)}
    # U9 gentle squeezes (a 6-year-old): smallest force that is detected, asleep and awake
    sweep = {}
    for f in (2, 3, 4, 6, 8, 10):
        scn = f"duration 140\nA start 0\nB start 0.4\nB squeeze 120 0.4 {f}\nB squeeze 130 0.4 {f}\n"
        ev, _, _ = run(scn, f"gentle_{f}", outdir)
        d = delivery(ev, scn, "B", "A")
        sweep[f] = [x is not None for _, x in d]       # [from asleep, awake]
    R["U9_gentle_force"] = {"N: [delivered from asleep, delivered when awake]": sweep,
                            "model": "72 Pa per newton of grip (CAD: 0.5-2.0 kPa for light-firm squeezes)"}
    # U10 a long hug squeeze (6 s): the plates relax after the 4 s hold limit
    scn = "duration 30\nA start 0\nB start 0.4\nA squeeze 10 6.0 20\n"
    ev, _, _ = run(scn, "hug", outdir)
    R["U10_hug"] = {"felt_on_B_s": [round(b - a, 2) for a, b in intervals(ev, "B", "felt_start", "felt_end")]}
    # U11 false wake-ups: held for an hour, warming, nobody squeezing (lower wake threshold must not call)
    scn = "duration 3700\nA start 0\nB start 0.4\nB held 100 1e9\n"
    ev, _, _ = run(scn, "false_wake", outdir)
    calls = sorted({round(float(r[0])) for r in ev if r[1] == "B" and r[2] == "tx" and r[3] == "3" and float(r[0]) > 100})
    R["U11_false_wakes"] = {"calls_in_1h_held_idle": len(calls), "at_s": calls[:10]}
    # U12 a messy child: picks the unit up (3 N grip step), tremor 0.6 N, then plays; parent sends patterns
    rows = []
    for s in range(3):
        scn = (f"duration 230\nseed {s + 11}\nA start 0\nB start 0.4\nB held 115 1e9\nB grip 3\nB tremor 0.6\n"
               "A parent 130 20 3\nB child 8\n")
        ev, _, _ = run(scn, f"messy_{s}", outdir)
        calls_pickup = [float(r[0]) for r in ev if r[1] == "B" and r[2] == "tx" and r[3] == "3" and 115 <= float(r[0]) < 129]
        felt_pickup = [a for a, b in intervals(ev, "A", "felt_start", "felt_end") if 115 <= a < 129]
        rows.append({"pickup_calls": len(calls_pickup), "pickup_felt_by_parent": len(felt_pickup),
                     "parent_to_child": delivery(ev, scn, "A", "B"), "child_to_parent": delivery(ev, scn, "B", "A")})
    R["U12_messy_child"] = rows
    # U13 the parent tidies up at night: picks the dozing unit up (4 N) for 5 s and puts it down
    scn = "duration 160\nA start 0\nB start 0.4\nA held 130 135\nA grip 4\nA tremor 0.5\n"
    ev, _, _ = run(scn, "tidy", outdir)
    R["U13_tidy"] = {"calls": len({round(float(r[0])) for r in ev if r[1] == "A" and r[2] == "tx" and r[3] == "3" and float(r[0]) > 125}),
                     "child_felt": len(intervals(ev, "B", "felt_start", "felt_end"))}
    # U8 current from the 5 V source: dozing current right after a session (fast listen) and later (slow), and one 5-minute session
    base = "A start 0\nB start 0.4\n"
    ev1, _, _ = run("duration 300\n" + base, "standby_300", outdir)
    ev2, _, _ = run("duration 690\n" + base, "standby_690", outdir)
    ev3, _, _ = run("duration 4290\n" + base, "standby_4290", outdir)
    fast = {u: (summary_mah(ev2, u) - summary_mah(ev1, u)) / (390 / 3600) for u in "AB"}
    slow = {u: (summary_mah(ev3, u) - summary_mah(ev2, u)) / 1.0 for u in "AB"}
    play = "".join(f"A squeeze {300 + k * 10} 0.5 20\nB squeeze {304 + k * 10} 0.5 8\n" for k in range(30))
    ev4, _, _ = run("duration 900\n" + base + play, "session", outdir)
    ev5, _, _ = run("duration 900\n" + base, "nosession", outdir)
    sess = {u: summary_mah(ev4, u) - summary_mah(ev5, u) for u in "AB"}
    # a day: 3 sessions, each followed by 10 min of fast listening; the rest slow
    day = {u: 3 * (sess[u] + fast[u] * 10 / 60) + slow[u] * (24 - 3 * (5 + 10) / 60) for u in "AB"}
    R["U8_current"] = {"doze_mA_first_10min": {u: round(v, 2) for u, v in fast.items()},
                       "doze_mA_later": {u: round(v, 2) for u, v in slow.items()},
                       "session_5min_mAh": {u: round(v, 2) for u, v in sess.items()},
                       "per_day_3_sessions_mAh_at_5V": {u: round(v, 1) for u, v in day.items()}}


def exp_robust(outdir, R):
    """What the first bench could not show: a sagging supply, a servo against a strong hand, air leaks."""
    # R1 a poor cable and source (0.6 ohm, 4.8 V): the child's unit is squeezed hard for a while; it must not drop out of the game
    sq = "".join(f"A squeeze {10 + 3.37 * k:.2f} 1.5 20\n" for k in range(20))   # out of step with the 1 Hz sampling
    scn = "duration 90\nA start 0\nB start 0.3\nB supply 4.8\nB cable_ohm 0.6\n" + sq + \
          "".join(f"B squeeze {10.4 + 3.37 * k:.2f} 0.9 30\n" for k in range(0, 20, 2))
    ev, _, _ = run(scn, "sag", outdir)
    R["R1_supply_sag"] = {"A_to_B": delivery(ev, scn, "A", "B"), "restarts": len(kinds(ev, "B", "brownout")), "led_B_red": "red" in str(led_summary(ev, "B", 0, 90))}
    # R2 an adult squeezes 35 N while the plates are out: how long is the servo overloaded?
    scn = "duration 40\nA start 0\nB start 0.3\n" + "".join(f"A squeeze {10 + 5 * k} 2.0 20\nB squeeze {10.6 + 5 * k} 1.2 35\n" for k in range(5))
    ev, log, _ = run(scn, "overload", outdir)
    ov = intervals(ev, "B", "overload_start", "overload_end")
    R["R2_strong_hand"] = {"overloads": len(ov), "longest_ms": round(1000 * max([b - a for a, b in ov], default=0)),
                           "total_ms": round(1000 * sum(b - a for a, b in ov)), "B_to_A": delivery(ev, scn, "B", "A"), "stall_trips": log.count("near stall")}
    # R9 the same strong hand when the pressure sensor cannot see it, with and without the servo current monitor
    res = {}
    for what, extra in (("sensor dead", "B at 5 sensor 0\n"), ("skin torn (leak 0.1 s)", "B leak 0.1\n"), ("sensor dead, no current monitor", "B at 5 sensor 0\nB at 5 ina 0\n")):
        ev, log, _ = run(scn + extra, "stall_" + what.split()[1].strip(",") + str(len(res)), outdir)
        ov = intervals(ev, "B", "overload_start", "overload_end")
        res[what] = {"overloads": len(ov), "longest_ms": round(1000 * max([b - a for a, b in ov], default=0)), "total_ms": round(1000 * sum(b - a for a, b in ov)),
                     "stall_trips": log.count("near stall")}
    R["R9_strong_hand_unseen"] = res
    # R10 a jammed mechanism, then freed: 12 squeezes against the jam, 3 after it
    scn = "duration 100\nA start 0\nB start 0.3\nB at 8 jam 1\nB at 72 jam 0\n" + "".join(f"A squeeze {10 + 5 * k} 1.5 20\n" for k in range(12)) + "".join(f"A squeeze {85 + 4 * k} 1.0 20\n" for k in range(3))
    ev, log, _ = run(scn, "jam", outdir)
    ov = intervals(ev, "B", "overload_start", "overload_end")
    R["R10_jammed"] = {"overloads": len(ov), "longest_ms": round(1000 * max([b - a for a, b in ov], default=0)), "total_ms": round(1000 * sum(b - a for a, b in ov)),
                       "freed: felt": f"{sum(a > 84 for a, b in intervals(ev, 'B', 'felt_start', 'felt_end'))}/3"}
    # R11 the software freezes: mid-push, while waiting, while dozing. How long do the plates stay out, and does the game go on?
    res = {}
    for what, t, extra in (("mid-push", 10.6, ""), ("waiting", 15, ""), ("dozing", 130, ""), ("mid-push, on a computer", 10.6, "B host 1\n")):
        end = t + 12
        scn = f"duration {end + 15}\nA start 0\nB start 0.3\nA squeeze 10 1.5 20\nB at {t} freeze 1\nA squeeze {end} 0.6 20\nB squeeze {end + 7} 0.6 20\n" + extra
        ev, log, _ = run(scn, "freeze_" + what.replace(" ", "_").replace(",", ""), outdir)
        wd = kinds(ev, "B", "watchdog")
        out = [b - t for a, b in intervals(ev, "B", "felt_start", "felt_end") if a < t < b]
        stuck = any(r[1] == "B" and r[2] == "felt_start" and float(r[0]) < t for r in ev) and not any(r[1] == "B" and r[2] == "felt_end" for r in ev)
        felt = lambda u, s: any(s <= x < s + 7 for x in kinds(ev, u, "felt_start"))  # noqa: E731
        res[what] = {"restart after s": [round(x - t, 2) for x in wd], "plates back after s": "never" if stuck else [round(x, 2) for x in out],
                     "next A->B felt": felt("B", end), "next B->A felt": felt("A", end + 7), "self-tests": log.count("computer attached")}
    R["R11_freeze"] = res
    # R12 the sensor wires: shorted for 10 s while the partner squeezes, and held by a chip at power-on
    base = "A start 0\nB start 0.3\nA squeeze 10 1 20\n"
    short = base + "B at 19 bus 1\nB at 29 bus 0\nA squeeze 20 1 20\nA squeeze 22 5 20\nA squeeze 35 1 20\nB squeeze 42 1 20\nduration 60\n"
    held = "A start 0\nB start 0.3\nB at 0 bus 2\nB squeeze 15 1 20\nA squeeze 22 1 20\nduration 40\n"
    res = {}
    for what, scn in (("shorted 10 s", short), ("held at power-on", held)):
        ev, log, _ = run(scn, "bus_" + what.split()[0], outdir)
        n, late, worst = [r[3:6] for r in ev if r[1] == "B" and r[2] == "loops"][0]
        res[what] = {"turns off the 20 ms beat": int(late), "longest ms": float(worst), "false stall trips": log.count("near stall"),
                     "A->B": sum(x is not None for _, x in delivery(ev, scn, "A", "B")), "of": scn.count("A squeeze"),
                     "felt on A (B squeezed once)": len(kinds(ev, "A", "felt_start"))}
    R["R12_sensor_wires"] = res
    # R13 the command line, typed on a computer at B. The same lines without a computer must do nothing.
    typed = [(8, "servo 80"), (11, "servo off"), (12, "set stall_ma 350"), (12.5, "set stall_ma 5"), (13, "set yield_pa 0"), (13.5, "save"), (15, "reboot"),
             (20, "set"), (21, "push 80 800"), (24, "squeeze 800"), (30, "servo 110"), (31, "save"), (59, "crash"), (46, "\x01\x7f\x1b[A;;" + "x" * 90),
             (47, "status"), (52, "servo 80"), (53, "freeze"), (60, "defaults"), (60.5, "save")]
    base = "duration 80\nA start 0\nB start 0.3\nA squeeze 70 1 20\n" + "".join(f"B type {t} {x}\n" for t, x in typed)
    res = {}
    for what, extra in (("computer", "B host 1\nB squeeze 32 3 40\n"), ("no computer", "")):
        ev, log, _ = run(base + extra, "cli_" + what.replace(" ", "_"), outdir)
        moved = intervals(ev, "B", "felt_start", "felt_end")
        say = lambda x: x in log  # noqa: E731
        res[what] = {"servo 80: plates out for s": [round(b - a, 1) for a, b in moved if 7.9 < a < 9], "push: felt on B": sum(20.9 < a < 23 for a, b in moved),
                     "squeeze: felt on A": sum(24 <= x < 26 for x in kinds(ev, "A", "felt_start")), "bad values refused": say("stall_ma takes") and say("yield_pa takes"),
                     "saved value back after reboot": say("stall_ma = 350 (saved"), "save refused with the plates out": say("not while the plates are out"),
                     "servo 110 against a strong hand: worst overload ms": round(1000 * max([b - a for a, b in intervals(ev, "B", "overload_start", "overload_end")], default=0)),
                     "restarts": len(kinds(ev, "B", "restart")) + len(kinds(ev, "B", "watchdog")), "freeze with the plates out: back after s": [round(b - 53, 1) for a, b in moved if a < 53 < b], "normal squeeze after it": sum(70 <= a < 73 for a, b in moved)}
    R["R13_command_line"] = res
    # R14 B restarts while A stays on, at 10 moments of A's one-second beat: is the first squeeze after it felt?
    first = second = 0
    for k in range(10):
        t = 12 + 0.1 * k + (0.08 if k == 5 else 0)      # 12.58: the moment that used to fail in live mode
        gap = 8 if WINDOW > 5 else 4
        scn = (f"duration {t + 4 + 2 * gap}\nA start 0\nB start 0.3\nB host 1\nB squeeze 7 0.6 20\nB type {t:.2f} reboot\n"
               f"B squeeze {t + 2.5:.2f} 0.6 20\nB squeeze {t + 2.5 + gap:.2f} 0.6 20\n")
        ev, _, _ = run(scn, f"restart_{k}", outdir)
        felt = kinds(ev, "A", "felt_start")
        first += any(t + 2.5 < x < t + 2.5 + gap for x in felt)
        second += any(t + 2.5 + gap < x for x in felt)
    R["R14_partner_restarts"] = {"first squeeze after it felt": f"{first}/10", "second": f"{second}/10"}
    # R3 how leaky may the skin be? pressure decays with this time constant
    res = {}
    for tau in (0.2, 0.5, 1, 2, 5, 20):
        scn = f"duration 45\nA start 0\nB start 0.3\nB leak {tau}\n" + "".join(f"B squeeze {10 + 2.5 * k} {0.3 if k % 2 else 1.0} 10\n" for k in range(12))
        ev, _, _ = run(scn, f"leak_{tau}", outdir)
        d = delivery(ev, scn, "B", "A"); f = fidelity(ev, scn, "B", "A")
        res[f"{tau} s"] = f"{sum(x is not None for _, x in d)}/{len(d)} felt, length error {f['dur_err_ms']} ms"
    R["R3_leak"] = res
    # R5 a long thin cable: the servo's start collapses the 3.3 V rail
    res = {}
    for ohm in (0.5, 1.0, 1.4, 1.8, 2.5):
        scn = scenario("thin_cable") + f"B cable_ohm {ohm}\n"
        ev, _, _ = run(scn, f"thin_{ohm}", outdir)
        d = delivery(ev, scn, "A", "B")
        res[f"{ohm} ohm"] = f"{len(kinds(ev, 'B', 'brownout'))} restarts, {sum(x is not None for _, x in d)}/{len(d)} felt"
    R["R5_thin_cable"] = res
    # R6 the hand loosens, then squeezes: awake (30 s) and dozing (120 s)
    res = {}
    for t0, what in ((30, "awake"), (120, "dozing")):
        ok = n = 0
        for g in (2, 4, 8):
            for dt in (1, 2, 5, 10):
                for force in (5, 12):
                    scn = f"duration {t0 + dt + 6}\nA start 0\nB start 0.3\nA grip {g}\nA at {t0} grip 0\nA squeeze {t0 + dt} 0.6 {force}\n"
                    ev, _, _ = run(scn, "loosen", outdir)
                    n += 1
                    ok += delivery(ev, scn, "A", "B")[0][1] is not None
        res[what] = f"{ok}/{n} felt"
    R["R6_loosened_grip"] = res
    # R7 switched on for weeks: 24.86 and 49.71 days are where 32-bit milliseconds change sign and wrap
    res = {}
    for days in (0, 24.8549, 30, 49.7099):
        scn = f"duration 60\nA start 0\nB start 0.3\nA uptime_days {days}\nB uptime_days {days}\n" + \
              "".join(f"{'AB'[k % 2]} squeeze {10 + 4 * k} 0.5 12\n" for k in range(12))
        ev, _, _ = run(scn, f"days_{days}", outdir)
        d = delivery(ev, scn, "A", "B") + delivery(ev, scn, "B", "A")
        res[f"day {days}"] = f"{sum(x is not None for _, x in d)}/{len(d)} felt, light while waiting: {led_summary(ev, 'A', 5, 9.9)}"
    R["R7_uptime"] = res
    # R8 the pressure sensor drops off the bus for 0.5 s and comes back reset
    scn = "duration 40\nA start 0\nB start 0.3\nA at 20 sensor 0\nA at 20.5 sensor 1\nA squeeze 30 0.6 12\n"
    ev, _, _ = run(scn, "sensor_reset", outdir)
    R["R8_sensor_restart"] = {"A_to_B": delivery(ev, scn, "A", "B")}


def show(R):
    def fmt_del(d):
        ok = [x for _, x in d if x is not None]
        return f"{len(ok)}/{len(d)} felt" + (f", latency {1000 * statistics.median(ok):.0f} ms median" if ok else "")
    for k, v in R.items():
        print(f"\n== {k}")
        if isinstance(v, list):
            for i, row in enumerate(v):
                extra = "; ".join(f"{kk} {vv}" for kk, vv in row.items() if kk not in ("parent_to_child", "child_to_parent"))
                print(f"  seed {i + 1}: parent->child {fmt_del(row['parent_to_child'])}; child->parent "
                      f"{fmt_del(row['child_to_parent'])}; {extra}")
            continue
        for kk, vv in v.items():
            if isinstance(vv, list) and vv and isinstance(vv[0], tuple) and len(vv[0]) == 2 and \
                    (vv[0][1] is None or isinstance(vv[0][1], float)):
                print(f"  {kk}: {fmt_del(vv)}  {[(round(a, 2), None if b is None else round(b, 3)) for a, b in vv]}")
            else:
                print(f"  {kk}: {vv}")


def exp_grip(outdir, R):
    """R15: B's hand changes its hold while the plates push; B never squeezes, so A must not feel anything."""
    def one(job):
        kind, n = job
        rnd = random.Random(n)
        first, holds = {"loosens": (5, (1, 5, 1)), "tightens": (2, (2, 8, 2))}[kind]
        lines = ["duration 75", f"seed {n}", "A start 0", "B start 0.3", "A grip 4", f"B grip {first}", "A tremor 0.15", "B tremor 0.15"]
        lines += [f"A squeeze {6 + i * 4.5:.2f} {rnd.uniform(0.5, 1.2):.2f} 14" for i in range(14)]
        late = 0.5 if WINDOW < 6 else 2.4      # pattern mode plays later
        lines += [f"B at {6 + i * 4.5 + late + rnd.uniform(0, 0.9):.2f} grip {h}" for i, h in zip((3, 6, 9), holds)]
        ev, _, _ = run("\n".join(lines) + "\n", f"grip_{kind}_{n}", outdir)
        return len(kinds(ev, "A", "felt_start")), len(kinds(ev, "B", "felt_start"))
    R["R15_changing_grip"] = {}
    for kind in ("loosens", "tightens"):
        with concurrent.futures.ThreadPoolExecutor(3) as ex:
            v = list(ex.map(one, [(kind, n) for n in range(1, 9)]))
        R["R15_changing_grip"][kind] = {"false replies": [a for a, _ in v], "felt on B, of 14": [b for _, b in v]}


def exp_home(outdir, R):
    """R16: nothing turns an unpowered servo back, so after a restart or a replug at full squeeze the unit must do it."""
    base = "duration 30\nA start 0\nB start 0.4\n"
    R["R16_plates_left_out"] = {}
    for u, p in (("A", "B"), ("B", "A")):
        for what, extra, t0 in ((f"{u} frozen at full squeeze", f"{p} squeeze 10 1.5 20\n{u} at 10.8 freeze 1\n", 10.8),
                                (f"{u} plugged in with its plates out", f"{u} angle {135 if u == 'A' else 110}\n", 0.0)):
            ev, _, _ = run(base + extra + f"{p} squeeze 20 0.6 15\n", f"home_{u}_{len(R['R16_plates_left_out'])}", outdir)
            ends = [b for a, b in intervals(ev, u, "felt_start", "felt_end") if b is not None and b >= t0]
            R["R16_plates_left_out"][what] = {"plates in after s": round(ends[0] - t0, 2) if ends else None, "next squeeze felt": any(t > 20 for t in kinds(ev, u, "felt_start"))}


def verdicts(R):
    """(what, passed) for every requirement the measurements stand for. A missing measurement raises: it is never a pass."""
    out = []
    def ok(what, cond): out.append((what, bool(cond)))  # noqa: E306
    def late(d): return [x for _, x in d if x is None or x > 0.3]  # noqa: E306
    def all_felt(s): a, b = s.split(" ")[0].split("/"); return a == b and int(b) > 0  # noqa: E306,E702
    if "B1_usb" in R:
        for k in ("B1_usb", "B6_cable_and_adapter"):
            for name, v in R[k].items():
                if name.startswith("PASS: "): ok(f"{k} {name[6:]}", v is True)
        ok("B1 self-test passes and moves the servo", any("SELF-TEST PASSED" in x for x in R["B1_usb"]["selftest"]) and R["B1_usb"]["selftest_servo_moved"])
        ok("B2 without its sensor a unit says so and still receives", any("FAIL" in x for x in R["B2_no_sensor"]["errors"]) and R["B2_no_sensor"]["still_receives"])
        ok("B3 a squeeze is felt both ways within 0.3 s", not late(R["B3_pair"]["A_to_B"]) and not late(R["B3_pair"]["B_to_A"]))
        ok("B3 both units go to sleep", all(R["B3_pair"]["doze_or_sleep_times"][u] for u in "AB"))
    if "U1_game" in R:
        for k in ("U1_game", "U12_messy_child"):
            for w in ("parent_to_child", "child_to_parent"):
                d = [x for row in R[k] for x in row[w]]
                wake = [x for x in d if k == "U1_game" and w == "parent_to_child" and x[0] < 131]      # the first pattern of the game wakes the partner
                rest = [x for x in d if x not in wake]
                ok(f"{k} {w}: all {len(d)} felt, within 0.3 s (2.5 s while the partner wakes up: it listens every 2 s)", rest and not late(rest) and all(x is not None and x < 2.5 for _, x in wake))
        ok("U12 picking a unit up is never felt by the partner", sum(row["pickup_felt_by_parent"] for row in R["U12_messy_child"]) == 0)
        ok("U2 squeezes that wake the partner are all felt within 2.5 s", all(x is not None and x < 2.5 for _, x in R["U2_child_wakes"]["delivered"]))
        ok("U4 every quick squeeze wakes the partner", R["U4_quick_squeeze_wakes"]["woke"] == R["U4_quick_squeeze_wakes"]["of"] > 0)
        ok("U5 both squeeze at once: at least 3 of 4 felt (known limit)", sum(x is not None for w in ("A_to_B", "B_to_A") for _, x in R["U5_overlap"][w]) >= 3)
        ok("U6 out of range: nothing felt, and the light says so", all(x is None for _, x in R["U6_out_of_range"]["delivered"]) and len(R["U6_out_of_range"]["led_B"]) > 4)
        ok("U7 weak supply: still felt; at 4.1 V the plates stay off", not late(R["U7_weak_supply"]["A_to_B"]) and R["U7_bad_supply_4.1V"]["PASS: plates stay off"] is True)
        ok("U9 every force from 2 to 10 N arrives, asleep and awake", all(all(v) for k, v in R["U9_gentle_force"].items() if k != "model" for v in ([v] if isinstance(v, list) else v.values())))
        ok("U10 a long hug is felt for 5 to 12 s", len(R["U10_hug"]["felt_on_B_s"]) == 1 and 5 < R["U10_hug"]["felt_on_B_s"][0] < 12)
        ok("U11, U13 no false calls", R["U11_false_wakes"]["calls_in_1h_held_idle"] == 0 and R["U13_tidy"]["calls"] == 0 and R["U13_tidy"]["child_felt"] == 0)
        ok("U8 dozing below 3 mA", all(x < 3 for x in R["U8_current"]["doze_mA_first_10min"].values()))
    if "R1_supply_sag" in R:
        ok("R1 a normal thin cable: all felt, no restart", all(x is not None for _, x in R["R1_supply_sag"]["A_to_B"]) and R["R1_supply_sag"]["restarts"] == 0)
        ok("R2 a strong hand overloads the servo for 150 ms at most", R["R2_strong_hand"]["longest_ms"] <= 150)
        r9 = R["R9_strong_hand_unseen"]
        ok("R9 without the pressure signal: 250 ms at most", max(r9["sensor dead"]["longest_ms"], r9["skin torn (leak 0.1 s)"]["longest_ms"]) <= 250)
        ok("R10 jammed: 500 ms at most each time, and it works again once freed", R["R10_jammed"]["longest_ms"] <= 500 and int(R["R10_jammed"]["freed: felt"][0]) >= 2)
        for k, v in R["R11_freeze"].items():
            ok(f"R11 frozen {k}: one restart within 3.5 s, plates back, play goes on", len(v["restart after s"]) == 1 and v["restart after s"][0] < 3.5 and v["next A->B felt"]
               and v["next B->A felt"] and ("push" not in k or v["plates back after s"] and v["plates back after s"][0] < 4))
        for k, v in R["R12_sensor_wires"].items():
            ok(f"R12 sensor wires {k}: no false trip, partner still felt", v["false stall trips"] == 0 and v["A->B"] == v["of"] > 0 and v["felt on A (B squeezed once)"] == 1)
        c, n = R["R13_command_line"]["computer"], R["R13_command_line"]["no computer"]
        ok("R13 commands work, bad values are refused, settings survive", c["push: felt on B"] == 1 and c["squeeze: felt on A"] == 1 and c["bad values refused"] and
           c["saved value back after reboot"] and c["save refused with the plates out"] and c["normal squeeze after it"] == 1)
        ok("R13 protection holds during commands", c["servo 110 against a strong hand: worst overload ms"] <= 150 and c["freeze with the plates out: back after s"][0] < 4)
        ok("R13 without a computer the same typing does nothing", n["push: felt on B"] == 0 and n["squeeze: felt on A"] == 0 and n["restarts"] == 0 and n["normal squeeze after it"] == 1)
        ok("R14 the first squeeze after a restart is felt", all(all_felt(v) for v in R["R14_partner_restarts"].values()))
        for k, v in R["R16_plates_left_out"].items():
            ok(f"R16 {k}: in within {'3.5' if 'frozen' in k else '1'} s, and play goes on", v["plates in after s"] is not None and v["plates in after s"] < (3.5 if "frozen" in k else 1) and v["next squeeze felt"])
        g = R["R15_changing_grip"]
        ok("R15 a hand that shifts during a push sends no replies (one at most when it grips harder)", not any(g["loosens"]["false replies"]) and
           max(g["tightens"]["false replies"]) <= 1 and min(g["loosens"]["felt on B, of 14"] + g["tightens"]["felt on B, of 14"]) >= 12)
        ok("R3 a leak of 0.5 s or slower still works", all(all_felt(v) for k, v in R["R3_leak"].items() if float(k.split()[0]) >= 0.5))
        ok("R5 cables up to 1.8 ohm: no restart, all felt", all(v.startswith("0 restarts") and all_felt(v.split(", ")[1]) for k, v in R["R5_thin_cable"].items() if float(k.split()[0]) <= 1.8))
        ok("R5 2.5 ohm: 2 restarts at most, and all felt", int(R["R5_thin_cable"]["2.5 ohm"][0]) <= 2 and all_felt(R["R5_thin_cable"]["2.5 ohm"].split(", ")[1]))
        ok("R6, R7 loosened grip, weeks of uptime: all felt", all(all_felt(str(v)) for k in ("R6_loosened_grip", "R7_uptime") for v in R[k].values()))
        ok("R8 works again after the sensor restarts", not late(R["R8_sensor_restart"]["A_to_B"]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", default="run")
    ap.add_argument("--only", choices=["bringup", "usability", "robust"])
    ap.add_argument("--sim", default="sim", help="sim (working tree), sim_before (git HEAD) or sim_pat (pattern mode)")
    ap.add_argument("--window", type=float, default=4.0, help="s from a squeeze to its felt start (pattern mode: 8)")
    ap.add_argument("--check", action="store_true", help="say PASS or FAIL for each requirement (live mode); exit code 1 if one fails")
    a = ap.parse_args()
    global SIM, WINDOW
    SIM, WINDOW = a.sim, a.window
    outdir = os.path.join(HERE, "out", a.tag)
    os.makedirs(outdir, exist_ok=True)
    R = {}
    if a.only in (None, "bringup"):
        exp_bringup(outdir, R)
    if a.only in (None, "usability"):
        exp_usability(outdir, R)
    if a.only in (None, "robust"):
        exp_robust(outdir, R)
        exp_grip(outdir, R)
        exp_home(outdir, R)
    json.dump(R, open(os.path.join(outdir, f"results{'_' + a.only if a.only else ''}.json"), "w"), indent=1, default=str)
    show(R)
    if a.check:
        v = verdicts(R)
        print()
        for what, good in v:
            print("PASS " if good else "FAIL ", what)
        bad = sum(not good for _, good in v)
        print(f"{len(v)} requirements: {len(v) - bad} pass, {bad} fail")
        sys.exit(bad > 0 or not v)


if __name__ == "__main__":
    main()
