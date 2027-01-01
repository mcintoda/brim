# squeeze: system design (rev D, USB powered)

Two identical hand-held pebbles. Squeeze yours and the other one squeezes its holder's hand
with the same rhythm and strength, live. It recreates a game: one person squeezes a pattern
into the other's hand, the other squeezes it back, then the pattern changes. The device only
**passes squeezes back and forth**. It doesn't score, judge or record anything.

Scope: a **one-off pair** (a parent's unit and a child's unit) with a finished, giftable enclosure.
Nothing here is aimed at certification or volume production. Section 10 notes what would change for that.

![outside, inside, exploded](img/unit_views.png)

---

## 1. Requirements

| # | Requirement | Design response |
|---|---|---|
| R1 | Sense a squeeze, including how hard, from a 6-year-old and from an adult | The whole unit is one sealed air volume under a soft silicone skin. A BMP581 pressure sensor reads the rise (0.6 to 2+ kPa). Auto-ranging makes each holder's strongest recent squeeze full scale |
| R2 | Reproduce it as a squeeze in the other hand, not a buzz | Servo and oval cam push two curved plates 3 mm outward into the palm and the fingers, in proportion to the partner's squeeze |
| R3 | Work apart (different rooms) | ESP-NOW radio between the two ESP32-C3s: no router, no app, no pairing step, about 5 ms latency. Section 6 covers range and the option of working across the internet |
| R4 | Pass back and forth, no judging | Turn-taking: whoever squeezes first has the floor until they let go. No scoring logic exists |
| R5 | Nice enclosure | Soft-touch cast silicone in each person's color, glows from inside, no buttons, no seams on the grip. A USB-C socket sits in the bottom, and nothing sticks out |
| R6 | Safe for a 6-year-old | Travel-limited actuator (3 mm, under 2 mm of silicone). No pinch points: the skin covers every moving part. No battery inside: 5 V only, with a fuse and a surge clamp. Child's unit squeezes more gently. **A cord is a hazard of its own: supervised use only** (section 10) |
| R7 | Easy to live with | Runs from any 5 V, 2 A USB source, never needs charging ([power.md](power.md)). Sleeps by itself and wakes when squeezed or when the partner squeezes |

### Left out on purpose
- **Buttons and screens.** A squeeze wakes it, and the LED says what is going on.
- **A phone app.** Nothing to configure. The two units are paired by a shared secret at build time.
- **A battery.** No small enough cell with public safety papers was found, and a power bank or adapter does the job ([power.md](power.md)). The price is the cord.
- **Vibration motor.** It would be a buzz. The plates already give the "your partner is here" cue.

---

## 2. Architecture

```
                 squeeze                                   partner's squeeze
   hand ──► skin ──► air pressure ──► BMP581                 ──► servo ──► cam ──► plates ──► hand
                                         │ I2C 50 Hz              ▲ PWM          (3 mm)
                                         ▼                        │
     5 V USB source ──► USB-C socket ──► fuse, clamp ──► 3.3 V ──► ESP32-C3-MINI-1 ──►  RGB LED (through the silicone)
     (bank or adapter)                    │                  │  grip.c  turn.c  shaper.c
                                          └─► switch ─► servo│
                                                             ▼
                                 ESP-NOW broadcast, 12-byte frames ◄┄┄┄┄► the other unit
```

Both units run the same firmware. One build option (`SQZ_ROLE`) picks its color and how hard it squeezes.

---

## 3. Sensing: sealed air under a soft skin

> The first prototype has a pumped-up balloon in a woven cover instead of the silicone skin: [balloon_skin.md](balloon_skin.md).
> **The table below leaves out that a soft wall bulges under pressure**, silicone too, so real squeezes will read lower than it says. Measure them at bring-up.

The silicone skin is cast as a one-piece hood. Its bottom lip snaps into a groove on the rigid base and
is sealed with a bead of RTV; an O-ring under each screw head seals the three screw holes, and a rubber ring
seals the pocket of the USB-C socket. Everything inside is one air volume: **49.8 cm³** of air, according to the CAD
(`fit_and_render.py`). Over the two plates there is a **1 mm air gap** under the skin. A squeeze pushes the
skin into that gap and the pressure rises:

| Squeeze (CAD estimate) | Volume change | Pressure rise |
|---|---|---|
| skin pressed 0.3 mm over half the plates (light, child) | 0.28 cm³ | **+0.6 kPa** |
| 0.6 mm over half | 0.55 cm³ | +1.1 kPa |
| 0.9 mm over 60 % (firm, adult) | 0.99 cm³ | **+2.1 kPa** |

The BMP581 at x4 oversampling has 0.4 Pa of noise, and air moving in the hand adds a few Pa, so even a light squeeze is about 100 times the noise.
The firmware (`grip.c`) handles:

- **Baseline tracking.** Body heat (+1 °C ≈ +0.34 kPa), the weather and the plates' own heating move the
  pressure slowly. The baseline follows with a 4 s time constant when nobody is squeezing (1 s when the
  pressure is falling). A "squeeze" that lasts more than 10 s is treated as drift and re-zeroed.
- **Hysteresis, self-calibrating.** A squeeze starts above +150 Pa (or 4σ of this holder's idle noise:
  sensor plus hand tremor, whichever is higher) and ends below +80 Pa (or 2.5σ).
- **Pickup vs squeeze.** Frames are held until a squeeze is confirmed: 0.5 average level, or 0.6 for 40 ms, or a
  gentle one released within 0.12–1.5 s. A weak rise held for 3 s is a changed grip (the unit was picked up):
  it re-zeroes, learns the tremor, and drops the held frames, so tidying up never calls the partner.
- **Auto-range.** The strongest rise in the last ~30 s is full scale, with a floor of 800 Pa. A child's
  firm squeeze and an adult's firm squeeze both send "1.0", so neither has to squeeze harder to be felt.
- **Duplex.** While the unit's own plates move, it subtracts their share of the pressure (cam lift × a learned
  Pa/mm, plus a margin) and keeps the baseline still. Whatever is left is the holder squeezing back
  (section 7).

**Altitude:** a sealed unit balloons slightly in an airplane cabin (about −25 % pressure). It is fine in a car or a house.
A flight is untested. If that matters, a 0.2 mm pin vent in the base would equalise in about a minute and
would cost roughly 5 % of the signal on a 3 s squeeze.

---

## 4. Actuation: the cam and the plates

![cam section](img/unit_cam_section.png)

- **Servo:** **MG90S** (metal gears, 180°; DiGiYes 2-pack, ordered), standing in the chassis cradle (cut off its mounting tabs), shaft up. The same-size
  SG90 has plastic gears, which a strong hand can strip.
  Seller's figures: 22.8 × 12.2 × 28.5 mm, 13.6 g, 2.2 kg·cm (0.22 N·m) and 0.11 s per 60°, both at 4.8 V; supply 4.8–7.2 V; 0–55 °C; brown or
  dark gray = GND, red = 5 V, orange = signal. The notch for its cable is open from the servo's bottom to the top of the cradle.
- **Cam:** an oval, 18 × 12 mm (semi-axes 9 and 6), 4 mm thick. The servo's stock two-arm horn, trimmed to 10 mm,
  sits in a matching pocket in the cam and is epoxied there, so the arms carry the torque. At rest the cam's short axis faces the plates. Turning it 90° pushes each plate out **3 mm**.
- **Plates:** two curved plates (25 × 44 mm, 2.4 mm at the edges, with a solid flat back) that follow the inside of the skin, one under the palm and
  one under the fingers. Each has a boss that slides in a tunnel in the cam housing, so the plates
  translate straight out (no hinge).
- **Return:** two pegs on each plate's inner face, high up at z = 55 mm. A 10 × 1.5 mm silicone O-ring is stretched
  across to the opposite plate's peg on each side, so the plates follow the cam when the servo turns it back (they can't turn the servo themselves, section on plugging in and out).
- **Stops:** at rest the plates sit on the cam housing, 0.15 mm clear of the cam. A hard grip on a resting unit goes into
  the housing, not into the servo's gears. A hand pushes lower than the housing, so each plate would tip inwards at the
  bottom. A foot on each plate meets a post on the chassis floor before that (0.15 mm gap).
- **Servo bar:** a printed bar with two M2 × 6 screws closes the open side of the cradle, where the battery used to hold the servo.
- **Strength** (estimated by finite elements, target factor 2, nothing built), with general values for printed resin:

  | Load | Factor |
  |---|---|
  | 300 N hand grip: plate | 2.13 |
  | 300 N hand grip: chassis | 2.18 |
  | 200 N low on a plate | 2.14 |
  | 60 N sideways on the housing | 2.21 |
  | Servo stalled: cam | 2.21 |
  | Plug pushed in, 40 N: chassis pins | 4.7 |
  | Plug pulled, 40 N: base | 4.7 |
  | Plug knocked sideways, 20 N at 12 mm out: base's pocket | 3.9 one way, 3.0 the other |

  These are for resin parts printed upright (the plates on their long edge), and a solver that also counts weaker layers, so they are lower than the figures given for rev B.
  Rev C's chassis has a tapered pad under its floor and thicker plate stops to stay above 2.
  (Two board pins have since moved by 0.2 and 0.8 mm, and the hole for the old antenna plug is closed; the calculation was repeated with the new chassis: hand grip 2.08, side push 2.22, plug pushed in 4.43. Repeated again with the taller notch for the servo's cable: 2.24, 2.22 and 4.23. With the light pipe's guide and ring: 2.17, 2.15 and 4.73.)

  **Plug pushed in, the board itself** (hand estimate): it bends between the chassis pins by about 740 microstrain at 20 N, a plug's usual limit, and 1480 at 40 N. Small
  ceramic capacitors are usually kept below 1000 to 2000. Push the plug straight in, without force.

  **Not met:** 300 N on the plates while they are out, all of it on the cam (0.9 to 1.4, rev B's figures); harder cases of your own on the 3D page: about 440 N on a
  plate (0.5), the same grip on the chassis (1.9), 3.5 N·m on the cam (0.13).
  **Not calculated:** the solder joints when someone levers on the plug. The floor's pocket is meant to take that, if its ribs fit the socket closely. Don't stand the unit on its plug, and don't pick it up by the plug.
  Drops, wear, screws and glue are not covered.
- **Giving way:** if the holder squeezes harder than `SQZ_YIELD_PA` (1.5 kPa, about 19 N in the model) for 0.1 s while the
  plates are out, they go back onto the stops until the hand lets go. So a strong adult grip during the partner's
  squeeze ends that squeeze early.
- **Near stall:** U6 measures the servo's current 50 times a second. More than `SQZ_STALL_MA` (400 mA) for 0.15 s with the servo standing still,
  or for 0.4 s while it runs, and the plates go back too (`stall.c`). It doesn't need the pressure sensor, so it still works if the skin
  tears or the sensor fails, or if the mechanism jams. They stay back until that squeeze is over, for at least 1 s; if it keeps
  happening the wait doubles, up to 30 s. In simulation a strong hand that the sensor can't see overloads the servo for 0.17 s at most, instead of 1.2 s.
  400 mA is a guess half way between pushing and stalled: set it from the self-test and the console.
- **Proportional:** the partner's level 0–1 maps to plate travel through the inverse of the cam's lift
  curve (`shaper_cam_inverse`), so half a squeeze gives half the travel. The servo is slew-limited to
  600°/s (an MG90S's full speed is about 0.1 s per 60°).
- **Strength:** the travel limits how hard it can squeeze, not the servo's torque. The plates can move
  at most 3 mm, through 2 mm of Shore 10A silicone. Hand tissue at 2–5 N/mm caps the push at roughly
  6–15 N, a gentle hand squeeze. The **child's unit** uses 65° of cam instead of 90°
  (`SQZ_SWELL_DEG`), which gives about 2.55 mm. The skin moves 1 mm less than the plates, because they first close the air gap.
- **Hold limit:** after 4 s of continuous squeeze the plates ease to 40 % over 1 s and hold there, then let go
  at 12 s. A long hug is felt all the way through, and the servo never stalls hot against a hand.

![section x = 0](img/unit_section_x0.png)

### Alternatives considered
| | Verdict |
|---|---|
| Vibration (LRA) | Feels like a phone, not a hand. Rejected for the main output |
| Pump and bladder | Soft and lovely, but takes about 1 s to fill, which is too slow for quick patterns. Also noisy |
| Shape-memory wire | Slow to relax (seconds) and hot |
| **Servo and cam (chosen)** | Fast (about 100 ms), proportional, cheap and available. Risk: gear whine (section 11) |

---

## 5. Electronics

One custom board per unit, **assembled by JLC** (4 layers, 1.6 mm, parts on both sides): an ellipse 43.2 × 33.2 mm that
sits in the base pocket, with notches for the two base screws. The netlist, part by part,
is in [schematic.md](schematic.md). It is generated from `hardware/tools/parts.py`, which also builds the board.

![board](img/pcb_layers.png)

**Rev D** moves the light from a break-off tab and a cable onto the board, under a light pipe; the rest is rev C's checked layout (`rev_d.py`). **Layout:** the USB-C socket stands upside down in the middle of the underside, with its CC resistors, static protectors and fuse beside it; everything else is on top
The module sits left of the middle with its antenna at the back edge (away from the USB-C socket and the front screw), the pressure sensor at the left,
the light at the right, near the front. 4 layers (F.Cu signals, In1 solid GND, In2 signals, B.Cu GND pour + a few tracks),
335 track segments and 110 vias. **DRC:** 0 unconnected, 0 clearance / edge / hole errors.
The 5 V path is 0.8–1 mm wide plus copper areas; `stitch.py` adds ground vias so that the ground layers stay tied together.

How it was routed (`hardware/tools/`): `gen_pcb.py` places the parts, lays the 5 V path first in wide tracks, puts a ground via beside
every ground pad, the USB lines and what had to go round the socket, and carries over rev B's finished tracks elsewhere (`OLD_BOARD`); `tidy.py` redraws every track (45° steps, no acute corners, square or corner entry into pads); `widen.py` widens the
power tracks and adds copper areas on the 5 V path; `stitch.py` adds ground vias; `drc.py`, `check_tracks.py` and `check_dfm.py` measure the result. **The KiCad file is the one to order from.**
Ground pads have thermal reliefs (0.3 mm spokes, 0.25 mm gap), so small parts heat evenly and wires can be soldered. The exposed pads of
U1 and U3 are solid on purpose: they carry heat.

| Block | Part (LCSC) | Notes |
|---|---|---|
| Radio + MCU | **ESP32-C3-MINI-1-N4** (C2838502) | Antenna on the module, so nothing to plug in or stick on. It lies at the back edge of the board; the whole strip there (43 × 8 mm) has no copper on any layer. Espressif would like 15 mm free of metal all round, which this case can't give: the servo is about 9 mm above it, the USB-C socket 4 mm in front. So the range is less than the plug-in antenna's, by an amount only a test will show (§9). The ESP32-C3-MINI-1U with a plug-in antenna has the same pads and pins, but it is a different board layout |
| 5 V input | **HRO TYPE-C-31-E-17** (C7424785): upright 16-pin USB-C socket, 6.0 mm high, with a rubber sealing ring, 5 A; 5.1 k from each CC pin to ground, so a USB-C source gives 5 V; fuse **nSMD200-12V** (C22436017: holds 2 A, trips at 3.5 A); surge clamp **SMF5.0A** (C151296: 9.2 V at most) | Plugging in a live cable rings up to about twice 5 V: everything on the 5 V rail is rated above the clamp. Only 10 µF at the plug, the USB limit |
| 3.3 V | **TI TLV767-33** (C2848334), 1 A, 16 V input | Takes the clamp voltage without help, which most small regulators don't. 80 µA at rest: irrelevant on USB |
| Static from the balloon | No extra part | Latex rubbed on cotton or skin charges easily, most in dry air. Latex, cloth and the printed case are insulators, and no metal of the board is within reach except the USB-C shell and pins. The metal that can be touched is that shell (soldered to ground) and the three base screws, whose nearest point is about 1.2 mm from the board's edge, where the copper is mostly the ground layer. D2–D4 protect the USB lines and 5 V. Not tested: §9 |
| Squeeze sensor | **Bosch BMP581** (C5362283), I2C 0x46 | Inside the sealed volume. It replaces the BMP280, which Bosch discontinued and JLC no longer has. 0.4 Pa noise at x4 is plenty for kPa signals. No copper pour, vias or solder mask under it, as Bosch asks |
| Servo switch | **TI TPS22810** (C205990), 10 nF on CT, 2 × 22 µF (25 V) and a surge clamp **D6** (SMF5.0A, C151296) behind it | D6 takes what the servo motor feeds back when it brakes or a hand pushes it: 9.2 V at most. Disconnects the servo at rest and discharges its supply. Turns on in about 1 ms at 0.2 A, so the 44 µF don't pull the USB voltage down. EN has a **2.2 k** pull-down: the ESP32's GPIO20 has a ~45 k pull-up after reset, and 2.2 k keeps EN far below its 1.1 V threshold while it boots, is flashed or sleeps |
| Servo current | **TI INA232** (C5447660; it replaced the INA226, which was nearly sold out at JLC), I2C 0x40, across **R19** 50 mΩ 1 % (C42389461) in the servo's red wire | Reads up to 1.64 A in 0.05 mA steps, averaged over 18 ms. It sits behind the 2 × 22 µF, so it sees the servo alone. Costs 55 mV at 1.1 A. Off while dozing |
| LED | **XL-1615RGBC** common-anode RGB (C965840) on the main board, under the light pipe | A clear 3 mm acrylic rod, 56.7 mm long, stands 0.7 mm above the LED and carries its light past the servo to the top. It rests on a solid ring inside a collar round the LED, and a dab of epoxy at the top guide stops it lifting out. Estimated: about 60 % of the LED's light goes up the rod. It comes out about 15 mm to one side of the middle, 6 mm under the sock, as a soft patch ([picture](img/light_look.png), an estimate by `light_look.py`). Not built or measured. Anode on 5 V through two diodes in series (**BAV99**, C2500), about 3.6 V: blue and green need ~3 V, and with 5 V straight on the anode the pins of an unlit color would see too much. Cathodes go through 220/100/100 Ω to GPIO3/4/5 (active low) |
| USB data | On the socket's D− and D+ | For flashing and the self-test. The module's own USB pins face the socket, so the lines are only about 12 mm long. **D2, D3** (TPD1E10B06, C2987697) sit 4 mm from the socket's middle, right on the lines, and lead static to ground through their own vias; then come **R20, R21** (22 Ω, C25092) next to the module, as Espressif's guidelines suggest, so little of a discharge reaches the chip. D+ and D− run side by side on the underside. At this length and at USB full speed (12 Mbit/s) the impedance hardly matters, so the lines are plain 0.2 mm tracks |

### Pins (`firmware/main/board.h`)
| GPIO | Use |
|---|---|
| 0 | 5 V input × 56/156 (100 k / 56 k + 100 nF), ADC1_CH0 |
| 1 | unused |
| 2 | strapping: 10 k pull-up, unused |
| 3 / 4 / 5 | LED red / green / blue (active low) |
| 6 / 7 | I2C SDA / SCL (4.7 k pull-ups) to the BMP581 (0x46) and the INA232 (0x40) |
| 8 | strapping: 10 k pull-up, unused |
| 9 | BOOT test pad (recovery only) |
| 10 | servo PWM, through 100 Ω |
| 18 / 19 | USB D− / D+ |
| 20 | servo 5 V switch (TPS22810 EN, 2.2 k pull-down) |
| 21 | UART TX test pad (boot log) |

### Power
Currents, cables, sources and protection: **[power.md](power.md)**. In short: 1.5–2.3 mA dozing, about 90 mA awake, 1.2 A for a moment as the
servo starts, about 66 mAh a day with three sessions (all simulated: `firmware/sim`). Dozing saves nothing that has to be recharged here,
but it keeps the unit cool and lets a power bank last for weeks. The listen period is short
just after play, when a reply is likely (`SQZ_SLEEP_PERIOD_MS`, 2 s for `SQZ_RECENT_S` = 10 min), then long
(`SQZ_DEEP_PERIOD_MS`, 4 s). A call lasts 5.5 s, so it always reaches a slow listener: the first squeezes then arrive
up to ~4 s late, replayed with their rhythm. `SQZ_STAY_AWAKE` switches dozing off, for power banks that turn themselves off at a small load.

---

## 6. Radio

- **ESP-NOW broadcast** on a fixed Wi-Fi channel (1 by default). It is connectionless, with no access point and no pairing.
- Each frame is 12 bytes (`proto.h`): magic, version, type, **pair id** (the FNV-1a hash of a secret you set
  at build time, so other squeeze pairs, or this firmware on other boards, are ignored), sequence number,
  level, and flags (weak supply).
- LEVEL frames go out at 50 per second while squeezing. Broadcast has no retries; at 50 Hz a lost frame
  doesn't matter, and if frames stop for 250 ms the receiver lets go (link-loss safety).
- **Range:** ESP-NOW typically covers a house and garden at 2.4 GHz. Thick or many walls can drop it, and the antenna on the module sits low in the unit, under the servo.
  `SQZ_LONG_RANGE` enables Espressif's LR PHY on both units for extra margin.
- **Different houses** (for example, a parent travelling) would need the internet: Wi-Fi to a home router
  and a small relay such as an MQTT broker. That costs about 50–200 ms of latency, which still feels live.
  The hardware supports it, and only firmware changes are needed. It is not in rev B.
- **Security:** frames aren't encrypted. The worst a spoofer nearby could do is make a unit squeeze gently
  (travel-limited). Encryption (ESP-NOW LMK, unicast) is a small change if wanted.

---

## 7. Behavior (`firmware/main/main.c`)

Shaped by the simulated usability runs in [virtual-experiments.md](virtual-experiments.md).

**Asleep, or dozing (most of the time).** Light sleep: the CPU is halted with RAM kept and the radio is off.
- **10 times a second** it takes a fast pressure sample: the BMP581 runs a forced x1 conversion and the CPU sleeps through it. A rise of 100 Pa (or 8σ of the samples' own noise, if higher) over the resting pressure wakes it: any squeeze of 0.1 s or longer, even a gentle one. The resting pressure follows body heat with a ~2 s time constant, but not a rise in progress.
- **Every 2 s** for the first 10 min after play, then every 4 s, the radio listens for 30 ms for a WAKE frame. If one arrives, the unit wakes, answers AWAKE and glows the partner's color (the invite) for up to a minute.

**Calling.** A confirmed squeeze (not a pickup, section 3) while the partner is away sends WAKE every 20 ms for
up to 5.5 s. **Squeezes made while the partner wakes are kept** (up to 10 s) and replayed as soon as it answers, so
the first squeezes of a pattern arrive ~0.5-4 s late but with their rhythm intact. The receiver plays at the real
pace and catches up only by shortening pauses longer than 0.6 s. No answer within 5.5 s: the "nobody answered" blink.

**Awake (a session).** A 50 Hz loop runs:
- holder's pressure → `grip` → level → outbox → radio (live, or the replay catching up at 4 frames per tick)
- radio → playback queue → `shaper` → plates (linearised cam, slew-limited, 4 s hold then ease to 40 %). A pause
  between two squeezes plays for at least 120 ms, so a fast pattern never merges into one squeeze
- turn-taking (`turn.c`):
  - IDLE → **TALK** when the holder squeezes (local wins a tie). It streams the level and ignores the partner.
  - IDLE → **LISTEN** when the partner's squeeze arrives. It drives the plates, and still senses its holder
    (duplex, section 3): a squeeze back during playback is sent too.
  - It returns to IDLE 150 ms after the squeeze ends *and* the plates are back at rest.
- a heartbeat every 1 s, carrying the weak-supply flag. No frames for 3 s means the partner is asleep
  or out of range, and the next squeeze calls again.
- **90 s** with no squeeze on either side: it sends BYE ×3 and dozes.

Why turn-taking: passing back and forth is the game, and while a unit talks it doesn't play the partner's frames
(they wait in the queue and play when it stops, so nothing is lost). Overlap: a squeeze made while the partner's
plays is separated from the plates' own push (duplex) and arrives after it, 0.5–0.7 s later in simulation.

**Two modes** (`SQZ_MODE`, per unit; a unit plays whatever it receives, so the two can differ):
- **Live** (default): the level streams at 50 Hz while you squeeze, felt ~0.2 s later, with all its ups and downs.
- **Pattern** (`sdkconfig.pattern`): the unit first *recognizes* the whole sequence (`pattern.c`). It notes each
  squeeze's length and strength and the pause after it. A pause of `SQZ_PATTERN_END_MS` (1.2 s) ends the pattern;
  so do 16 squeezes or 15 s. Twitches under 60 ms and rejected grips (pickups, a weak grip held too long) are left
  out. The finished pattern goes in one `SQ_PATTERN` frame (4 bytes per squeeze, sent 3 times; repeats are dropped
  by id). The partner plays it back with the same rhythm: each squeeze eases off over its last 80 ms (the plates'
  return time), and each pause lasts at least 180 ms, so quick squeezes never merge. While you squeeze, your own
  color stays dimly lit until you pause ("still listening"), then blinks twice ("sent"). The partner is woken at the
  first real squeeze, so it is ready when the pattern is finished. The cost: the partner feels your pattern only
  once you have finished it, about 1.2 s plus the pattern's own length after your first squeeze.

**Computer attached at power-on:** the unit waits up to 1.5 s for a computer on the USB data wires. If there is one, a self-test runs first
and logs PASS/FAIL: the 5 V at rest, the pressure (70–110 kPa expected), the LED red, green and blue, a servo sweep from rest to full and
back, two quick pushes during which the 5 V must stay above 4.3 V, and the servo's current at rest, moving slowly and pushing quickly (section 9). After every push the console shows its highest current. With an adapter or a power bank there is no self-test:
it is ready in under 2 s. While a computer is attached the unit never dozes, so it can always be flashed.

**Weak supply** (`supply.c`). Below 4.5 V: a red blink, and the flag goes to the partner, which blinks red briefly every 4 s. Below 4.2 V:
plates off, light only. Each step needs three low readings in a row, taken 0.4 s or more after the servo stops, so the dip from a servo push
does not count. If a push pulls a thin cable down so far that the chip restarts, the unit remembers it: gentler plates
at first, and after three restarts in a row light only (red blink) until it is unplugged and plugged in again.

**Frozen software** (watchdog). The main loop must check in with the chip's own watchdog timer at least every 3 s. If it does not, the chip restarts:
its pins let go and the servo's 5 V goes off. The restart then drives the plates in, about 3.3 s after the freeze (simulated). The unit goes straight back to
the game, without a self-test. Before this, a freeze in mid-push would have left the plates out until the unit was unplugged.

Every crash or freeze first switches the servo off, then leaves a record in flash: `crash` on the command line below shows it.

**Sensor wires in trouble.** If the pressure sensor or the current monitor stops answering, the unit lets go, asks again once a second, and still plays
what the partner sends. A turn of the main loop that comes late (stuck wires block it for 50 ms and more) counts at its real length, so the plates' speed and time limits
stay right. A sensor missed at power-on is looked for again every second.

**Plugging in and out** is allowed at any time. Nothing is stored in the unit, so unplugging stops it at once.

**Without power the plates can stay out.** At the parent's full squeeze (135°) the cam stands at its dead point: no push on the plates, from an O-ring or a hand, can turn it.
At smaller angles the friction of the cam and the servo's gears may hold it too; only the real servo can show that. The servo is off then, so it neither pushes harder nor heats up:
open your hand. Every power-on and every restart first drives the plates in (0.4 s, before the radio starts), so plugging the unit in frees them. One exception: if that very move
pulls a bad cable down, the unit does not try again until the next push.

### LED legend
Brightness uses a perceptual curve on the whole color with a visible floor. An earlier version squared each
channel, which turned orange into red and made the faint states invisible.

| What you see | Meaning |
|---|---|
| Partner's color, brightness following their squeeze | They are squeezing you now |
| Own color, brightness following your squeeze | You are squeezing them |
| Own color, quick breathing | Calling (waking the other unit) |
| Own color, 3 quick blinks | Nobody answered (partner off, asleep too long, or out of range) |
| Partner's color, slow breathing (up to 1 min) | They called you: squeeze back |
| Partner's color, faint | Connected, nobody squeezing |
| Short red flash every 4 s (over the faint partner glow) | The other unit's supply is weak |
| Off | Dozing (or unplugged, or the power bank has switched itself off) |
| Own color, dim and steady (pattern mode) | Still listening to your pattern: pause to send it |
| Own color, 2 quick blinks (pattern mode) | Pattern sent |
| Short red blink every 2 s | This unit's supply is weak: use a shorter, thicker cable or a 2 A source |

Default colors: parent blue `#0080FF`, child orange `#FF8000` (Kconfig). The orange was `#FF5A00`, too close
to red.

---

## 8. Enclosure

**Shape:** a pebble 76 × 42 × 78 mm: an egg curve from the front, widest a little below the middle. Every level is an ellipse, and the base is flat
(52 × 38 mm) so it stands up when nothing is plugged in. The USB-C opening is in the middle of the flat bottom. **Plugged in, it can't stand:** hold it, lay it down or use the printed stand (below). A 42 mm grip suits a 6-year-old's hand (about the size of a large
egg) and an adult's.

**Parts** (`hardware/mech/squeeze_unit.py` → `out/*.step, *.stl`):

| Part | Make | Notes |
|---|---|---|
| Skin | Cast, **Smooth-On Dragon Skin 10** (Shore 10A), translucent, tinted with **Silc Pig** (blue / orange) | 2 mm wall over the plates, up to 14 mm of soft silicone at the sides; 51 cm³ (55 g) per unit. The room inside is unchanged by the wide outside, so the air volume is too. A translucent tint lets the LED glow through |
| Skin mold: 2 outer halves + core plug | **SLA resin** (JLC3DP) for a glass-smooth skin | ⚠ Many SLA resins **inhibit platinum silicone cure**. Post-cure fully and coat the cavity with clear acrylic or shellac, and **test-cure a dab first**. FDM PETG with XTC-3D also works |
| Base | SLA (JLC3DP), white | Flat bottom, four ledges for the board, groove for the skin bead, three screw holes with O-ring seats. The floor is solid, 5.7 mm thick, with the pocket and the opening for the USB-C socket |
| Chassis | SLA (JLC3DP), 8228 | Stands on the base rim. Three pins hold the board down over the USB-C socket. Servo cradle, two columns, cam housing with the plate tunnels and stops, a guide and a collar for the light pipe, a rounded post under the dome |
| Servo bar | SLA (JLC3DP), 8228 | Two M2 × 6 screws |
| Plates ×2, cam | SLA (JLC3DP), 8228 | Smooth sliding: light grease on the bosses. Pegs for the O-ring return bands. Cam with a pocket for the servo horn |

![base with the USB-C socket](img/unit_base.png)

![screws, seals, cam and stops](img/unit_joints.png)

(The second picture is from rev A: battery coil still under the board. Screws, seals and cam work the same way.)

`check_print.py` checks the STL files against JLC3DP's SLA limits. `check_board_fit.py` puts the real board outline and parts into the case. `check_build.py` checks that the parts can be built: each is one solid, the screws reach, the horn is keyed, the plates rest
on the stops, everything can be slid into place, and the mold core is located by four pins.

![mold](img/unit_mold.png)

**USB-C socket.** It is soldered under the main board and reaches through a pocket in the base's solid floor: no socket board, no bottom plate, no wires. How it is held:
- **Knocks sideways:** six thin ribs in the pocket hold the socket's housing, so the floor should take the knock before the solder joints do.
- **Pull:** the socket lands on the 1.5 mm edge of the opening, and the board on its four ledges.
- **Push:** three pins on the chassis stop the board from bending up.
- **Air:** the rubber ring round the socket is squeezed in the pocket by about 0.1–0.2 mm. The socket itself is sealed (IPX5 by its drawing).

The floor in front of the socket is thin enough for a plug to go fully in: 6.1 mm to the end stop, and the drawing allows 6.2 mm.
**None of this has been built or tested.**

**Casting the skin** (per unit): spray mold release (Ease Release 200). Mix about 65 g of Dragon Skin 10 with
pigment and degas if possible. Close the two halves, then pour into the cavity dome-down until it is about half full. Lower the
core plug in slowly: the excess leaves through the 8 vent holes in its lid. Demold after 5 h (Dragon Skin 10 FAST:
75 min). Trim the vent sprues.

**Assembly and first flash:** [ordering.md](ordering.md) §5.

**To reflash:** plug a computer into the socket. Nothing has to be opened.
OTA updates over ESP-NOW or Wi-Fi are possible later.

**Command line and debugger:** [console.md](console.md).

**Stand (optional):** `hardware/mech/stand.py` → `out/stand.stl`, 84 × 70 × 50 mm. It holds the pebble upright while a straight USB-C cable is plugged in: the base drops 8 mm into
a cup, the plug hangs below, and the cable leaves through a slot at the back. Nothing locks. Room for a plug grip and strain relief up to about 28 mm long; a longer one, or a stiff
cable, needs a higher `SEAT`. It is light: a small push near the top tips it over (about 0.5 N by calculation). Not printed or tested.

![stand](img/stand.png)

Deboss initials on the base.

---

## 9. Ordering and bring-up

Everything is ordered ready-made: the assembled board from JLCPCB, the printed parts from JLC3DP, and the hand parts.
The skin is cast at home in the printed mold. Step by step: **[ordering.md](ordering.md)**.

Bring-up was rehearsed before ordering ([virtual-experiments.md](virtual-experiments.md)):
- **On paper:** `python3 hardware/tools/erc.py` checks the netlist for strapping pins, levels, divider and FB values,
  LED currents, surge ratings, decoupling and the standby budget. Result: 39 checks, 39 pass.
- **In simulation:** `firmware/sim` runs the real firmware for both units against simulated hardware, including the
  self-test, a missing sensor, pairing, servo power-down, a thin cable and the first doze.

Bring-up on the real boards, per unit. Everything runs from the USB cable; put a **USB power meter** in line.
- [ ] **Before the first plug-in:** measure from +5V (TP6) to GND (TP3): not a short. Red wire on 5V, black on GND.
- [ ] **First plug-in** (adapter): 5 V on TP6, 3.3 V on TP5, under 150 mA on the meter. Anything hot: unplug.
- [ ] **Self-test PASSED** on the console, from a computer: 5 V at rest, pressure 70–110 kPa, LED red → green → blue (look),
      servo sweeps rest → full → rest and its supply switches off (watch the plates; no buzzing at the ends), lowest 5 V during the quick
      pushes above 4.3 V, and a servo current. A `FAIL` names the part to check (e.g. "no BMP581 at 0x46: check U4 soldering").
- [ ] **Servo current** on the console (`push over: servo current up to … mA`; no USB meter needed): note it for a push into a relaxed hand, and for a hand that
      holds the plates still. Set `stall_ma` half way between the two (`set stall_ma …`, `save`), and check that normal play never logs `near stall`.
- [ ] **Peak current** of the whole unit on the meter while the plates push hard against a hand: expected below 1.4 A. If it is above 1.6 A, stop: the servo is not
      what this design assumed, and the fuse may trip.
- [ ] Servo endpoints: if it buzzes at the ends, adjust `servo_min` and `servo_max` (`set`, `save`) while `servo 45` and `servo 110` hold the ends, so 45° → 135° is a clean 90°.
- [ ] **Servo supply off at boot:** hold BOOT to GND while plugging in. The servo's red wire must stay near 0 V.
- [ ] Partner link: power the second unit; both show the other's color faintly within ~1 s. A squeeze is felt on the
      other unit about 155–185 ms later (simulated; it waits ~40 ms to confirm the squeeze is not a pickup).
- [ ] Static, in dry air: rub the finished unit hard on a sleeve, then touch the USB-C shell and each base screw, running from the power bank. It must not restart, freeze or change color
- [ ] **Quick replug:** pull the USB plug and push it back in as fast as you can, 20 times. The unit must be ready again within 2 s every time.
- [ ] **Unplugged in mid-push:** type `servo 135` (child's unit: `servo 110`) and pull the plug. Note whether the plates stay out. Plug it into the power bank: they must go in at once.
- [ ] **Watchdog and crash record:** type `servo 135` (child's unit: `servo 110`), then `freeze`. The plates must go back by themselves within about 4 s, the console must say `restarted: the software froze`,
      and `crash` must show a record.
- [ ] **Command line:** `help` and `status` answer; `set stall_ma 390`, `save`, `reboot`, `set stall_ma` still shows 390; then `defaults`, `save`.
- [ ] Assembled and sealed, with `trace on`: a light squeeze shows +0.5 to 2 kPa. If it falls back to the baseline
      within a second, the skin leaks: add RTV.
- [ ] Only without `SQZ_STAY_AWAKE`: on an adapter or an always-on bank (not a computer), put it down for 90 s (it dozes), then squeeze briefly: it must call (own color breathing) and the
      partner must wake within ~2 s (~4 s after 10 min). Measure the dozing current if the meter can (simulated 2.3 mA, then 1.5 mA).
- [ ] **Power bank:** leave the unit on the bank for an hour without touching it. One squeeze must still call the partner. If not, the bank switched
      itself off: use another one.
- [ ] Range: carry one unit through the house, held in the hand. Out of range, a squeeze gives the 3-blink "nobody answered". Too short: switch on `SQZ_LONG_RANGE` in both units.
- [ ] Check the thresholds against the measured squeeze pressures. They follow each holder's noise by themselves
      (never below `on_pa` 150 Pa, `WAKE_PA_MIN` 100 Pa); the simulation assumed ~72 Pa per newton of grip, the CAD
      0.5–2.0 kPa. Pick the unit up and put it down: the partner must not swell.

---

## 10. Safety

- **Squeeze force** is bounded by travel (3 mm, 2.55 mm on the child's unit) through soft silicone. There is
  also a hold limit (40 % after 4 s, released at 12 s), and the plates let go after 250 ms if the link drops.
- **Pinch points:** the skin covers every moving part. With the skin peeled off, a finger can reach the cam and the plates.
- **The cord** is a strangling and tripping hazard for a child: an adult is present whenever it is used, the cable is as short as the game allows, and it
  is not used in bed. The plug is meant to pull out when the cable is tugged.
- **Electricity:** 5 V only. A fuse and a surge clamp sit right behind the socket, and nothing in the unit stores energy. **The skin still peels off without
  tools.** Which source and cable to use, and what not to plug in: [power.md](power.md).
- **Small parts can come off.** Once the skin is off, the plates come out (O-rings hold them), and the O-rings and small screws are a choking hazard.
- **Supervised use only.** An adult is present while a child uses it, and it is kept out of reach otherwise: not in bed, not left lying about, not on
  plugged in unattended. This is a condition of the design, since nothing stops a child from peeling the skin off.
- **Materials:** Dragon Skin is a platinum-cure silicone, skin-safe once fully cured. Post-bake at 60 °C for a few hours to finish the cure.
- Not certified. Selling it would mean toy safety testing (ASTM F963 / CPSIA in the US, EN 71 / IEC 62115
  in the EU) and FCC/CE radio approval. The ESP32-C3-MINI-1 module is pre-certified, which helps.

---

## 11. Risks and open items

| Item | Status / plan |
|---|---|
| **Servo noise.** Gear whine near the ear at bedtime | Listen on the first unit. Fallbacks: a coreless metal-gear micro servo of the same size, or a lower slew rate |
| **Servo current is assumed** (0.6–1.1 A) | The unit measures it itself (U6): read it at bring-up and set `stall_ma`. Until then the 400 mA limit is a guess: too low and normal pushes stop early, too high and it doesn't protect. The fuse holds 2 A |
| **Power banks that switch themselves off** | Test one overnight. The prototype never dozes (`SQZ_STAY_AWAKE`), which should keep most banks on. Fallback: another bank or a wall adapter |
| USB-C socket: hold and air seal in the floor's pocket | Never built, and it depends on ±0.2 mm printing. Scrape the ribs to fit; plug in and out ten times; squeeze trace on the first unit. If it leaks: a thin ring of RTV in the pocket |
| Firmware not yet run on the chip | Builds with ESP-IDF v5.3.6 for both roles, 0 warnings ([virtual-experiments.md](virtual-experiments.md) §4), and runs on the PC test bench. The light-sleep/Wi-Fi stop–start sequence and its timing need their first run on hardware |
| Simulation models are assumptions | Squeeze pressure (72 Pa/N), the hand's stiffness, servo speed and the current figures are modelled, not measured: retune with the bring-up measurements |
| Horn fit: stock horns differ between makers | Print `cam_gauge.stl` and try the real horn before printing the cams. The pocket is loose on purpose and filled with epoxy |
| Air seal (skin bead, three screw holes, USB-C socket) | In simulation a leak slower than 0.5 s still works well. Check with the trace at bring-up |
| 1.5 kPa give-way limit | Set from the model. Retune `yield_pa` to the measured squeezes |
| Duplex margin | The plates' own pressure is learned per unit (Pa/mm of lift). Check with `trace on` that a still hand under playback is not sent as a squeeze; raise the margin in `main.c` if it is |
| SLA resin vs platinum silicone | Test-cure a dab, or seal the mold |
| Parts going out of stock | `check_dfm.py --stock` before ordering. |
| JLC placement rotation of polarised parts | Check the preview (ordering.md §1) |
| Range through the house | Check at bring-up. LR mode is the fallback |
