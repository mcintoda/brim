# squeeze: battery specification

One per unit. No battery has been bought or measured yet. Shop pages could not be opened from the design environment: the
candidate figures below come from search results (2026-12-23), so check them on the page before paying.

## What it must be

| | Requirement | Why |
|---|---|---|
| Type | Single-cell lithium polymer, 3.7 V nominal, **4.20 V** full (not 4.35 / 4.4 V "LiHV") | The charger stops at 4.20 V |
| Size | Code **503030**. With its protection board at most **5.3 × 31 × 32.5 mm** | Measured in the case model: it lies on its side, 1 mm from the plate, about 0.5 mm when a grip tips the plate, 0.25 mm from the two printed guards round its ends |
| Capacity | 400–500 mAh (420 or more preferred) | About 6 days at 3 sessions a day with 400 mAh (simulated) |
| Protection board (PCM) | **Required:** overcharge (~4.25–4.30 V), over-discharge (2.4–3.0 V), overcurrent, short circuit | The first line of defence if something goes wrong |
| Overcurrent trip | **3 A or more**; never below 2.5 A | Servo start: 1.2–2.5 A for some tens of ms. If the PCM trips, the whole unit switches off and restarts |
| Discharge | 2 A pulses of 0.1 s; 0.5 A continuous | Same |
| Resistance, cell + PCM + wires | 0.20 ohm or less wanted, 0.30 ohm at most | More makes the voltage dip restart the chip (`hardware/tools/power_sim.py`) |
| Charge current | Must allow **260 mA** or more | The board charges at 200 mA; 140–260 mA is accepted at bring-up |
| Temperature | Charge 0–45 °C, discharge -10–60 °C or wider | |
| Wires | 2: red +, black −, 26 AWG or thicker preferred (28 AWG works), 50 mm. Order it with the wires at the **lower** corner as it lies in the unit (within 14 mm of the floor), towards the tall column | They leave through a channel in the guard on that side |
| Connector | A small **polarised plug pair rated 3 A or more**, the battery's half with covered (female) contacts. Mated size at most **25 × 8 × 4.5 mm**, in front of the servo | The board's half is soldered with no battery near it. Never solder to a live battery. Polarity varies by seller: measure it before plugging in |
| Third wire (NTC) | Not needed: leave it off and insulated | The board has its own thermistor |
| Papers | UN 38.3, and IEC 62133 or UL 1642 | **Get them in writing before paying** |

## The choice

**No 503030 found has public papers that meet the table (2026-12-24).** The best buyable cell with a public data sheet is longer:

**SparkFun PRT-13851 (Data Power DTP502535), 400 mAh, $7.98, in stock on 2026-12-24.** Data sheet and shop page read directly:
trip **2.5–4.5 A** (10 ms), charge up to 400 mA, 1C continuous, 200 mohm at most, 4.20 V, protection board (DW01+ and 8205).
Size 5.0 × 25 × 35.3 mm in the data sheet, **5 × 26.5 × 36.9 mm on the shop page**. Open points:

- It is too long for the present case. The guards need the case about 3 mm wider (52 to about 55 mm): not decided, not drawn.
- The lower end of the trip range equals our worst-case peak (2.5 A), and no pulse rating is given: the load test below decides.
- Overcharge protection trips at 4.15–4.25 V, so it may end a charge slightly early. Harmless.
- Public papers are the data sheet and an MSDS (for another size). No UN 38.3 or IEC 62133 report is posted.
- SparkFun currently ships it by ground within the contiguous USA only.
- Its plug is a JST-PH (2 A). Replace it with the 3 A plug, one wire at a time.

FP Battery LP503030 fits, but its data sheet (read directly) allows only 210 mA charge and 1.26 A pulses, with a 3–5 A trip.
Its IEC 62133 line covers "the battery parts", with no report. To use a 503030 from any maker:
Order only when the seller has confirmed all of this in writing:

- [ ] the UN 38.3 report, and the IEC 62133 or UL 1642 report, **for this cell**, both received;
- [ ] the protection trips at **3 A or more**, and 2 A for 0.1 s is allowed;
- [ ] the total size is within 5.3 × 31 × 32.5 mm.

If they can't, use another seller who can. Don't drop a condition.

| Others | Verdict |
|---|---|
| A&S Power 503030, 430 mAh, listed UL / KC | **No** (was the first choice until 2026-12-24): its own pages list a trip of **1.0–3.0 A** (another says 1.0–3.5 A), and the seller sent no reports |
| Liter energy battery 503030, 450 mAh, "1S 5C" (Amazon ASIN B086LF7T1R) | **No:** no safety papers seen, and the trip current is not stated |
| Jauch LP503030JU, 430 mAh, UL 1642, IEC 62133 | No: trips anywhere from **1.0 to 2.6 A**, 430 mA maximum |
| LiPol LP503030, 400 / 430 mAh | No: 200 / 215 mA maximum charge, up to 200 mohm, trips at 2–4.5 A |
| 702030 or 602530, 400 mAh (some trip at 3–5 A) | No: too thick, they hit the plate |
| Bare drone / RC cells | No: normally no protection board |

**Question for a seller:** "503030 LiPo, 4.20 V, 420 mAh or more, with PCM: is the overcurrent protection 3 A or higher, is
2 A for 0.1 s allowed, is the total size within 5.3 × 31 × 32.5 mm, and can you send the datasheet and the UN 38.3 and
IEC 62133 reports?"

Order **3**: two units and one to spare.

## Test each one before it goes in (adult, 5 minutes)

Reject it if any step fails. Do not test a swollen, dented or punctured cell.

1. **Look and measure:** flat, no dents, within 5.3 × 31 × 32.5 mm.
2. **Polarity:** the multimeter shows + on red, 3.6–4.2 V.
3. **Load test:** fit its plug first (one wire at a time, the other insulated), or buy it with the plug fitted. Charge it full (4.1–4.2 V). Touch a **1.5 ohm, 10 W** resistor across the wires for **one second** while the
   multimeter reads the battery. That draws about 2.4 A, a hard servo start.
   - 3.60 V or more: good (under about 0.25 ohm). 3.45–3.60 V: usable. Below 3.45 V: reject.
   - 0 V, or it drops out: the protection trips too early: reject. (It resets when the load is removed.)
   - The resistor gets hot. Do it on a surface that does not burn.
   - Do it **through the plug pair**, so that the plug and its joints are tested too. The plug must stay cool.
4. **In the unit:** the console must not say `restarted: the battery sagged`, and the unit must not restart by itself when the
   plates move. A restart without that message can mean the protection tripped.

## Drop test with a dummy, before any battery goes in

The guards were calculated for a finger pressing with 100 N. **Drops were not calculated.** So test them, without a battery:

1. Make a dummy of 5.3 × 31 × 32.5 mm and about 10 g, soft enough to show a dent (modelling clay in thin card).
2. Build a complete unit with it, skin on. Drop it from **1 m** onto a hard floor: on the base, on the dome, on each of the four sides,
   and at a slant on a guard's corner. Do each one three times.
3. Open it. Reject the design, not just the part, if the dummy has a dent, a cut or a scratch, if a guard, column, post or screw is
   cracked or loose, or if a guard touches the dummy.
4. Press hard with a thumb on each guard and between them. The dummy must stay unmarked.

After any real hard drop: stop using the unit, open it and look at the battery. If it is dented, swollen, warm or smells sweet,
unplug it if that is safe, put it outdoors away from anything that burns, and take it to battery recycling.

## Charging and use

- Charge at **room temperature** (15–25 °C), on a hard surface, never in bed, on a sofa, in the sun or under a cover.
- Charge **where an adult is present and awake**, and take it off when it is full.
- The first full charge: feel it every 10 minutes. Warm is expected (about 10 °C above the room). Too hot to hold: take it off and stop.
- Use it supervised only, and keep it out of a child's reach otherwise. The skin peels off without tools (see design.md, Safety).
