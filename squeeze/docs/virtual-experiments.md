# squeeze: virtual bring-up and usability experiments

Before the boards are ordered, both experiments were run on the real firmware: unmodified, compiled twice
(the parent's and the child's build), in a simulated world with two units and two people. The bench, its models
and its limits are described in [`firmware/sim/README.md`](../firmware/sim/README.md). It runs in seconds:

```
cd squeeze/firmware/sim && make && make before
python3 experiments.py --tag after --sim sim            # this firmware
python3 experiments.py --tag before --sim sim_before    # the firmware as it was before these experiments (git HEAD)
python3 ../../hardware/tools/erc.py                     # static electrical checks
```

**Rev B (2026-12-24):** the board now runs from USB ([power.md](power.md)). Sections 1 to 7 describe rev A, with its battery and Qi charging, and
are kept as a record. What was run again for rev B is in [section 8](#8-round-5-usb-power).

**Sensor change (2026-12-21):** the experiments below ran with the BMP280, which can no longer be bought. With the BMP581 and its
new driver all of round 3's scenarios were run again, in live and pattern mode: every squeeze still arrives, and delays
and battery use are the same to within the runs' own scatter.

**Outcome:** the first round found **11 real problems**; ten were fixed at once. A second round
([section 4](#4-round-2-the-open-problems)) solved the rest: overlapping squeezes, battery life, the hug limit,
the low-battery rail warning, a pickup calling the partner (found by making the simulated people messier), and
it compiled the firmware with the real ESP-IDF.

| # | Found | Experiment | Fix |
|---|---|---|---|
| 1 | `bmp280.c` used `false` without `<stdbool.h>` (it would only compile by accident of the ESP-IDF include chain) | first compile | include added |
| 2 | Nothing on the bench says whether the hardware works: no report, servo never exercised | B1 | **self-test** at power-on with USB attached |
| 3 | The LED's perceptual curve squared each channel: the child's orange showed as **red** (the low-battery color) | B2, U2 | curve on the brightness, not per channel |
| 4 | "Connected" and "charging" were ~0.2 % PWM: **invisible** | B5, smoke test | visible floor; charging is now green |
| 5 | Asleep, the unit sampled pressure once per 2 s: a quick squeeze woke it **7 times in 30** | U4 | 10 Hz sampling in light sleep: **30/30** |
| 6 | After waking by a squeeze, a lagging baseline (the hand warms the air) made a **phantom 10 s squeeze** that swallowed the real ones | U2 trace | baseline from the 10 Hz doze samples, frozen during a rise |
| 7 | Squeezes made while the partner was waking were **lost**, and the 0.4 s "hello" swell was mistaken for a squeeze | U1, U2 | squeezes are **kept and replayed** with their rhythm; hello swell removed |
| 8 | A call nobody answers gave no feedback | U6 | "nobody answered": 3 quick blinks of own color |
| 9 | The partner's low battery was invisible on the other unit | U7 | short red flash every 4 s |
| 10 | A gentle 3 N squeeze could not wake a dozing unit | U9 | wake threshold 250 → 150 Pa (no false wakes in 1 h, U11) |
| 11 | A squeeze starting ≤ 0.25 s after the partner's is lost | U5 | first documented as inherent; **solved in round 2** (duplex sensing, section 4) |

![before / after: the child starts while both sleep](img/sim_child_wakes.png)

*U2 before and after. The child squeezes 3 times while both units sleep, then 3 times more. **Before**, the parent
felt only two things: the hello swell and a phantom squeeze. The LEDs showed red-looking colors. **After**, the parent
felt all six squeezes with their rhythm, the first three replayed ~1–1.8 s late. The child's LED shows calling, then
blue (connected); the parent's LED shows the orange invite.*

---

## 1. Bring-up

### 1a. On paper: `hardware/tools/erc.py` (33 checks on `parts.py`)
**32 pass, 1 warning, 0 fail.** The warning is the 200 mA charge current (section 6). It checks:
- **ESP32 boot:** EN reset delay 10 ms, GPIO2 and GPIO8 strapping pins held high, GPIO9 only on a test pad, USB D+/D− straight to the pins, CC pull-downs present.
- **Pin voltages:** VBUS sense 3.04–3.37 V (above the 2.48 V logic-high threshold, below the 3.6 V maximum); battery sense 2.10 V at 4.2 V (inside the 2.5 V ADC range).
- **Power:** boost output 4.95 V, enable stays off against the ESP32's own pull-up; charge current 201 mA; NTC and termination resistor present.
- **Parts:** decoupling on every rail; LED currents 5–12 mA over the battery range; I2C pull-ups; BMP581 address pin to GND (0x46); hardware standby current 8.1 µA.

- **3.3 V rail at the cut-off:** round 1 only warned that the RT9080 has ~100 mV of headroom below 3.5 V. The check
  is now numeric and reads the thresholds from `batt.h`: at the firmware's 3.30 V cut-off, a 350 mA Wi-Fi burst
  through the RT9080's dropout (250 mV max at 600 mA, ~0.42 Ω) leaves **3.15 V**, above the ESP32-C3's 3.0 V
  minimum. The servo stops at 3.40 V, so the boost never loads the cell below that.

### 1b. Simulated first power-up (`scenarios/bringup_*.txt`)
| Run | Before | After |
|---|---|---|
| **B1** USB attached, nobody holding | Boots, stays awake, LED calling. No report; servo never moved | **Self-test:** `battery 3980 mV: PASS`, `charger CHG: not charging`, `pressure sensor: 101322 Pa: PASS`, LED red/green/blue, servo rest → full → rest then 5 V off, `SELF-TEST PASSED (0 failures)`. Never dozes on USB |
| **B2** BMP280 not answering | Logs the error; still receives (felt 130 ms after the partner's squeeze). LED shows the partner's orange as red | Same, plus `pressure sensor: FAIL (no BMP280 at 0x76: check U4 soldering)`; colors correct |
| **B3** both powered, one squeeze each, then idle | Felt 110 ms (A→B) and 130 ms (B→A) after the squeeze started; boost on during playback, off ~1.2 s later; both sleep 90 s after the last squeeze | Same latencies and power-down; both doze 90 s after the last squeeze |
| **B5** on a Qi pad, charging | LED dark (faint amber at ~0.2 % PWM) | Faint **green** |

The bring-up checklist in [design.md](design.md) section 9 now starts with the self-test and points each `FAIL` at
a part.

---

## 2. Usability

**People:**
- **Parent:** holds their unit, squeezes firmly (20 N), and sends 3 patterns (2 squeezes; short-short-long; long + 3 quick). After a reply, they wait 2 s and send the next pattern.
- **Child:** copies what it felt, with the same count and ±20 % durations and gaps, at 8 N, 0.6–1.2 s after the pattern ends.

Unless stated otherwise, both units start dozing, as at bedtime.

| Run | What it tests | Before | After |
|---|---|---|---|
| **U1** the game (5 seeds) | 3 rounds from sleep | parent→child **6/9** felt, child→parent **4/6**, 2 of 3 rounds completed | **9/9 and 9/9, 3/3 rounds**, every seed; median 110–130 ms |
| **U2** the child starts, both asleep | 3 squeezes, then 3 more 10 s later | **2/6** felt (one was really the hello swell) | **6/6**: first three replayed 1.8 / 1.4 / 1.0 s late, then 105–125 ms |
| **U3** parent's unit on the table | Child calls; parent picks up 25 s later | Child's squeezes never woke its own unit (2 s sampling): nothing happened until pick-up; reply 665 ms | Parent's unit **glows the child's orange** from the call until picked up; reply felt in **120 ms** |
| **U4** a quick squeeze (0.25 s) while asleep, 30 random times | Wake reliability | **7/30** woke | **30/30** |
| **U5** both squeeze 0.1 s / 0.25 s apart | Overlap | Parent's felt 2/2; child's **0/2** | Round 1: same. Round 2: **2/2 and 2/2** (section 4) |
| **U6** child out of range | Feedback | Red-looking breathing, then dark | Own color breathing (calling), then **3 quick blinks**: nobody answered |
| **U7** child's battery at 5 % | Low battery | Child's unit blinks red; parent's unit shows nothing | Child's unit blinks red; **parent's unit flashes red every 4 s** |
| **U9** gentle squeezes 2–10 N (80 Pa/N) | Detection, asleep / awake | Asleep: only the hello swell counted; awake: missed up to 8 N (the phantom squeeze) | **All delivered from 2 N up**, asleep and awake |
| **U10** a 6 s hug squeeze | Hold limit | Plates relax after 4.07 s | Round 2: felt for the **whole 6 s** (eases to 40 % after 4 s) |
| **U11** held for 1 h, nobody squeezing | False wake-ups at the lower threshold | 0 calls | **0 calls** |
| **U8** battery | Standby / play | 2.58 mA dozing; 9.4 mAh per 5-min session; **4.4 days** at 3 sessions/day | Round 1: 2.76 mA dozing (10 Hz sampling), **4.1 days**. Round 2: 2.17 mA for 10 min after play, then 1.40 mA; **6.2 days** |

---

## 3. Limits of a virtual experiment

- **The ESP-IDF calls are stand-ins.** They copy the real names and signatures (ESP-IDF 5.3), so the firmware's
  logic runs, but they are not the real drivers. The same source now also **builds with the real ESP-IDF v5.3.6**
  for both roles with no warnings (section 4). Still to verify on hardware:
  - the light sleep ↔ `esp_wifi_stop/start` ↔ `esp_now_deinit/init` sequence and its timing (modelled at 35 ms);
  - the light-sleep current (modelled at 130 µA);
  - the BMP581 forced-x1 timing (datasheet 2.0 ms typical).
- **The physics is modelled, not measured:**
  - squeeze pressure 80 Pa per newton (sized to the CAD's 0.6–2.2 kPa);
  - plate push into a held hand 250 Pa/mm, felt at 4 N/mm, felt above 1 N;
  - warming air +0.34 kPa/°C;
  - servo speed 600°/s;
  - current figures per state.

  Bring-up step 5 of design.md section 9 measures the real squeeze pressure; retune `WAKE_PA` and `on_pa` with it.
- **The people are still models.** Round 2 gave them a steady grip when they pick a unit up and a hand tremor
  (U12, U13), but they still never drop, shake or throw it. A real 6-year-old will. The thresholds now learn each
  holder's tremor, but the 80 Pa/N figure still needs measuring (bring-up step 5).
- **Deep sleep** (now used only at a flat battery) keeps RAM in the simulator. On the chip only `RTC_DATA_ATTR`
  survives it. The firmware no longer relies on anything else across a deep sleep. The count of battery-sag restarts
  (section 7) uses `RTC_NOINIT_ATTR`, which the simulator also keeps.

---

## 4. Round 2: the open problems

Round 1 left six things open. This round solved each one in the firmware and checked it on the bench, again
against the previous firmware (`make before` = commit `34f31c2`). Making the simulated people messier, with a
grip and a tremor, found one more problem (U12, U13).

| Problem | Fix | Before (34f31c2) | After |
|---|---|---|---|
| **Overlap** (U5): a squeeze within 0.25 s of the partner's is lost, because the plates' own push looks like a squeeze | **Duplex sensing:** while its own plates move, a unit subtracts their pressure (cam lift × a learned Pa/mm, plus a margin). Whatever is left is the holder. The learned Pa/mm only moves up slowly, so a squeeze during playback can't teach it. A squeeze pressed against moving plates is sent at no less than 25 %, so it can still be felt | child's 0/2 | **2/2**, arriving 0.5–0.7 s later (after the partner's) |
| **Battery** (U8): 4.1 days | **10 Hz forced-mode samples** (5.5 ms) in light sleep. Listens every 2 s for the first 10 min after play, then every 4 s (`SQZ_DEEP_PERIOD_MS`, `SQZ_RECENT_S`). The "call" lasts long enough to reach a slow listener | 2.77 mA dozing, 4.2 days | **2.17 → 1.40 mA, 6.2 days** at 3 sessions/day |
| **Thresholds were guesses**: tuned for a model, not a hand | **Self-calibrating:** the on/off thresholds are max(configured, 4σ / 2.5σ) of the idle noise this holder makes. The wake threshold is max(100 Pa, 8σ) of the doze samples. Gentle squeezes still count from 2 N (U9) | — | U9 all forces; U11 0 false calls in 1 h |
| **Hug** (U10): plates let go at 4 s | **Hold easing:** after 4 s they ease to 40 % over 1 s and hold until 12 s, which still protects the servo | felt 4.1 s | **felt 6.05 s** (the whole hug) |
| **RT9080 warning** | Numeric check against the firmware's own cut-off (section 1a) | WARN | **PASS** (3.15 V worst case) |
| **Never compiled for real** | ESP-IDF v5.3.2 installed and both roles built (`idf.py build`, see the README). The C3-MINI-1U's 4 MB flash is now set in `sdkconfig.defaults` | — | **0 warnings, 0 errors**; 610 kB code |
| **New: a pickup calls the partner** (U12, U13). Picking the unit up (3–4 N grip and a tremor) woke it, and the tremor's peaks were sent as squeezes. Each tidy-up at night made the other unit swell | **Confirm before sending:** frames are held (≤ 10 s) until the squeeze is confirmed: 0.5 average level, or 0.6 for 40 ms, or a gentle squeeze released within 0.12–1.5 s. A weak rise held for 3 s is a grip: re-zero, learn its tremor, drop the held frames | U12 parent→child 6/9, pickup felt 1–2; U13 3 calls, felt 1 | U12 **9/9 and 9/9, 0 pickup calls**; U13 **0 calls** |
| **New: fast patterns merge** (seen in U1 once the child had a tremor): a gap under ~0.1 s between two squeezes was played as one | Playback keeps every pause between squeezes at **≥ 120 ms**. The queue catches up in the next long pause | (1 in 45) | U1 **9/9 and 9/9**, all 5 seeds |

**The cost:** latency from squeeze to felt is now **155–185 ms** (it was 110–130 ms), because a squeeze has to be
confirmed before it is sent. A faster rule (one sample above 0.7) saved 20 ms, but lost the overlap case again,
so it was not kept. For a game of copying patterns, the rhythm is what counts, and it is unchanged.

**Building the real firmware**
```
. ~/esp/esp-idf/export.sh            # ESP-IDF v5.3.6 (errata.md says why)
cd squeeze/firmware
./build.sh parent
./build.sh child
```

---

## 5. Pattern mode

A second mode, `SQZ_MODE_PATTERN`, *recognizes* a whole sequence of squeezes before anything is sent: it waits
for a 1.2 s pause, then sends the complete pattern in one frame (design.md section 7). The same usability runs,
on a bench built with the pattern mode (`make SIM=sim_pat TAG=pat MODE=PATTERN`, then
`python3 experiments.py --sim sim_pat --window 8`). The new rhythm measure compares, for each squeeze delivered,
how long it was felt with how long it was made, and the pauses between them (median error).

| Run | Live mode | Pattern mode |
|---|---|---|
| **U1** the game, 5 seeds | 9/9 and 9/9; felt 155–180 ms after each squeeze; length error 45–65 ms, pause error 0–10 ms | **9/9 and 9/9**; felt **3.0–3.3 s** after the first squeeze (the pattern, then the 1.2 s pause); length error **20–45 ms**, pause error 0–13 ms |
| **U2** child starts, both asleep | 6/6 | 6/6, as two complete patterns |
| **U5** overlap | 2/2 and 2/2 | 2/2 and 2/2 |
| **U9** gentle 2–10 N | all | all |
| **U10** 6 s hug | felt 6.05 s | felt 6.03 s |
| **U11** held 1 h | 0 calls | 0 calls |
| **U12** messy child | 9/9 and 9/9, 0 pickup calls | 9/9 and 9/9, 0 pickup calls |
| **U13** tidy up | 0 calls | 0 calls |
| **U8** battery | 6.2 days | 6.2 days |

Two problems found and fixed on the way:
- The first build played each squeeze as a flat step at its peak. The plates need ~0.1 s to return from full, so
  every squeeze felt **~125 ms too long**. The child's three quick squeezes, 0.15 s apart, were felt as **one long
  squeeze** (7/9 in two seeds). Fix: ease off over the last 80 ms of each squeeze, and keep every pause at least
  180 ms. Now 9/9 everywhere, and lengths come out closer than in live mode.
- The release check for a gentle squeeze looked for queued live frames, which pattern mode never queues, so gentle
  squeezes were thrown away. It now applies in both modes.

**Which to use:** live feels like holding hands, immediate and with every swell of the squeeze. Pattern gives
clean turns: the partner always gets a whole pattern, and a child who pauses to think mid-pattern (up to 1.2 s)
doesn't split it. Each unit has its own setting, so the parent's unit could be live and the child's pattern.

---

## 6. Round 3: what the bench had missed

An independent design review found faults the earlier rounds could not see, because the bench left them out: the battery
never sagged, the servo never stalled, the skin never leaked, and nobody plugged in USB later. These are now in the
model (`python3 experiments.py --only robust`), run against the previous firmware (commit `3617f04`) and this one.

| Run | Before | After |
|---|---|---|
| **R1** child's battery at 7.5 %, 20 squeezes | One reading under servo load looked empty: deep sleep after 1.3 s, **2/20 felt** | Three settled readings needed (`batt.c`): **20/20 felt** |
| **R2** 35 N grip while the plates are out, 5 times | Servo overloaded for up to **1.2 s**, 6.0 s in total | Plates give way: at most **0.1 s**, 0.5 s in total. The grip is still sent (5/5) |
| **R3** leaking skin (pressure decay time) | not modelled | 12/12 felt even at 0.2 s, but lengths are then wrong by 335 ms. From 0.5 s up the error is 17–70 ms |
| **B6** USB cable left in with a flat battery | Stayed on until the battery was drained (the simulator had wrongly assumed that USB powers the unit) | Off after about a minute, stays off until charged; no servo in the self-test |
| **R4** USB plugged in while dozing | Never wakes, so the port may not answer for flashing | Awake after 0.1 s |

The earlier runs were repeated in both modes: every squeeze that arrived before still does, and the battery estimate is
still 6.2 days.

**Also found in the review, outside the simulator's reach:**
- The servo's 5 V switched on during boot and flashing: the ESP32's pull-up (~45 k) beat the 100 k pull-down. Now 2.2 k.
- The build commands in `ordering.md` gave both units the parent's firmware. `firmware/build.sh` now checks each build.
- The blue and green LEDs had almost no voltage to spare on 3.3 V. They now run from the battery.
- Mechanics: loose screw posts, screws too short, unsealed screw holes, no drive between horn and cam, an unlocated mold
  core, and no room for the antenna. All redesigned; `hardware/mech/check_build.py` now checks for these.

**New model figures, all assumed:** 0.25 Ω for the cell, protection board and wires; servo stall at 26 N per plate; the
overload rule compares that with the grip plus 4 N per mm of lift.

## 7. Round 4: weeks of use, random abuse, weak batteries

```
make asan asan_pattern && python3 fuzz.py --runs 60          # random abuse; --sim sim_asanp --window 9 for pattern mode
python3 experiments.py --only robust                         # R5-R8
python3 ../../hardware/tools/power_sim.py                    # battery sag, 20 000 random units per battery level
```

| Run | Before | After |
|---|---|---|
| **R5** old or cold cell (0.6–1 Ω): the servo's start pulls the supply down | The chip restarts at **every** squeeze: 14 restarts, 0/14 felt | 1–2 restarts, then gentler squeezes: **13/14 felt** |
| **R6** the hand loosens, then squeezes again | The drop was learned as noise: 11 of 20 squeezes missed awake, 9 of 24 dozing, even firm ones, for 10 s and more | **24/24 and 24/24 felt** (one miss left: a light 5 N squeeze within 0.5 s of letting go of a hard 8 N grip) |
| **R7** switched on for weeks | From day 24.9 the light blinked "nobody answered" all the time (32-bit milliseconds) | Normal on day 25, 30 and across day 49.7, 12/12 felt |
| **R8** the pressure sensor drops out for 0.5 s | Restarts with its "no data" value, which read as a hard squeeze; deaf from then on | Started again within a second, 1/1 felt |

- **A shaky hand** (0.6 N tremor and up) woke a unit within seconds of dozing off. It now takes the learned tremor along.
- **Random abuse** (`fuzz.py`): squeezes, damaged and fake radio frames (up to 200 a second), lost frames, chips dropping off
  the bus, USB and charger coming and going, weak cells, any uptime. After a quiet spell each unit squeezes once, and it
  must be felt. 110 runs of the final firmware across both modes with memory-error checks: no memory errors, nothing stuck. One unit woke once
  too often, when its sensor was missing at the moment of a battery restart.
- **Battery sag** (`power_sim.py`, share of random units that would restart as the servo starts):

  | Battery at rest | 20 °C | 20 °C, radio sending at that moment | 5 °C |
  |---|---|---|---|
  | 3.4 V | 5 % | 33 % | 69 % |
  | 3.6 V | 0 % | 7 % | 44 % |
  | 3.8 V | 0 % | 0.1 % | 24 % |

  So the once-a-second heartbeat now waits while the plates move, and the unit reacts to a sag restart: the servo moves at
  half, then a third of its speed, and after three restarts in a row it uses only the light (red blink) until it is charged. The
  servo's peak current (0.6–1.1 A) and the cell's resistance (0.18–0.40 Ω, up to double when cold) are **assumptions**. The console says
  `restarted: the battery sagged` when it happens.
- **Chassis floor:** it was printed solid, so no wire could reach the board and no squeezed air the pressure sensor. The fit check only
  looked for overlaps. It now has two openings (126 mm²), and `check_build.py` checks for them.
- **Plates and battery:** a grip pushes below the plates' stops, so the back plate could tip onto the battery (0.33 mm away,
  about 16 N by hand calculation). Each plate now has a foot that meets a post on the chassis floor. The plates, cam, housing, floor and
  columns are stronger too: see "Strength" in design.md.
- **Charging heat**, estimated by hand: 0.25–0.5 W lost in the unit over ~120 cm² of surface, so the battery ends up
  roughly 10 °C above the room. Feel it at bring-up.
- **Battery ends:** a fingertip could press on the soft battery through the skin at its two rounded ends, found by a search with round
  tips in the CAD. Two solid guards now fill that space, at the same outside size: 0 of about 9 200 paths reach it. The first version, a thin
  shell with one screw, failed badly in the stress test (factor 0.12 at 100 N, 3 mm of movement). The solid one reaches 2.8 and moves 0.12 mm.
- **Resin:** the strength figures came from general values for printed resin. With the strength of a tough resin (8001, 48 MPa) the frame
  drops to 1.5 and the cam to 1.8, so only the guards are printed in it, and the frame in the stronger 8228. See "Strength" in design.md.

## 8. Round 5: USB power

Rev B's firmware on a simulated 5 V source and cable. All figures are simulated.

| Run | Result |
|---|---|
| **B1** first power-up on a computer | Self-test: 5 V, pressure, LED, servo sweep, two quick pushes. All pass |
| **B1b** the same through a thin cable (1.2 Ω) | The self-test **fails and names the cable** |
| **B6** wall adapter (no computer) | No self-test; awake in under 2 s |
| Game, live, 5 seeds | 9 of 9 squeezes felt each way, every time |
| Quick squeezes on a dozing unit | 30 of 30 |
| Overlap: squeezing back while the partner's squeeze still plays | Starting 0.25 s after it: felt. Starting **0.1 s after it: missed** (rev A's smaller air space caught it) |
| Weak supply, 4.4 V at rest | Red blink on both units; every squeeze still delivered |
| Very weak supply, 4.1 V | Plates stay still, light only |
| Cable up to 1.8 Ω in all | 14 of 14 felt, no restarts |
| Cable of 2.5 Ω | 2 restarts, then gentler pushes: 13 of 14 felt |
| Current at 5 V | 2.3 mA dozing, 1.5 mA after 10 min; 9.9 mAh per 5-minute session; about 66 mAh a day |
| Random abuse (`fuzz.py`) | 30 runs of the final firmware in both modes with memory-error checks: no memory errors, nothing stuck |

Rev B's case holds 10 % more air, so the same grip gives 10 % less pressure. The runs above include that. Gentle 2 N squeezes still arrive.
The missed overlap is on the edge of the detection margin, which has to be set from real measurements anyway (design.md §11, "Duplex margin").

`power_sim.py` covers the electrical side: 20 000 random units per cable, results in [power.md](power.md). `erc.py`: 34 checks, all pass.

**Changed because of it:** the self-test no longer needs a USB voltage pin: it looks for a computer on the data wires. The battery rules became
supply rules (`supply.c`), with the same protection against judging the voltage during a servo push. Charging, deep sleep at an empty battery and the charge monitor are gone.

**Not covered:** a real power bank's switch-off at small loads, real cables and contacts, and the servo's real current. See the bring-up list in design.md.

## 9. Round 6: the servo current monitor

U6 (INA232) was added so that the unit notices a servo close to stalling by itself. The simulator now has the chip, a jammed mechanism (`B at 8 jam 1`) and
the servo's starting surge (0.9 A), which must not count as a stall.

| Run | Before | With the monitor |
|---|---|---|
| **R9** 35 N grip while the plates are out, 5 times, pressure sensor dead | Overloaded for up to 1.2 s, 6.0 s in total | At most **0.17 s**, 0.7 s in total |
| **R9b** the same, sensor working but the skin torn | Up to 1.2 s, 6.0 s in total | At most 0.17 s, 0.7 s in total |
| **R2** the same with a working sensor | The pressure rule gives way in 0.1 s | Unchanged: the monitor is only the backup |
| **R10** jammed mechanism, 12 squeezes against it | Pushes against it every time: up to 1.6 s, 18.7 s in total | 6 attempts of at most 0.4 s, each after a longer wait. Freed: it plays again when the last wait is over (2 of 3 squeezes felt) |
| All other runs (game, overlap, gentle, hug, sag, thin cable) | | Same results, and no false alarm |
| Random abuse, now with jams and a current monitor that drops out | | 70 runs of the final firmware in both modes: no memory errors, nothing stuck |

`erc.py`: 39 checks, all pass. **The limit of 400 mA is a guess**, because the model's servo figures (128 mA pushing, 500 mA and more stalled) are assumed: measure and set it at bring-up.

## 10. Round 7: frozen software

The main loop is now watched by the chip's watchdog timer: 3 s without a check-in restarts the chip. The simulator can freeze a unit's program at any moment
(`B at 10.6 freeze 1`) while its pins and the servo signal carry on, as on the chip. A restart now also clears the program's memory, as on the chip.

| Run | Before | With the watchdog |
|---|---|---|
| **R11** frozen in mid-push | Plates stay out until unplugged; no more squeezes | Restart after 3.0 s, plates back after **3.2 s**; the next squeeze is felt both ways |
| **R11** frozen while waiting, or while dozing | Dead until unplugged | Restart after 3.0 s and 3.1 s; the next squeeze is felt both ways |
| **R11** frozen in mid-push with a computer attached | The same | The same, and the servo test does not run again by itself |
| All other runs | | Same results, and no restart without a freeze |
| Random abuse, now with freezes | | 244 runs in both modes: every freeze ended in a restart, nothing stuck, no memory errors |

All three builds (parent, child, pattern mode) compile with ESP-IDF v5.3.6, 0 warnings, with the watchdog settings in place.

**Not covered:** the watchdog here is a stand-in. The real one is checked at bring-up (design.md section 9).

## 11. Round 8: timing and digital signals

**Waveforms** (`hardware/tools/timing_sim.py`, with ngspice): 18 checks, all pass. Real bit patterns go through the board's resistors, protectors and track capacitance,
and are decoded again at the other end. Resistor values come from `parts.py`, the clock from `board.h`, and the register arithmetic from ESP-IDF v5.3.6.

![waveforms](img/timing.png)

| Signal | Result |
|---|---|
| Sensor wires (I2C) | **Found:** at the 400 kHz set before, ESP-IDF holds the clock low for 1.25-1.28 us, and the current monitor needs 1.30 us. Now 300 kHz: 1.67 us or more, every other limit kept with 10 to 50 pF per wire |
| USB data, both ways, 0.5 to 3 m of cable | No wrong bit; at least 2.9 V where 0.2 V is enough |
| Plugging in | Reset released at least 4.4 ms after the 3.3 V is steady (0.05 ms needed); boot pins high before that |
| Unplugged for a moment | The reset pin alone misses gaps under about 0.1 s. The chip's brownout detector (on by default) has to catch those: checked at bring-up |
| Servo pulses | Steps of 0.12 deg. In 5 % of starts the servo's 5 V is still rising during the first pulse: a twitch of 0.2 mm at most |
| Main loop | About 2.4 ms of work in every 20 ms (estimated) |
| Waking a dozing partner | Never missed on a clean channel; at 10 % radio loss about 4 % of calls fail (not used while `SQZ_STAY_AWAKE` is set) |

**The two-unit bench** treated every call as instant. Now transfers, readings and log lines take time, `vTaskDelayUntil` catches up after a delay as FreeRTOS does, and the sensor
wires can be shorted or held. That showed four problems, all fixed in the firmware:

| Run | Before | Now |
|---|---|---|
| **R12** sensor wires shorted for 10 s | Every turn of the loop took 50-150 ms instead of 20 | Two late turns a second (70 ms); the partner's squeezes are still felt, 4 of 4 |
| The short goes away | About 380 missed turns ran at once: two false stall alarms | The loop goes on from there; no false alarm |
| The next push after a sensor fault | Could echo back to the sender: with a dead sensor the unit learned that its plates add no pressure | It learns only while the sensor works |
| **R12** a chip holds the data wire at power-on (possible after a restart in mid-transfer) | "Sensor missing": the unit could not send until unplugged | Tried three times, then every second; works from the start |
| All other runs | | Same results; delays within 20 ms |
| Random abuse, now with sensor wire faults | | 180 runs in both modes: nothing stuck, no memory errors |

All three builds compile with ESP-IDF v5.3.6, 0 warnings. **Not covered:** the chips' real edges and delays, noise from the servo on the sensor wires, and the radio itself.

## 12. Round 9: command line, saved settings, crash record

How to use them: [console.md](console.md). The bench can now type on a unit's computer, keeps saved settings through restarts, and stores a crash record.

| Run (**R13**, typed at the child's unit) | With a computer | The same typing without one |
|---|---|---|
| `servo 80`, `push`, `squeeze` | Plates out and back; a push felt; the partner feels the squeeze | Nothing moves |
| `set stall_ma 5`, `set yield_pa 0` | Refused | |
| `save`, then `reboot` | The saved value is back | |
| `servo 110` against a strong hand | The overload ends after 105 ms: the protection works here too | |
| `save` while the plates are out | Refused: writing to flash would hold up the stall protection | |
| `servo 80`, then `freeze` | Restart, plates back after 3.1 s | |
| A normal squeeze after all that | Felt | Felt |

All other runs give the same results as before. Random abuse, now with commands, wrong values and rubbish typed in: 90 runs in both modes, nothing stuck, no memory errors.
All three builds compile with ESP-IDF v5.3.6, 0 warnings, 20 % of the app's space free. In the machine code, a crash switches the servo off before anything else is written.

**Not covered:** the real USB console, flash and crash record, and the debugger: checked at bring-up (design.md section 9).

## 13. Round 10: a bug hunt, and unit tests for the chip side

Every firmware file was read again, and each suspicion tried on the bench before anything was changed.

| Bug | Before | Now |
|---|---|---|
| Pattern mode: a unit restarts (unplugged for a moment), and its pattern counter starts again. The partner took the new pattern for a repeat | First pattern after the restart lost at 50 of 50 moments tried, if the two numbers matched | 0 of 50 lost: only the same number within 1 s is a repeat |
| Live mode: the unit restarts and hears the partner before it has said that it is new. Its messages looked old | First squeeze after the restart lost at 1 of 50 moments | 0 of 50: it always says so first |
| Pattern mode: ten or more squeezes that end in a long hold did not fit the playback queue | Nothing felt, though the sender's light said "sent" | Played in full; the build stops if the longest pattern does not fit |
| Command line: a tab between words was dropped, Esc before Enter swallowed the Enter, `led 0x1234` was taken for a color | | Fixed |

**R14** repeats the restart at ten moments. The first version of the second fix added one more restart on a very thin cable (2.5 ohm), because the greeting went out together with
the first servo push. It now goes out about 25 ms earlier.

**Unit tests** (`make -C firmware/test`, 3 s, with memory checks): besides the logic, they now cover the command line, saved settings, servo, LED, supply, both I2C chips and the radio.
`make -C firmware/test coverage` lists the lines no test reaches: 92 % or more of every file is reached. `main.c` is tested on the bench instead. To test the tests, the code was broken
on purpose in 27 places: all 27 were noticed.

All other runs give the same results: every squeeze is still felt, and delays and lengths moved by one 20 ms turn of the loop at most; 90 new random runs in both modes: nothing stuck, no memory errors. All three builds compile with ESP-IDF v5.3.6, 0 warnings.

## 14. Round 11: checks that say pass or fail, and a grip bug

`experiments.py --check` now ends with PASS or FAIL for each requirement, so that a changed result can't go unnoticed. Broken on purpose (stall protection off, no greeting after
a restart), exactly the matching requirements fail.

**A flaw in the bench.** In the memory-check build, the firmware read its commands from the real terminal, not from the simulated USB port. So the 90 random runs of sections 12 and 13
were made without the typed commands they claim. Fixed, and the build now stops if it happens again. The same 90 runs, now with typing: nothing stuck, no memory errors.

| Bug found on the way | Before | Now |
|---|---|---|
| While the plates push, a unit learns how much of the pressure is its own push. A hand that shifted during a push taught it wrong, and later pushes looked like squeezes | Up to 9 squeezes in 14 sent back that nobody made, in both modes | None after a hand that loosens. One at most after a hand that tightens: gripping harder does look like a squeeze |

**R15** repeats this with a hand that changes its hold at 48 moments. Real squeezes during the partner's push arrive as before. All other runs give the same results.

## 15. Round 12: an independent review, and plates that stay out without power

The review agent `squeeze-skeptic` found that the bench took for granted what it should have tested: that an unpowered servo is turned back by the plate bands. At the parent's
full squeeze the cam stands at its dead point, where no push on the plates can turn it. The bench now assumes the worst: without power the plates stay where they are.

| Problem | Before | Now |
|---|---|---|
| Freeze, crash or restart at full squeeze | Plates out until the partner's next squeeze (or until replugged, after three weak-supply restarts) | Every start first drives the plates in: 3.3 s after a freeze |
| Unplugged at full squeeze, plugged in again | Plates stay out, except on a computer | In within 0.3 s of getting power |
| 1.8 ohm cable: the radio's once-a-second message at the very moment a push starts | Could restart the unit, seen once in 14 squeezes | The message waits until the push is over |

**R16** freezes and replugs both units at full squeeze. **Not solved:** while a unit has no power, its plates can stay out. On a cable so bad that the homing move itself restarts the unit
(2.2 ohm in the bench), they stay out until the next push. How easily the real servo turns without power is to be measured at bring-up (design.md section 9).

A squeeze to a sleeping partner is felt up to about 2.3 s later: it listens every 2 s. The limit in the check is 2.5 s; an earlier limit of 2 s only passed by luck of timing.
