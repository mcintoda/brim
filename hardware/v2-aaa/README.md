# brim v2: the lower-cost version with 2 × AAA lithium

Replaces the Qi-charged v2 in [`../v2/`](../v2/), which is kept in case Qi wins after all.
**Don't order any v2 parts until v1 is fully tested.** Nothing here has been made or tested.
Rebuild and check the case with `python3 hardware/v2-aaa/build.py`; files are in [`out/`](out/).

![Sections through the case](out/section.png)

## What changes from v1
| | v1 | v2 AAA |
|---|---|---|
| Power | 320 mAh LiPo, Qi charging | 2 × AAA lithium (FR03, Energizer L92) in series, replaced by the user |
| Battery life (estimate) | ~6 months per charge | ~1.5 years per pair, one bath a day |
| Water sensing | FDC1004 | The ESP32-S3's own touch inputs, same electrodes |
| Water temperature | TMP117 | NTC thermistor |
| Thickness | 10.45 mm | 15.7 mm |
| Outline, board size, O-ring, screws | 43.8 × 107.6 mm | The same |
| Weight (estimate) | | ~55 g. It floats, so the bracket has two spring fingers that click into the cup |
| Bracket | 18.1 cm³ | 12.7 cm³: 2.5 mm plate, thick only at the keyholes. 40 mm cups |

## Cost per unit (cost model, 1,000 units, estimates)
| Parts and assembly | Printed case | Molded case |
|---|---|---|
| Full design (Qi, with pad) | $43.00 | $33.40 |
| **v2 AAA, cells included** | **$32.12** | **$22.52** |
| v2 AAA, sold without cells | $27.72 | $18.12 |

Certification and molds are extra. Most of the saving is the FDC1004 and TMP117 (about $5), which a Qi version can drop too.
The change of battery saves about $1.55, plus $3.50 if a pad would have been in the box and $4.40 if the cells are not.
A cheaper generic Qi coil (not quoted) could make Qi without a pad cost about the same as AAA.

## Battery life
Sleep ~12 µA at 3.3 V (v1's ~20 µA less the LDO, charger leakage and cell protection), active use ~1.35 mAh/day at 3.3 V.
Through a regulator at 85–88 % from ~3 V that is about 2 mAh/day. 1,200 mAh gives about 1.6 years. At twice the use, about 10 months.

## Board changes (not started)
- **Remove:** U2 BQ51050B and its parts, the coil pads, J1, Q1 and the Qi-detect parts, TH1, U4 RT9080, U5 FDC1004 with R22–R26, U3 TMP117.
- **Fit:** R11–R17 and R20 (touch links).
- **Regulator:** TPS63900 (LCSC C1518762), 2.2 µH inductor rated ≥ 2 A, ≥ 5 µF in and ≥ 10 µF out *after* DC bias, plus bulk
  capacitance for Wi-Fi peaks. It gives 0.4 A from ≥ 2.0 V in; Wi-Fi peaks at ~0.35 A, so there is little margin. JLCPCB showed no stock on 2026-12-26.
- **Reverse polarity:** a P-MOSFET, and contacts shaped so a cell put in backward doesn't connect.
- **Contacts:** at board y 48–50.5 and 95–97.5, ~9 mm wide, 2.5 mm deep. Part not chosen: this space is an assumption.
- **Water NTC:** at board (19, 98.6), at the bottom edge.
- **Keep:** the 4-layer stack. The shield plane on L2 is what makes the electrodes work; a 2-layer board needs new sensing work.
- No parts or bare vias under the cells (y 50.5–95). A 0.2 mm film insulates them from the board.

## Firmware changes (not started)
- Battery percentage for lithium AAA: the voltage stays nearly flat until the end, so use coarse levels (good / low / replace) and warn early.
- "Replace both cells" in place of "put brim on a Qi charger". Reset the low-battery flag on new cells, not on charging.
- Everything that relies on the charger needs a new trigger, e.g. double-tap: setup mode, unlocking settings, updates over Wi-Fi.
- Refuse an update over Wi-Fi when the cells are low.

## Safety points for someone qualified to check
- **Lithium primaries only, both new.** The back of the case says so. Alkaline cells leak and give off more gas; NiMH cells don't suit the low-battery warning.
- **The cells must not be charged:** nothing on the board, USB included, may feed current back into them.
- **Vent:** a 3 mm hole in the plug under a stick-on waterproof membrane, meant to let slow gas out of the sealed case.
  It isn't sized for a failing cell. The patch sits above the full line but still gets wet and can be under water.
- **Failing cell:** Energizer's application manual says not to obstruct the cell's own pressure vent (opens at ~150 °C), so leave the cell
  ends open: no potting. What a venting cell does to this sealed case has not been worked out.
- **Peak current:** Wi-Fi draws ~0.35 A at 3.3 V, about 0.6 A from the cells. Energizer gives 2.0 A continuous for the AA size; a seller lists
  1.5 A for AAA. Confirm it on the L92 datasheet.
- **Door:** four screws, so it needs a tool to open. That is meant to keep children away from the cells.
- **The user opens the seal.** This is the main leak risk of this version. Pack a spare greased O-ring and show the steps.
  Self-tapping screws wear the plastic: test 10 open-and-close cycles, then a leak test.

## Check before ordering
1. v1 passes with **touch sensing** (the sensing comparison) and an NTC proves good to ±0.5 °C.
2. Cells, contacts, vent patch and regulator in hand, measured against `build.py`.
3. Bench: Wi-Fi peaks from two nearly empty cells, and sleep current.
4. Spring fingers: ~1.9 N each on paper against 0.17 N of float. Check the feel and that they don't snap off.
5. Requirement SYS-PF-04 (≤ 11 mm thick) doesn't hold here. Decide whether ~16 mm is acceptable.
