# brim v3 wired: the batteries stay out of the water

A thin sealed probe sits in the bath. A 1.5 m cable joins it to a dry box outside the tub that holds the batteries, Wi-Fi, buzzer and light.
**Design only:** the case and both boards are drawn and pass their computer checks. Nothing has been made or tested, and there is no v3 firmware. Don't order v3 parts until v1's water test has passed.

![How it sits on a tub](out/in_use.png)
![Probe, cable and box](out/view_set.png)
![Opened up](out/view_open.png)

Rebuild: `python3 hardware/v3-wired/build.py` (parts and fit check), `render.py` (pictures).

## The two boards
| | Probe board | Box board |
|---|---|---|
| Size | 38 × 75.8 × 1.0 mm, 4 layers | 34 × 62 × 1.6 mm, 2 layers |
| Parts | 7, all on the back | 32, all on the front |
| On it | FDC1004, M117Z, LIS2DW12, cable pads | ESP32-S3-MINI-1, TPS63900, light, silence button, buzzer pads, probe connector, 2 × AA pads |
| Schematic | [PDF](out/brim_probe_schematic.pdf) | [PDF](out/brim_box_schematic.pdf) |
| KiCad files | `kicad/brim_probe.*` | `kicad/brim_box.*` |
| JLC files | `fab/probe/` | `fab/box/` |

![Probe board, front and back](out/board_probe.png)
![Box board, front and back](out/board_box.png)

- **Checks passed on both:** KiCad design rules (only lettering notes left), every pin matches the schematic, nothing unconnected, no acute track angles.
- **JLC files are for a quote.** The placement angles of most parts are unconfirmed: check each one in JLC's preview, as on v1.
- **SDA and SCL are GPIO1 and GPIO2**, not v1's GPIO10 and 11. The low-power core can only read I2C on those pins, so the firmware needs a change.
- **Box:** the two holes beside the antenna take plastic pegs from the case, never metal screws. The two at the bottom take screws.
- **Assembly order:** feed the cable through the box's hole first, then crimp the plug. The plug doesn't fit through the hole.
- The test pads are for loading firmware on the bench, with the cells out and the probe dry.

Rebuild a board: `cd tools`, then `probe_sch.py`, `probe_pcb.py`, `check.py probe`, `view.py probe`, `fab.py probe` (same with `box`).

## What it changes
| | v2 AAA | v3 wired |
|---|---|---|
| In the water | Everything, with 2 lithium cells | Sensors only, filled solid with potting |
| Changing batteries | Opens the waterproof seal | Opens the dry box; the probe is never opened |
| Batteries | 2 × AAA lithium only | 2 × AA, ordinary alkaline |
| Battery life (estimate) | ~1.5 years | ~2 years |
| Thickness in the tub | 15.7 mm + bracket | 9.0 mm (14.0 at the suction cup mounts), 41.8 × 79.6 mm |
| Wi-Fi | Radio partly below the water line | Radio outside the tub, should be better |
| Parts and assembly, printed / molded | $32.50 / $22.90 | about $36 / $25.50, many parts guessed |
| Downside | | A cable over the rim, a second thing to mount |

## Probe
- **Same electrodes as v1**, at the same size and heights, behind the same 1.2 mm front wall plus 0.3 mm of potting.
- **The FDC1004 sits in the probe.** Only digital signals run in the cable. Running the electrodes through 1.5 m of cable would add far more capacitance
  than the ~4 pF the water adds, and it would change whenever the cable moved.
- **No battery or coil ties the water to the circuit any more**, as they help to in v1, so each pad's change can be smaller. Field model of the real board, water touching nothing else (worst case) / water grounded:

  | Water covers | Pad 1 | Pad 5 | Pad 6 | Reference |
  |---|---|---|---|---|
  | 8 mm (pad 1) | 1.0 / 3.9 pF | 0 | 0 | 0 |
  | 47.5 mm (pad 5) | 2.4 / 3.9 | 2.8 / 4.7 | 0.2 / 0.4 | 0 |
  | 57 mm (pad 6, full) | 2.5 / 3.9 | 2.9 / 4.7 | 2.9 / 4.6 | 0 / 0.1 |
  | 73 mm (everything) | 2.5 / 3.9 | 3.0 / 4.7 | 3.1 / 4.7 | 2.2 / 3.2 |

  The 0.3 mm of potting costs about 18 % of the signal. It is there so no air stays trapped between the board and the wall.

  v3 needs its own thresholds, or thresholds learned from a first bath; v1's won't carry over unchanged.
- The ground copper on the back is what ties the water in. The extra ground pad on the front (E9) adds almost nothing in the model; it stays because it costs nothing.
- The FDC1004's shield output drives 302 to 311 pF in the model; its limit is 400 pF.
- FDC1004DGSR (C2865994) was in stock at JLC on 2026-12-26: 5,293 at $2.38 each for 100.
- M117Z for water temperature, at the bottom. LIS2DW12 for tilt: it has to be in the probe, or a probe knocked loose goes unnoticed.
- **Filling it (not tried):** cable in first, neck of the collar down. Pour a thin layer, lower the board in from one edge onto its ten 0.3 mm feet, fill the rest,
  then press the back on. Its rim sinks 1 mm into the potting; air and extra potting leave through two 2 mm holes, which must end up full. Use a thin, slow-setting potting.
- The collar leaves 0.9 mm of potting around the cable for 8.5 mm, and a tight 1.5 mm neck centers it.
- No screws or O-ring. The weak point is the cable entry: water can creep along inside the jacket. Strip each wire bare for a few mm inside the
  potting so it is blocked there, and rough up the jacket so the potting grips.
- Sinks (about 38 g, displaces 32 cm³), so if a cup lets go it falls rather than floats. The tilt or "no water" change should show it.

## Cable: 1.5 m
- 4 wires: 3.3 V, ground, SDA, SCL. About 4 mm across, jacket rated for hot water (polyurethane or similar). Part not chosen.
- Speed 100 kHz. At ~100 pF/m plus the boards, about 200 pF; with 2.2 kΩ pull-ups the edges take ~0.4 µs (limit 1 µs). There is room for a longer cable, not tested.
- The probe is powered from a chip pin only while measuring, as in v1, so a cut or shorted cable sees tens of mA at 3.3 V. 100 Ω in series with SDA and SCL and
  a TPD4E05U06 static clamp (C138714) go at the box end.
- If the probe stops answering, brim should say "probe not connected" on the phone, not stay silent.

## Box
- 79 × 77 × 22 mm. ESP32-S3-MINI-1 (same as v1, keeps the firmware), TPS63900, RGB LED, buzzer, 2 × AA holder, and a real silence button in place of the double-tap. You press the ring on the lid: the lid is thinned to 0.8 mm there and a post reaches the button. The light shows through the same thin spot. Neither has been tried.
- Splash-proof, not for going under water: a foam gasket and an overlapping lid held by four M2 × 6 screws, which end in solid plastic. None is near the antenna. The cable leaves at the bottom through a rubber grommet (6.4 mm hole, 1.6 mm wall, 4 mm cable; part not chosen), with a drip loop.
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
4. Choose the cable, AA holder, potting and box mount, then get the boards quoted.
5. Firmware: new SDA/SCL pins, own level thresholds, low-power polling, "probe not connected", silence button, AA battery levels.
