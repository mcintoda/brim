# squeeze: power (USB)

Rev B runs from a USB cable: **no battery, no charger, no coil**. Each unit needs its own 5 V source. What was tried before
and why it was dropped is at the end.

## The chain

```
 5 V source ──► USB cable ──► USB-C socket ══ tail, about 15 cm ══► sealed exit in the base ──► board
 (power bank     (up to 2 m)   (pulls apart                                                      │
  or wall adapter)              if tugged)                          fuse 2 A ─► surge clamp ─► 5 V rail
                                                                        ├─► 3.3 V regulator ─► radio, sensor
                                                                        ├─► switch, off at rest ─► servo
                                                                        └─► two diodes ─► LED
```

## What to buy, per unit

| Part | It must have | Why |
|---|---|---|
| **5 V source** | A **USB-A or USB-C port rated 5 V, 2 A or more**. Either a wall adapter with a safety mark for your country (UL or ETL in the US), or a power bank that **stays on at a very small load** ("always on" / "trickle" mode) | A squeeze peaks at about 1.2 A (1.4 A at worst). At rest the unit takes only about 2 mA. **Most power banks switch off below 50–100 mA**: the unit then goes dark after a few seconds or minutes |
| **USB cable** to USB-C, up to **2 m** | Sold for 3 A or for 15 W and more. USB **data** wires too if you also use it for flashing | A long thin cable loses voltage when the servo starts (table below) |
| **Tail:** USB-C **female** pigtail, 4 wires, about 15 cm | Bare ends red, black, white, green; rated 2 A or more; **5.1 kΩ resistors on CC1 and CC2 built in** (the listing should say "5.1k" or "works with C to C cables"); round jacket, whose diameter must fit the base's cable exit ([ordering.md](ordering.md)) | Without the resistors a USB-C charger gives no power at all. Two-wire tails give power but can't be used to flash |

**Power bank example:** the Voltaic V25 has an always-on mode on its USB-A port. That comes from search results, not from the maker's page:
check it before buying. Or keep the bank awake from the firmware: `SQZ_STAY_AWAKE` never dozes and draws about 90 mA all the time.
That satisfies many ordinary banks, but it drains a 10 000 mAh bank in roughly 3 days instead of weeks.

A power bank contains the battery that this design no longer has. Buy one with a UL 2056 or IEC 62133 mark, and charge it away from play.

## What it draws at 5 V (simulated; measure it)

| State | Current |
|---|---|
| Dozing, first 10 min after play | 2.3 mA |
| Dozing after that | 1.5 mA |
| Awake | about 90 mA |
| Servo starting while the radio sends | 1.2 A, 1.4 A at worst |
| 5 minutes of play | 10 mAh |
| A day with three sessions | about 66 mAh |

The clamp diode may leak up to 0.4 mA more, by its data sheet.

The servo's current is an **assumption** (0.6–1.1 A). Measure it: plug a **USB power meter** between the source and the cable, with a
maximum-hold display. Everything the unit draws goes through it.

## Which cable (`hardware/tools/power_sim.py`)

20 000 random units with the servo starting while the radio sends:

| Cable | 5 V at the board, typical / worst 1 % | Restarts |
|---|---|---|
| 1 m, 20 AWG power wires | 4.69 / 4.39 V | 0 |
| 1 m, 24 AWG | 4.58 / 4.27 V | 0 |
| 2 m, 24 AWG | 4.40 / 4.09 V | 0 |
| 2 m, 28 AWG (thin) | 3.91 / 3.57 V | 0 |
| 3 m, 28 AWG | 3.55 / 3.21 V | 11 % |

If a cable is too thin the unit says so: the **self-test** gives two quick pushes and fails below 4.3 V. In use, a red blink means less than
4.5 V at rest; below 4.2 V the plates stay still and only the light works. If the unit restarts anyway it pushes more gently next time.

## What protects it

- **Fuse F1:** resets itself. Holds 2 A, trips at 3.5 A. It protects the wiring behind it; the tail before it relies on the source's own limit.
  Silicone oil can harm this type of fuse, so keep RTV sealant and mold release off the board.
- **Surge clamp D4:** plugging in a live cable can ring up to about twice 5 V. The clamp holds it to 9.2 V at most, and every part on
  the 5 V rail is rated for more. If red and black are swapped, the clamp conducts and the fuse trips.
- **Only 10 µF at the plug** (the USB limit). The servo's 44 µF charge slowly, at 0.2 A, when the servo is switched on.
- **Data lines:** a static protector on each.
- **5 V only.** Without a USB-C power negotiation chip the unit can only ever receive 5 V from a proper source. Don't use a "trigger"
  cable, a quick-charge tester set to 9 V, or a car adapter of unknown make.

## The cord

- It carries 5 V, but a cord is still a **strangling and tripping hazard**. Use it with an adult present, keep it short, and don't use it in bed.
- The tail's socket is meant to pull apart when the cable is tugged. Never tape or lock the two together.
- Don't use it wet or near water: the socket on the tail is open.
- If the tail's jacket is cut, or it gets warm: unplug it and replace the tail.

## Why not a battery (24 December 2026)

Rev A had a 503030 lithium cell and Qi charging. No cell of that size was found with public papers for all of: a protection trip of 3 A or more,
the charge current, the size and UN 38.3 / IEC 62133. The seller asked for reports sent none. The nearest cell with a public data sheet
(SparkFun PRT-13851) is about 4 mm too long. A battery in a toy also needed guards, a drop test and charging rules. Rev A is in git
(commit `ae1fd4b`), with its battery specification in `squeeze/docs/battery.md`.
