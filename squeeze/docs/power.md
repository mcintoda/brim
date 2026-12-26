# squeeze: power (USB)

Each unit has a **USB-C socket in its bottom** and runs from a small power bank: **no battery, no charger, no coil** inside. Each unit needs its own 5 V source. What was tried before
and why it was dropped is at the end.

## The chain

```
 power bank ──► USB cable ──► USB-C socket on the main board, through the bottom ─────────────────┐
 (or wall         (short)      (the plug pulls out                                                 │
  adapter)                      if tugged)                          fuse 2 A ─► surge clamp ─► 5 V rail
                                                                        ├─► 3.3 V regulator ─► radio, sensor
                                                                        ├─► switch, off at rest ─► servo
                                                                        └─► two diodes ─► LED
```

## What to buy, per unit

| Part | It must have | Why |
|---|---|---|
| **Small power bank** | A **USB-A or USB-C port rated 5 V, 2 A or more**, 5000 mAh or so, UL 2056 or IEC 62133 mark. (A wall adapter with a safety mark works too) | A squeeze peaks at about 1.2 A (1.4 A at worst) |
| **USB cable** to USB-C, **0.3–1 m** | Sold for 3 A or for 15 W and more; plug grip no bigger than 12.35 × 6.5 mm (the USB-C standard's limit). USB **data** wires too if you also use it for flashing | A long thin cable loses voltage when the servo starts (table below) |

**Banks that switch themselves off.** Most power banks switch off below 50–100 mA, and a dozing unit takes only 2 mA. So the firmware for this
prototype **never dozes** (`CONFIG_SQZ_STAY_AWAKE=y` in `firmware/sdkconfig.defaults`) and draws about 90 mA. That should keep many ordinary banks on, but
not all: try yours for ten minutes. A 5000 mAh bank then lasts roughly a day and a half, so **unplug the unit after play**. With a wall adapter or an "always
on" bank, delete that line: the unit dozes at 2 mA.

A power bank contains the battery that this design no longer has. Buy one with a UL 2056 or IEC 62133 mark, and charge it away from play.

## What it draws at 5 V (simulated; measure it)

| State | Current |
|---|---|
| Dozing, first 10 min after play | 2.3 mA |
| Dozing after that | 1.5 mA |
| Awake | about 90 mA |
| Servo starting while the radio sends | 1.2 A, 1.4 A at worst |
| 5 minutes of play | 10 mAh |
| A day with three sessions | about 66 mAh if it dozes; about 2200 mAh if it never does and stays plugged in |

The clamp diode may leak up to 0.4 mA more, by its data sheet.

The servo's current is an **assumption** (0.6–1.1 A). The unit measures it itself: with a computer attached, the self-test and the console show it.
For the current of the whole unit, plug a **USB power meter** between the source and the cable, with a
maximum-hold display. Everything the unit draws goes through it.

## Which cable (`hardware/tools/power_sim.py`)

20 000 random units (with an earlier 15 cm tail; today there are no wires, so it is slightly better) with the servo starting while the radio sends:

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

- **Fuse F1:** resets itself. Holds 2 A, trips at 3.5 A. It protects everything behind it; the socket and 1 cm of copper before it rely on the source's own limit.
  Silicone oil can harm this type of fuse, so keep RTV sealant and mold release off the board. The fuse is on the underside, beside the socket.
- **Surge clamp D4:** plugging in a live cable can ring up to about twice 5 V. The clamp holds it to 9.2 V at most, and every part on
  the 5 V rail is rated for more.
- **Servo clamp D6:** the same part on the servo's supply, for what the motor feeds back when it brakes or is pushed.
- **Only 10 µF at the plug** (the USB limit). The servo's 44 µF charge slowly, at 0.2 A, when the servo is switched on.
- **Data lines:** a static protector on each, right beside the socket, then 22 Ω before the ESP32. The socket's metal shell goes straight to ground. The CC contacts lead only to resistors.
- **5 V only.** Without a USB-C power negotiation chip the unit can only ever receive 5 V from a proper source. Don't use a "trigger"
  cable, a quick-charge tester set to 9 V, or a car adapter of unknown make.

## The cord

- **Plugged in, the unit can't stand on a table.** Use the printed stand (`stand.stl`, [ordering.md](ordering.md) §2) or lay it on its side. Don't stand it on the plug: that can break the socket.
- It carries 5 V, but a cord is still a **strangling and tripping hazard**. Use it with an adult present, keep it short, and don't use it in bed.
- The plug is meant to pull out of the socket when the cable is tugged. Never tape or lock it in.
- Don't use it wet or near water.
- If the cable is damaged, or the plug or socket gets warm: unplug it.

## Why not a battery (24 December 2026)

Rev A had a 503030 lithium cell and Qi charging. No cell of that size was found with public papers for all of: a protection trip of 3 A or more,
the charge current, the size and UN 38.3 / IEC 62133. The seller asked for reports sent none. The nearest cell with a public data sheet
(SparkFun PRT-13851) is about 4 mm too long. A battery in a toy also needed guards, a drop test and charging rules. Rev A is in git
(commit `ae1fd4b`), with its battery specification in `squeeze/docs/battery.md`.
