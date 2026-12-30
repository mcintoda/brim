#!/usr/bin/env python3
"""Random abuse of both units: squeezes, junk radio frames, lost frames, chips dropping off the bus, a computer coming and
going and typing, a frozen program, any uptime. Each run ends quiet, then each unit squeezes once: both squeezes must be felt on the other side, or the
firmware got stuck. Built with the address and undefined-behaviour sanitizers (make asan).

    python3 fuzz.py --runs 60 --first 1 [--sim sim_asan]
"""
import argparse
import concurrent.futures as cf
import os
import random
import re
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser()
ap.add_argument("--runs", type=int, default=60); ap.add_argument("--first", type=int, default=1)
ap.add_argument("--jobs", type=int, default=2); ap.add_argument("--sim", default="sim_asan")
ap.add_argument("--window", type=float, default=7.0)
a = ap.parse_args()
OUT = os.path.join(HERE, "out", "fuzz_" + a.sim); os.makedirs(OUT, exist_ok=True)
CHAOS, QUIET = 60, 200            # s: abuse, then silence until both must be dozing (up to 30 s of queued fake frames play first, then 90 s idle)


def scenario(n):
    r = random.Random(n)
    # junk stops being possible after the chaos: it is switched on per run and the final test tolerates none
    s = [f"duration {QUIET + 45}", f"seed {n}", f"junk {r.choice([0, 0, 5, 40, 200])}", f"junk_until {CHAOS}",
         f"loss {r.choice([0, 0.02, 0.2])}", f"loss_until {CHAOS}"]
    for u in "AB":
        s += [f"{u} start {r.uniform(0, 3):.2f}", f"{u} uptime_days {r.choice([0, 0, 24.855, 30, 49.709, 49.7101])}",
              f"{u} grip {r.uniform(0, 5):.1f}", f"{u} tremor {r.uniform(0, 0.8):.2f}", f"{u} supply {r.choice([5.0, 5.0, 4.75, 4.0])}"]
        if r.random() < 0.25: s.append(f"{u} cable_ohm {r.uniform(0.3, 2.2):.2f}")
        for _ in range(r.randint(0, 25)):
            s.append(f"{u} squeeze {r.uniform(1, CHAOS):.2f} {r.choice([0.03, 0.1, 0.3, 0.6, 2, 12]) * r.uniform(0.7, 1.3):.2f} {r.uniform(1, 45):.1f}")
        for what, on, off in (("sensor", 0, 1), ("ina", 0, 1), ("jam", 1, 0), ("host", 1, 0)):
            for _ in range(r.choice([0, 0, 1, 3])):
                t = r.uniform(0, CHAOS - 8)
                s += [f"{u} at {t:.2f} {what} {on}", f"{u} at {t + r.uniform(0.05, 8):.2f} {what} {off}"]
        s += [f"{u} at {CHAOS} sensor 1", f"{u} at {CHAOS} ina 1", f"{u} at {CHAOS} jam 0"]
    f = random.Random(n + 10**6)      # its own dice: the other faults stay as they were
    for u in "AB":
        s += [f"{u} at {f.uniform(3.5, CHAOS - 1):.2f} freeze 1" for _ in range(f.choice([0, 0, 1, 2]))]
        for _ in range(f.choice([0, 0, 0, 1, 2])):      # sensor wires shorted for a while, or a chip that holds them
            t = f.uniform(0, CHAOS - 9)
            s += [f"{u} at {t:.2f} bus {f.choice([1, 2])}", f"{u} at {t + f.uniform(0.05, 8):.2f} bus 0"]
    c = random.Random(n + 2 * 10**6)  # somebody types on the computer: commands, wrong values, rubbish
    for u in "AB":
        if c.random() < 0.5: continue
        s.append(f"{u} at {c.uniform(0, 10):.2f} host 1")
        for _ in range(c.randint(3, 25)):
            name = c.choice(["swell_deg", "rest_deg", "servo_min", "servo_max", "reverse", "stall_ma", "yield_pa", "idle_s", "stay_awake", "trace", "nope"])
            line = c.choice([f"servo {c.randint(-10, 200)}", f"servo {c.randint(45, 110)}", "servo off", f"push {c.randint(0, 110)} {c.randint(0, 5000)}", "push", "squeeze",
                             f"squeeze {c.randint(50, 4000)} {c.randint(50, 3200)}", f"set {name} {c.choice([0, 1, c.randint(-5, 200), c.randint(200, 3000), 99999999999999999999, 'x'])}",
                             "set", "save", "save", "defaults", "status", "led 00FF00", "led zz", "led off", "trace on", "trace off", "crash", "crash clear", "reboot", "selftest",
                             "help", "", "".join(chr(c.choice([1, 3, 8, 21, 27, 91, 127, 200, 255] + list(range(32, 127)))) for _ in range(c.randint(1, 100)))])
            s.append(f"{u} type {c.uniform(1, CHAOS - 1):.2f} {line}")
        s += [f"{u} at {CHAOS + 4} host 1", *(f"{u} type {CHAOS + t} {x}" for t, x in ((5, "servo off"), (5.5, "led off"), (6, "defaults"), (7, "save"), (8, "save"))), f"{u} at {CHAOS + 9} host 0"]
    s += [f"A squeeze {QUIET} 0.6 12", f"B squeeze {QUIET + 20} 0.6 12"]
    return "\n".join(s) + "\n"


def one(n):
    p = os.path.join(OUT, str(n)); open(p + ".txt", "w", encoding="latin-1").write(scenario(n))
    q = subprocess.run([os.path.join(HERE, a.sim), p + ".txt", p], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
                       env={**os.environ, "ASAN_OPTIONS": "detect_leaks=0:detect_stack_use_after_return=0", "UBSAN_OPTIONS": "print_stacktrace=0"})
    bad = []
    if q.returncode or re.search(r"Sanitizer|runtime error", q.stderr):
        bad.append("crash: " + q.stderr.strip()[:300])
    if os.path.exists(p + ".events.csv"):
        ev = [x.split(",", 3) for x in open(p + ".events.csv").read().splitlines()[1:]]
        felt = lambda u, t: any(e[1] == u and e[2] == "felt_start" and t <= float(e[0]) < t + a.window for e in ev)  # noqa: E731
        for u in "AB":      # every freeze ends in a restart within the 3 s (one in sleep: 3 s awake); no restart without a freeze
            fz = [float(e[0]) for e in ev if e[1] == u and e[2] == "change" and e[3].startswith("freeze")]
            wd = [float(e[0]) for e in ev if e[1] == u and e[2] == "watchdog"]
            if any(not any(0 <= w - t <= 3.2 for w in wd) for t in fz): bad.append(f"{u} froze at {fz}, watchdog at {wd}")
            if any(not any(0 <= w - t <= 3.2 for t in fz) for w in wd): bad.append(f"watchdog of {u} at {wd} without a freeze ({fz})")
        weak = "supply 4.0" in scenario(n) or any(e[2] == "brownout" for e in ev)   # servo off by design, or a restart
        if not weak and not felt("B", QUIET): bad.append("the last squeeze of A was not felt on B")
        if not weak and not felt("A", QUIET + 20): bad.append("the last squeeze of B was not felt on A")
        on = {}
        shaky = max(float(x) for x in re.findall(r"tremor (\S+)", scenario(n))) > 0.45    # may send a false squeeze now and then
        for e in ev:
            if e[2] == "brownout": on.pop(e[1], None)      # the restart cuts the servo's power
            if e[2] == "servo_power":
                if e[3] == "1": on[e[1]] = float(e[0])
                else: on.pop(e[1], None)
                if CHAOS + 45 < float(e[0]) < QUIET - 25 and e[3] == "1" and not shaky: bad.append(f"servo of {e[1]} started at {e[0]}, nobody squeezed")
        bad += [f"servo of {u} still on at the end" for u in on]
        log = open(p + ".log", encoding="latin-1").read()
        for u in "AB":
            if not re.search(rf"^\s*(\d+\.\d+) {u} I \(squeeze\) idle: dozing", log, re.M) and not shaky: bad.append(f"{u} never dozed")
        late = [e for e in ev if e[2] == "led" and QUIET - 4 < float(e[0]) < QUIET and not e[3].startswith("off")]
        if late and not shaky and not any(e[2] == "brownout" for e in ev): bad.append(f"light on while it should be dozing: {late[0]}")
    return n, bad


if __name__ == "__main__":
    fails = 0
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        for n, bad in ex.map(one, range(a.first, a.first + a.runs)):
            fails += bool(bad)
            for x in bad: print(f"run {n}: {x}")
    print(f"{a.runs} runs, {fails} with a problem")
