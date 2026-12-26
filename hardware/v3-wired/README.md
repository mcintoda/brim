# brim v3 wired: the batteries stay out of the water

A thin sealed probe sits in the bath. A 1.5 m cable joins it to a dry box outside the tub that holds the batteries, Wi-Fi, buzzer and light.
**Concept only:** case modeled and checked for fit, no circuit boards drawn, nothing made or tested. Don't order v3 parts until v1's water test has passed.

![How it sits on a tub](out/in_use.png)
![Probe, cable and box](out/view_set.png)
![Opened up](out/view_open.png)

Rebuild: `python3 hardware/v3-wired/build.py` (parts and fit check), `render.py` (pictures).

## What it changes
| | v2 AAA | v3 wired |
|---|---|---|
| In the water | Everything, with 2 lithium cells | Sensors only, filled solid with potting |
| Changing batteries | Opens the waterproof seal | Opens the dry box; the probe is never opened |
| Batteries | 2 × AAA lithium only | 2 × AA, ordinary alkaline |
| Battery life (estimate) | ~1.5 years | ~2 years |
| Thickness in the tub | 15.7 mm + bracket | 8.1 mm (13.1 at the suction cup mounts), 41.8 × 79.6 mm |
| Wi-Fi | Radio partly below the water line | Radio outside the tub, should be better |
| Parts and assembly, printed / molded | $32.50 / $22.90 | about $36 / $25.50, many parts guessed |
| Downside | | A cable over the rim, a second thing to mount |

## Probe
- **Same electrodes as v1**, same size and 1.2 mm front wall, so v1's measurements and level code should carry over. Check after potting: it changes the dry readings a little.
- **The FDC1004 sits in the probe.** Only digital signals run in the cable. Running the electrodes through 1.5 m of cable would add far more capacitance
  than the ~4 pF the water adds, and it would change whenever the cable moved.
- FDC1004DGSR (C2865994) was in stock at JLC on 2026-12-26: 5,293 at $2.38 each for 100.
- M117Z for water temperature, at the bottom. LIS2DW12 for tilt: it has to be in the probe, or a probe knocked loose goes unnoticed.
- No openings, screws or O-ring. The weak point is the cable entry: water can creep along inside the jacket. Strip each wire bare for a few mm inside the
  potting so it is blocked there, and rough up the jacket so the potting grips.
- Sinks (about 35 g, displaces 28 cm³), so if a cup lets go it falls rather than floats. The tilt or "no water" change should show it.

## Cable: 1.5 m
- 4 wires: 3.3 V, ground, SDA, SCL. About 4 mm across, jacket rated for hot water (polyurethane or similar). Part not chosen.
- Speed 100 kHz. At ~100 pF/m plus the boards, about 200 pF; with 2.2 kΩ pull-ups the edges take ~0.4 µs (limit 1 µs). There is room for a longer cable, not tested.
- The probe is powered from a chip pin only while measuring, as in v1, so a cut or shorted cable sees tens of mA at 3.3 V. 100 Ω in series with SDA and SCL and
  a TPD4E05U06 static clamp (C138714) go at the box end.
- If the probe stops answering, brim should say "probe not connected" on the phone, not stay silent.

## Box
- 76 × 73 × 22 mm. ESP32-S3-MINI-1 (same as v1, keeps the firmware), TPS63900, RGB LED, buzzer, 2 × AA holder, and a real silence button in place of the double-tap (not modeled yet).
- Splash-proof, not for going under water: a foam gasket and an overlapping lid. The cable leaves at the bottom, with a drip loop.
- **It must be mounted where it can't fall into the bath:** outer tub wall, or the wall beside it. If it can fall in, the batteries can too.
- **No USB socket and no mains adapter, ever.** Running it from a charger while the probe is in the bath would link the bath to the mains supply.

## Noticing the water
v1 wakes when water touches a pad wired to the main chip. That can't work through the cable, so the box has to look:
- The ESP32-S3's low-power core reads PAD1 every 5 s while the main chip sleeps. Estimate: about 12 µA extra on v2's ~12 µA sleep and 1.35 mAh/day of use, through an 87 % regulator from ~2.6 V: about 2.8 mAh/day. 2,200 mAh usable gives ~2 years at one bath a day.
- Waking the whole chip instead is simpler, but costs about 200 µA: roughly 7 months. Good enough for a first prototype.

## Hazards to settle
- **Cable:** a loop over a tub rim can catch a child or trip someone. Keep it short, clip it at the rim, and consider a plug that pulls apart. brim is not a safety device.
- **Hidden probe leak:** exposed 3.3 V copper would corrode, and readings would drift. It is powered only for a few ms at a time.
- Someone qualified should review the design before anyone bathes with it.

## Next
1. Finish v1's water test. v3 uses the same FDC1004 sensing, so it decides this version too.
2. Try the cable: an FDC1004 board on 1.5 m of cable from a dev board. Compare the noise with v1's ±0.005 pF, still and with the cable moving.
3. Pot a dummy probe with a cable and a humidity dot. Soak it 1 h at 0.5 m in 45 °C water, then 20 cycles between 15 and 45 °C.
4. Choose the cable, AA holder, potting and box mount, then draw the two boards.
5. Firmware: low-power polling, "probe not connected", silence button, AA battery levels.
