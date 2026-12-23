# squeeze: battery specification

One per unit. No battery has been bought or measured yet. Shop pages could not be opened from the design environment: the
candidate figures below come from search results (2026-12-23), so check them on the page before paying.

## What it must be

| | Requirement | Why |
|---|---|---|
| Type | Single-cell lithium polymer, 3.7 V nominal, **4.20 V** full (not 4.35 / 4.4 V "LiHV") | The charger stops at 4.20 V |
| Size | Code **503030**. With its protection board at most **5.3 × 31 × 32.5 mm** | Measured in the case model: it lies on its side, wires towards the tall column, 1 mm from the plate, about 0.5 mm when a grip tips the plate |
| Capacity | 400–500 mAh (430 or more preferred) | About 6 days at 3 sessions a day with 400 mAh (simulated) |
| Protection board (PCM) | **Required:** overcharge (~4.25–4.30 V), over-discharge (2.4–3.0 V), overcurrent, short circuit | A child holds it |
| Overcurrent trip | **3 A or more**; never below 2.5 A | Servo start: 1.2–2.5 A for some tens of ms. If the PCM trips, the whole unit switches off and restarts |
| Discharge | 2 A pulses of 0.1 s; 0.5 A continuous | Same |
| Resistance, cell + PCM + wires | 0.20 ohm or less wanted, 0.30 ohm at most | More makes the voltage dip restart the chip (`hardware/tools/power_sim.py`) |
| Charge current | Must allow **260 mA** or more | The board charges at 200 mA; 140–260 mA is accepted at bring-up |
| Temperature | Charge 0–45 °C, discharge -10–60 °C or wider | |
| Wires | 2: red +, black −, 26 AWG or thicker preferred (28 AWG works), 50 mm. No connector needed: they are soldered | Polarity varies by seller: measure it |
| Third wire (NTC) | Not needed: leave it off and insulated | The board has its own thermistor |
| Papers | UN 38.3, and IEC 62133 or UL 1642 | Ask the seller |

## Candidates

| | Verdict |
|---|---|
| **Liter energy battery 503030, 3.7 V 450 mAh, "1S 5C", with PCM, without connector** (Amazon ASIN B086LF7T1R), listed as 32 × 30 × 5 mm | **Buy this, then test it.** Right size and the only 503030 found that claims 5C. The trip current is not stated, a sister listing says "less than 5C", and no certificates were seen |
| A&S Power 503030, 430 mAh, 5.2 × 31 × 32.5 mm with PCM, UL / KC listed, 430 mA charge | **Better papers.** Fits exactly. Ask for a PCM that trips at 3 A or more (question below) |
| Jauch LP503030JU, 430 mAh, UL 1642, IEC 62133 | No: trips anywhere from **1.0 to 2.6 A**, 430 mA maximum |
| LiPol LP503030, 400 / 430 mAh | No: 200 / 215 mA maximum charge, up to 200 mohm, trip current not stated |
| 702030 or 602530, 400 mAh (some trip at 3–5 A) | No: too thick, they hit the plate |
| Bare drone / RC cells | No: normally no protection board |

**Question for a seller:** "503030 LiPo, 4.20 V, 430 mAh or more, with PCM: is the overcurrent protection 3 A or higher, is
2 A for 0.1 s allowed, is the total size within 5.3 × 31 × 32.5 mm, and can you send the datasheet and the UN 38.3 and
IEC 62133 reports?"

Order **3**: two units and one to spare.

## Test each one before soldering (adult, 5 minutes)

Reject it if any step fails. Do not test a swollen, dented or punctured cell.

1. **Look and measure:** flat, no dents, within 5.3 × 31 × 32.5 mm.
2. **Polarity:** the multimeter shows + on red, 3.6–4.2 V.
3. **Load test:** charge it full (4.1–4.2 V). Touch a **1.5 ohm, 10 W** resistor across the wires for **one second** while the
   multimeter reads the battery. That draws about 2.4 A, a hard servo start.
   - 3.60 V or more: good (under about 0.25 ohm). 3.45–3.60 V: usable. Below 3.45 V: reject.
   - 0 V, or it drops out: the protection trips too early: reject. (It resets when the load is removed.)
   - The resistor gets hot. Do it on a surface that does not burn.
4. **In the unit:** the console must not say `restarted: the battery sagged`, and the unit must not restart by itself when the
   plates move. A restart without that message can mean the protection tripped.
