# squeeze: system design (rev A)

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
| R5 | Nice enclosure | Soft-touch cast silicone in each person's colour, glows from inside, no buttons, no ports, no seams on the grip |
| R6 | Safe for a 6-year-old | Travel-limited actuator (3 mm, under 2 mm of silicone). No pinch points: the skin covers every moving part. Protected cell. Sealed. Child's unit squeezes more gently |
| R7 | Easy to live with | Qi charging on any pad. Sleeps by itself and wakes when squeezed or when the partner squeezes |

### Left out on purpose
- **Buttons and screens.** A squeeze wakes it, and the LED says what is going on.
- **A phone app.** Nothing to configure. The two units are paired by a shared secret at build time.
- **USB port.** It would break the air seal that the sensing relies on. Charging is Qi, and flashing is done with the base off (3 minutes, section 8).
- **Vibration motor.** It would be a buzz. The plates already give the "your partner is here" cue.

---

## 2. Architecture

```
                 squeeze                                   partner's squeeze
   hand ──► skin ──► air pressure ──► BMP581                 ──► servo ──► cam ──► plates ──► hand
                                         │ I2C 50 Hz              ▲ PWM          (3 mm)
                                         ▼                        │
                              ┌───────────────────────┐   5 V via boost
     Qi pad ┄┄► coil ──► BQ51050B ──► LiPo ──► ESP32-C3-MINI-1U ──► RGB LED (through the silicone)
                (charger, as brim)   503030   │  grip.c  turn.c  shaper.c
                                              ▼
                                 ESP-NOW broadcast, 12-byte frames ◄┄┄┄┄► the other unit
```

Both units run the same firmware. One build option (`SQZ_ROLE`) picks its colour and how hard it squeezes.

---

## 3. Sensing: sealed air under a soft skin

The silicone skin is cast as a one-piece hood. Its bottom lip snaps into a groove on the rigid base and
is sealed with a bead of RTV; an O-ring under each screw head seals the two screw holes. Everything inside is one air volume: **43 cm³** of air, according to the CAD
(`fit_and_render.py`). Over the two plates there is a **1 mm air gap** under the skin. A squeeze pushes the
skin into that gap and the pressure rises:

| Squeeze (CAD estimate) | Volume change | Pressure rise |
|---|---|---|
| skin pressed 0.3 mm over half the plates (light, child) | 0.26 cm³ | **+0.6 kPa** |
| 0.6 mm over half | 0.51 cm³ | +1.2 kPa |
| 0.9 mm over 60 % (firm, adult) | 0.92 cm³ | **+2.2 kPa** |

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

- **Servo:** **MG90S** (metal gears), standing in the chassis cradle (cut off its mounting tabs), shaft up. The same-size
  SG90 has plastic gears, which a strong hand can strip.
- **Cam:** an oval, 18 × 12 mm (semi-axes 9 and 6), 4 mm thick. The servo's stock two-arm horn, trimmed to 10 mm,
  sits in a matching pocket in the cam and is epoxied there, so the arms carry the torque. At rest the cam's short axis faces the plates. Turning it 90° pushes each plate out **3 mm**.
- **Plates:** two curved plates (25 × 44 mm, 2.4 mm at the edges, with a solid flat back) that follow the inside of the skin, one under the palm and
  one under the fingers. Each has a boss that slides in a tunnel in the cam housing, so the plates
  translate straight out (no hinge).
- **Return:** two pegs on each plate's inner face, high up at z = 55 mm. A 10 × 1.5 mm silicone O-ring is stretched
  across to the opposite plate's peg on each side, so the plates always come back.
- **Stops:** at rest the plates sit on the cam housing, 0.15 mm clear of the cam. A hard grip on a resting unit goes into
  the housing, not into the servo's gears. A hand pushes lower than the housing, so each plate would tip inwards at the
  bottom, the back one onto the battery. A foot on each plate meets a post on the chassis floor before that (0.15 mm gap).
- **Battery guards:** two solid printed blocks fill the space between the battery's rounded ends and the skin, where a finger could press
  on the soft cell. A key in the chassis floor and two M2 × 6 screws into the side column hold each one. It also leans on the cam housing and
  on the plate post. They stay 0.25 mm off the battery. `check_build.py` tries thousands of straight paths with 4, 8 and 14 mm round
  tips: none reaches the battery. The outside size is unchanged.
- **Strength** (estimated by finite elements, target factor 2, nothing built). First figure: the solver's general values for printed resin.
  Second: plain strength of JLC's 8228 resin (62 MPa), read at the sharpest corner, so rougher and mostly stricter.

  | Load | General | 8228 |
  |---|---|---|
  | 300 N hand grip: plate | 2.4 | 3.1 |
  | 300 N hand grip: chassis | 2.1 | **1.9, below target** |
  | about 370 N on the housing alone | 2.0 | 2.1 |
  | 200 N low on a plate | 2.0 | 3.0 |
  | 60 N sideways on the housing | 2.4 | 3.2 |
  | Servo stalled: cam | 2.5 | 2.4 |
  | 100 N finger on a battery guard | 2.8 (moves 0.12 mm) | 2.9; in 8001 2.2 |

  **Not met** by any resin tried: 300 N on the plates while they are out, all of it on the cam (0.9 to 1.4), about 440 N on a
  plate (0.6 to 0.9), and 3.5 N·m on the cam (0.1). In 8001 the frame gives only 1.5 and the cam 1.8, so
  tough resin is used for the guards alone. Pressed higher up, a guard moves up to 0.14 mm of its 0.25 mm gap. Print tolerance comes on top, so
  a very hard press may let it touch the battery with its broad face. Drops, wear, screws and glue are not covered: do the drop test with a
  dummy battery ([battery.md](battery.md)).
- **Giving way:** if the holder squeezes harder than `SQZ_YIELD_PA` (1.5 kPa, about 19 N in the model) for 0.1 s while the
  plates are out, they go back onto the stops until the hand lets go. So a strong adult grip during the partner's
  squeeze ends that squeeze early.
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

One custom board per unit, **assembled by JLC** (4 layers, 1.0 mm, all parts on top): an ellipse 43.2 × 33.2 mm that
sits in the base pocket, with notches for the two base screws and a break-off LED tab. The netlist, part by part,
is in [schematic.md](schematic.md). It is generated from `hardware/tools/parts.py`, which also builds the board.

![board](img/pcb_layers.png)

**Rev A layout:** 4 layers (F.Cu signals, In1 solid GND, In2 signals, B.Cu GND pour + a few signals),
421 track segments and 119 vias, **DRC clean** (0 unconnected, 0 clearance / edge / hole errors; only cosmetic
silkscreen and embedded-footprint notices). Power tracks are widened after routing (`widen.py`) to 0.3–0.5 mm
where the copper around them allows.
Ground pads have thermal reliefs (0.3 mm spokes, 0.25 mm gap), so small parts heat evenly and wires can be soldered. Solid on
purpose: the exposed pads of U1 and U2, U2's power grounds, U3 pin 2 and U5 pin 4, which carry heat or the 2 A switching current.

How it was routed (`hardware/tools/`): `gen_pcb.py` places the parts and pre-places the BQ51050B's escapes
(it has 8 pins at 0.5 mm pitch on each side feeding 1 mm-pitch passives) and a GND via beside every GND pad;
`autoroute.py` runs **Freerouting 1.9.0** (In1 kept as a plane); `route.py` (brim's grid router) finishes the last
connections; `widen.py` widens the power tracks; `drc.py` checks. `dfm_revA.py` then made the board fit JLC's process
(sensor and inductor swap, tab neck, U3's via, labels), and `check_dfm.py` measures it against JLC's limits.
`links_revA.py` and `tidy.py` then redrew every track: 45° steps, no acute corners, T-junctions at 90°, square or corner
entry into every pad, vias shifted up to 1.5 mm where that saves bends. `check_tracks.py` measures it: 0 acute corners,
0 skewed pad entries, 0 jogs. `protect_revA.py` added the USB protectors and the thermal reliefs before the last redraw, and
`jogs_revA.py` straightened the last five jogs by moving C14, R4, R8 and a via by up to 0.25 mm. `wires_revA.py` cut the notches
for the screw posts (the outline bulged out there, into the case) and enlarged the wire holes: battery 1.2 mm in 2.4 mm pads
(brim's 0.6 / 1.6 was too small to solder well), servo 0.9 / 1.5, coil 0.8 / 1.6, LED 0.6 / 1.2.

| Block | Part (LCSC) | Notes |
|---|---|---|
| Radio + MCU | **ESP32-C3-MINI-1U-N4** (C2911374) | External antenna on its U.FL: an adhesive 45 × 7 mm FPC antenna on the outer face of the chassis's tall side column, away from the coil and the battery |
| Qi receiver + Li-ion charger | **TI BQ51050B** (C133307) + **TDK WR303050** coil (C6357742) | brim rev C's circuit and values, except R_ILIM: 1.37 k + 196 Ω → **200 mA** (0.5C). TI specifies the current only from 500 mA up, too much for this cell, so 200 mA is outside the guaranteed range: measure it at bring-up. The coil lies ferrite side up on the base floor; its leads come up through two holes |
| Battery | **503030 LiPo, 420 mAh or more (first to ask: FP Battery LP503030), with a protection PCM that trips at 3 A or more** (hand part; to be confirmed by the seller before buying: [battery.md](battery.md)) | Lies on its side beside the servo, between two guards. Plugs into a polarised 3 A plug, whose pigtail goes down through the opening in the chassis floor to the BAT pads. The board's 10 k NTC feeds the charger's temperature input |
| 3.3 V | **RT9080-33** (C841192), 2 µA Iq | As brim |
| Charge current monitor | **TI INA226** (C49851), I2C 0x40, 0.1 Ω (R19) | Sits between the charger and the battery, so it shows exactly what the charger delivers; the servo current does not pass it. Steps of 0.025 mA, offset at most 0.1 mA, plus the 1 % of R19. Off (0.5 µA) unless charging |
| Squeeze sensor | **Bosch BMP581** (C5362283), I2C 0x46 | Inside the sealed volume. It replaces the BMP280, which Bosch discontinued and JLC no longer has. 0.4 Pa noise at x4 is plenty for kPa signals. No copper pour, vias or solder mask under it, as Bosch asks |
| Servo supply | **TPS61023** boost (C919459) → 4.95 V, 1 µH (FNR4030S1R0MT, C167865), 2 × 22 µF as in TI's 5 V design (never more: above 40 µF TI recommends an extra feedforward capacitor); laid out like TI's example | EN low disconnects the output completely (0.1 µA), so no load switch is needed. EN has a **2.2 k** pull-down: the ESP32's GPIO20 has a ~45 k pull-up after reset, and with 2.2 k EN stays at 0.15 V (off below 0.35 V) while it boots, is flashed or sleeps |
| LED | **XL-1615RGBC** common-anode RGB (C965840) on the break-off tab | Four wires to the board. Anode on VBAT (blue and green need ~3 V, too close to 3.3 V). Cathodes go through 220/100/100 Ω to GPIO3/4/5 (active low) |
| USB-C | HRO TYPE-C-31-M-12 (C165948) | For flashing. Data only: VBUS powers nothing, it is only sensed (56 k/100 k → GPIO1), so the firmware stays awake while plugged in. **The battery must be fitted to flash**. D+/D− go straight to the module (Espressif's reference has 0 Ω there), CC1 and CC2 have 5.1 k each. The board edge is cut back to HRO's drawing so the plug seats fully. D2 and D3 (TPD1E10B06, C2987697) lead static on the data lines to ground |

### Pins (`firmware/main/board.h`)
| GPIO | Use |
|---|---|
| 0 | VBAT / 2 (1 M / 1 M + 100 nF), ADC1_CH0 |
| 1 | USB VBUS sense |
| 2 | strapping: 10 k pull-up, unused |
| 3 / 4 / 5 | LED red / green / blue (active low) |
| 6 / 7 | I2C SDA / SCL (4.7 k pull-ups) to the BMP581 (0x46) and INA226 (0x40) |
| 8 | BQ51050B CHG (open drain). Strapping pin, held high by a 10 k pull-up |
| 9 | BOOT test pad (recovery only) |
| 10 | servo PWM, through 100 Ω |
| 18 / 19 | USB D− / D+ |
| 20 | servo 5 V enable (TPS61023 EN, 2.2 k pull-down) |
| 21 | UART TX test pad (boot log) |

### Power budget (simulated: `firmware/sim`, [virtual-experiments.md](virtual-experiments.md); measure at bring-up)
| State | Current | Life on 400 mAh |
|---|---|---|
| Dozing, first 10 min after play: light sleep, 10 Hz forced-mode pressure sample, 30 ms radio listen every 2 s | **~2.2 mA** | |
| Dozing after that: listen every 4 s | **~1.4 mA** | **~12 days** with no play |
| One 5-minute play session (servo, radio, LED), plus the 90 s before dozing | ~10 mAh | |
| **3 play sessions a day** | ~64 mAh/day | **~6 days** per charge |
| Charging | 200 mA | full in ~2.5 h |

The intended rhythm is like a toothbrush: it lives on its Qi pad and comes off to play. The listen period is short
just after play, when a reply is likely (`SQZ_SLEEP_PERIOD_MS`, 2 s for `SQZ_RECENT_S` = 10 min), then long
(`SQZ_DEEP_PERIOD_MS`, 4 s). A call lasts 5.5 s, so it always reaches a slow listener: the first squeezes then arrive
up to ~4 s late, replayed with their rhythm. ESP-IDF's ESP-NOW power-save wake window could cut the listen cost
further: a firmware-only change.

---

## 6. Radio

- **ESP-NOW broadcast** on a fixed Wi-Fi channel (1 by default). It is connectionless, with no access point and no pairing.
- Each frame is 12 bytes (`proto.h`): magic, version, type, **pair id** (the FNV-1a hash of a secret you set
  at build time, so other squeeze pairs, or this firmware on other boards, are ignored), sequence number,
  level, and flags (charging, low battery).
- LEVEL frames go out at 50 per second while squeezing. Broadcast has no retries; at 50 Hz a lost frame
  doesn't matter, and if frames stop for 250 ms the receiver lets go (link-loss safety).
- **Range:** ESP-NOW typically covers a house and garden at 2.4 GHz. Thick or many walls can drop it.
  `SQZ_LONG_RANGE` enables Espressif's LR PHY on both units for extra margin.
- **Different houses** (for example, a parent travelling) would need the internet: Wi-Fi to a home router
  and a small relay such as an MQTT broker. That costs about 50–200 ms of latency, which still feels live.
  The hardware supports it, and only firmware changes are needed. It is not in rev A.
- **Security:** frames aren't encrypted. The worst a spoofer nearby could do is make a unit squeeze gently
  (travel-limited). Encryption (ESP-NOW LMK, unicast) is a small change if wanted.

---

## 7. Behaviour (`firmware/main/main.c`)

Shaped by the simulated usability runs in [virtual-experiments.md](virtual-experiments.md).

**Asleep, or dozing (most of the time).** Light sleep: the CPU is halted with RAM kept and the radio is off.
- **10 times a second** it takes a fast pressure sample: the BMP581 runs a forced x1 conversion and the CPU sleeps through it. A rise of 100 Pa (or 8σ of the samples' own noise, if higher) over the resting pressure wakes it: any squeeze of 0.1 s or longer, even a gentle one. The resting pressure follows body heat with a ~2 s time constant, but not a rise in progress.
- **Every 2 s** for the first 10 min after play, then every 4 s, the radio listens for 30 ms for a WAKE frame. If one arrives, the unit wakes, answers AWAKE and glows the partner's colour (the invite) for up to a minute.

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
- a heartbeat every 1 s, carrying the charging and low-battery flags. No frames for 3 s means the partner is asleep
  or out of range, and the next squeeze calls again.
- **90 s** with no squeeze on either side: it sends BYE ×3 and dozes.

Why turn-taking: passing back and forth is the game, and while a unit talks it doesn't play the partner's frames
(they wait in the queue and play when it stops, so nothing is lost). Overlap: a squeeze made while the partner's
plays is separated from the plates' own push (duplex) and arrives after it, 0.5–0.7 s later in simulation.

**Two modes** (`SQZ_MODE`, per unit; a unit plays whatever it receives, so the two can differ):
- **Live** (default): the level streams at 50 Hz while you squeeze, felt ~0.2 s later, with all its ups and downs.
- **Pattern** (`sdkconfig.pattern`): the unit first *recognises* the whole sequence (`pattern.c`). It notes each
  squeeze's length and strength and the pause after it. A pause of `SQZ_PATTERN_END_MS` (1.2 s) ends the pattern;
  so do 16 squeezes or 15 s. Twitches under 60 ms and rejected grips (pickups, a weak grip held too long) are left
  out. The finished pattern goes in one `SQ_PATTERN` frame (4 bytes per squeeze, sent 3 times; repeats are dropped
  by id). The partner plays it back with the same rhythm: each squeeze eases off over its last 80 ms (the plates'
  return time), and each pause lasts at least 180 ms, so quick squeezes never merge. While you squeeze, your own
  colour stays dimly lit until you pause ("still listening"), then blinks twice ("sent"). The partner is woken at the
  first real squeeze, so it is ready when the pattern is finished. The cost: the partner feels your pattern only
  once you have finished it, about 1.2 s plus the pattern's own length after your first squeeze.

**USB attached at power-on:** a self-test runs first and logs PASS/FAIL. It checks the battery voltage and the
charger state, reads the pressure (70–110 kPa expected), shows the LED red, green and blue, and sweeps the servo
from rest to full and back (section 9). While USB is attached the unit never dozes, and plugging
USB in wakes a dozing unit, so it can be flashed.

**USB hot plug.** The cable can go in or out at any time: USB voltage reaches only a 56 k resistor (35 uA, no capacitor, so no
inrush), and the data lines have static protectors. USB neither powers nor charges the unit. With an empty battery it
switches off after one minute even if USB is plugged in, and stays off until it is charged on a Qi pad. The self-test skips the servo when
the battery is low, and does not run again after a brownout.

**Battery.** Below 3.5 V: a red blink, and the flag goes to the partner, which blinks red briefly every 4 s.
Below 3.4 V: plates off, LED only. Below 3.3 V: deep sleep 60 s at a time without the radio, until it is on a charger.
Each step needs three low readings in a row, taken 0.4 s or more after the servo stops, so the dip from a servo push
does not count (`batt.c`).
If the servo's start pulls a weak or cold battery down so far that the chip restarts, the unit remembers it: gentler plates
at first, and after three restarts in a row light only (red blink) until it is charged or its battery is reconnected.

### LED legend
Brightness uses a perceptual curve on the whole colour with a visible floor. An earlier version squared each
channel, which turned orange into red and made the faint states invisible.

| What you see | Meaning |
|---|---|
| Partner's colour, brightness following their squeeze | They are squeezing you now |
| Own colour, brightness following your squeeze | You are squeezing them |
| Own colour, quick breathing | Calling (waking the other unit) |
| Own colour, 3 quick blinks | Nobody answered (partner off, asleep too long, or out of range) |
| Partner's colour, slow breathing (up to 1 min) | They called you: squeeze back |
| Partner's colour, faint | Connected, nobody squeezing |
| Short red flash every 4 s (over the faint partner glow) | The other unit's battery is low |
| Off | Dozing |
| Own colour, dim and steady (pattern mode) | Still listening to your pattern: pause to send it |
| Own colour, 2 quick blinks (pattern mode) | Pattern sent |
| Faint green | Charging |
| Short red blink every 2 s | This unit's battery is low |

Default colours: parent blue `#0080FF`, child orange `#FF8000` (Kconfig). The orange was `#FF5A00`, too close
to red.

---

## 8. Enclosure

**Shape:** a pebble 52 × 42 × 70 mm. The cross-section is an ellipse, the top an ellipsoidal dome, and the base flat
(46 × 36 mm) so it stands up on a Qi pad. A 42 mm grip suits a 6-year-old's hand (about the size of a large
egg) and an adult's.

**Parts** (`hardware/mech/squeeze_unit.py` → `out/*.step, *.stl`):

| Part | Make | Notes |
|---|---|---|
| Skin | Cast, **Smooth-On Dragon Skin 10** (Shore 10A), translucent, tinted with **Silc Pig** (blue / orange) | 2 mm wall, 18 cm³ per unit. A translucent tint lets the LED glow through |
| Skin mold: 2 outer halves + core plug | **SLA resin** (JLC3DP) for a glass-smooth skin | ⚠ Many SLA resins **inhibit platinum silicone cure**. Post-cure fully and coat the cavity with clear acrylic or shellac, and **test-cure a dab first**. FDM PETG with XTC-3D also works |
| Base | SLA (JLC3DP), white | Flat bottom (1.2 mm floor over the coil), pocket for the board, groove for the skin bead, 2 screw posts with O-ring seats |
| Chassis | SLA (JLC3DP), 8228 | Stands on the base rim. Servo cradle, two columns (the tall one carries the antenna), cam housing with the plate tunnels and stops, LED post |
| Battery guards ×2 | SLA (JLC3DP), 8001 | Solid blocks round the battery's ends. Two M2 × 6 screws each |
| Plates ×2, cam | SLA (JLC3DP), 8228 | Smooth sliding: light grease on the bosses. Pegs for the O-ring return bands. Cam with a pocket for the servo horn |

![screws, seals, cam and stops](img/unit_joints.png)

`check_print.py` checks the STL files against JLC3DP's SLA limits. `check_board_fit.py` puts the real board outline and parts into the case. `check_build.py` checks that the parts can be built: each is one solid, the screws reach, the horn is keyed, the plates rest
on the stops, everything can be slid into place, and the mold core is located by four pins.

![mold](img/unit_mold.png)

**Casting the skin** (per unit): spray mold release (Ease Release 200). Mix about 25 g of Dragon Skin 10 with
pigment and degas if possible. Close the two halves, then pour into the cavity dome-down until it is about 60 % full. Lower the
core plug in slowly: the excess leaves through the 8 vent holes in its lid. Demold after 5 h (Dragon Skin 10 FAST:
75 min). Trim the vent sprues.

**Assembly and first flash:** [ordering.md](ordering.md) §5.

**To reflash:** remove the 2 screws and lift the board out of the base on its wires. The USB-C is on the board's bottom edge.
OTA updates over ESP-NOW or Wi-Fi are possible later.

**Finishing touches (optional):** a turned-wood or printed "nest" that sits on the Qi pad and holds the pebble
upright. Deboss initials on the base.

---

## 9. Ordering and bring-up

Everything is ordered ready-made: the assembled board from JLCPCB, the printed parts from JLC3DP, and the hand parts.
The skin is cast at home in the printed mold. Step by step: **[ordering.md](ordering.md)**.

Bring-up was rehearsed before ordering ([virtual-experiments.md](virtual-experiments.md)):
- **On paper:** `python3 hardware/tools/erc.py` checks the netlist for strapping pins, levels, divider and FB values,
  LED currents, decoupling and the standby budget. Result: 38 checks, 37 pass, 1 warning (the 200 mA charge
  current is below the charger's specified range).
- **In simulation:** `firmware/sim` runs the real firmware for both units against simulated hardware, including the
  self-test, a missing sensor, pairing, servo power-down, charging and the first doze.

Bring-up on the real boards, per unit. Flash with the battery fitted and USB attached; the self-test runs at power-on.
- [ ] **Self-test PASSED** on the USB console: battery 3.3–4.3 V, pressure 70–110 kPa, LED red → green → blue (look),
      servo sweeps rest → full → rest and the 5 V supply switches off (watch the plates; no buzzing at the ends).
      A `FAIL` names the part to check (e.g. "no BMP581 at 0x46: check U4 soldering").
- [ ] Servo endpoints: if it buzzes at the ends, adjust `SQZ_SERVO_MIN_US`/`MAX_US` so 45° → 135° is a clean 90°.
- [ ] **Servo supply off at boot:** hold BOOT to GND while plugging in the battery. +5V (TP6) must stay near 0 V.
- [ ] On a Qi pad: faint green LED; the self-test (it runs when the battery is connected with USB in) says "charging". **Read the charge current**: USB
      plugged in and the coil on the pad together, cell half full. The self-test and the console (once a second) show it: 140–260 mA is good. Below that it only charges slower; above 260 mA, stop and
      change R_ILIM. Check that it ends at 4.20 V ± 0.05 V, and stay with it for the first full charge.
- [ ] Partner link: power the second unit; both show the other's colour faintly within ~1 s. A squeeze is felt on the
      other unit about 155–185 ms later (simulated; it waits ~40 ms to confirm the squeeze is not a pickup).
- [ ] Assembled and sealed, with `SQZ_TRACE=y`: a light squeeze shows +0.5 to 2 kPa. If it falls back to the baseline
      within a second, the skin leaks: add RTV.
- [ ] Unplug USB, put it down for 90 s (it dozes), then squeeze briefly: it must call (own colour breathing) and the
      partner must wake within ~2 s (~4 s after 10 min). Measure the dozing current (simulated 2.2 mA, then 1.4 mA).
- [ ] Range: carry one unit through the house. Out of range, a squeeze gives the 3-blink "nobody answered".
- [ ] Check the thresholds against the measured squeeze pressures. They follow each holder's noise by themselves
      (never below `on_pa` 150 Pa, `WAKE_PA_MIN` 100 Pa); the simulation assumed ~80 Pa per newton of grip, the CAD
      0.6–2.2 kPa. Pick the unit up and put it down: the partner must not swell.

---

## 10. Safety

- **Squeeze force** is bounded by travel (3 mm, 2.55 mm on the child's unit) through soft silicone. There is
  also a hold limit (40 % after 4 s, released at 12 s), and the plates let go after 250 ms if the link drops.
- **Pinch points:** the skin covers every moving part. With the skin peeled off, a finger can reach the cam and the plates.
- **Battery:** protected LiPo (PCM: overcharge, over-discharge, overcurrent, short). The BQ51050B has
  temperature-qualified charging, as in brim. Two guards are meant to keep a finger off the cell through the skin, and to take
  knocks at its ends. They don't make it childproof: **the skin peels off without tools**, and the battery is then
  exposed at the sides. Charging rules, the drop test and what to do after a hard drop: [battery.md](battery.md).
- **Small parts can come off.** Once the skin is off, the plates come out (O-rings hold them), and the O-rings and small screws are a choking hazard.
- **Supervised use only.** An adult is present while a child uses it, and it is kept out of reach otherwise: not in bed, not left lying about, not on
  the charger unattended. This is a condition of the design, since nothing stops a child from peeling the skin off.
- **Materials:** Dragon Skin is a platinum-cure silicone, skin-safe once fully cured. Post-bake at 60 °C for a few hours to finish the cure.
- Not certified. Selling it would mean toy safety testing (ASTM F963 / CPSIA in the US, EN 71 / IEC 62115
  in the EU) and FCC/CE radio approval. The ESP32-C3-MINI-1U module is pre-certified, which helps.

---

## 11. Risks and open items

| Item | Status / plan |
|---|---|
| **Servo noise.** Gear whine near the ear at bedtime | Listen on the first unit. Fallbacks: a coreless metal-gear micro servo of the same size, or a lower slew rate |
| Battery ~6 days at 3 sessions/day (simulated) | Measure. If too short, use the ESP-NOW wake-window light sleep (firmware only) |
| Firmware not yet run on the chip | Builds with ESP-IDF v5.3.6 for both roles, 0 warnings ([virtual-experiments.md](virtual-experiments.md) §4), and runs on the PC test bench. The light-sleep/Wi-Fi stop–start sequence and its timing need their first run on hardware |
| Simulation models are assumptions | Squeeze pressure (80 Pa/N), the hand's stiffness, servo speed and the current figures are modelled, not measured: retune with the bring-up measurements |
| Horn fit: stock horns differ between makers | Print `cam_gauge.stl` and try the real horn before printing the cams. The pocket is loose on purpose and filled with epoxy |
| Air seal (skin bead, two screw holes) | In simulation a leak slower than 0.5 s still works well. Check with the trace at bring-up |
| 1.5 kPa give-way limit | Set from the model. Retune `SQZ_YIELD_PA` to the measured squeezes |
| Charge current below the charger's specified range | Measure at bring-up (section 9) |
| Duplex margin | The plates' own pressure is learned per unit (Pa/mm of lift). Check with `SQZ_TRACE=y` that a still hand under playback is not sent as a squeeze; raise the margin in `main.c` if it is |
| SLA resin vs platinum silicone | Test-cure a dab, or seal the mold |
| Parts going out of stock | `check_dfm.py --stock` before ordering. The coil comes from DigiKey or Mouser; LCSC has none |
| JLC placement rotation of polarised parts | Check the preview (ordering.md §1) |
| Wall thickness and Qi distance | Base floor 1.2 mm, coil on the floor: same stack as brim |
| Range through the house | Check at bring-up. LR mode is the fallback |
