# brim v2: the lower-cost version with 2 × AAA lithium

Replaces the Qi-charged v2 in [`../v2/`](../v2/), which is kept in case Qi wins after all.
**Don't order any v2 parts until v1 is fully tested.** Nothing here has been made or tested.
Rebuild and check the case with `python3 hardware/v2-aaa/build.py`; files are in [`out/`](out/).

![Front, back, and in its bracket](out/view_closed.png)
![Opened up](out/view_exploded.png)
![Sections through the case](out/section.png)

The battery contacts are drawn as plain blocks: the part is not chosen. The color pictures come from `tools/render3d.py`.

## What changes from v1
| | v1 | v2 AAA |
|---|---|---|
| Power | 320 mAh LiPo, Qi charging | 2 × AAA lithium (FR03, Energizer L92) in series, replaced by the user |
| Battery life (estimate) | ~6 months per charge | ~1.5 years per pair, one bath a day |
| Water sensing | FDC1004 | The ESP32-S3's own touch inputs, same electrodes |
| Water temperature | TMP117 | M117Z, lower cost, same pads |
| Thickness | 10.45 mm | 15.7 mm |
| Plug | Screw holes open into the case, 0.1 mm gap to the cup, 0.6 mm lip | Screw holes end in solid plastic (≥ 1 mm), 0.2 mm gap, 1.0 mm lip, screws further from the edge, deeper lettering |
| Outline, board size, O-ring, screws | 43.8 × 107.6 mm | The same |
| Weight (estimate) | | ~55 g. It floats, so the bracket has two spring fingers that click into the cup |
| Bracket | 18.1 cm³ | 12.7 cm³: 2.5 mm plate, thick only at the keyholes. 40 mm cups |

## Cost per unit (cost model, 1,000 units, estimates)
| Parts and assembly | Printed case | Molded case |
|---|---|---|
| Full design (Qi, with pad) | $42.10 | $32.50 |
| **v2 AAA, cells included** | **$32.50** | **$22.90** |
| v2 AAA, sold without cells | $28.10 | $18.50 |

Certification and molds are extra. About $3 of the saving is the FDC1004, which a Qi version can drop too. The insulating cover is not in the model yet (cents).
The change of battery saves about $1.55, plus $3.50 if a pad would have been in the box and $4.40 if the cells are not.
A cheaper generic Qi coil (not quoted) could make Qi without a pad cost about the same as AAA.

## Battery life
Sleep ~12 µA at 3.3 V (v1's ~20 µA less the LDO, charger leakage and cell protection), active use ~1.35 mAh/day at 3.3 V.
Through a regulator at 85–88 % from ~3 V that is about 2 mAh/day. 1,200 mAh gives about 1.6 years. At twice the use, about 10 months.

## Board (rev A: routed, not made or tested)
![Back of the board](out/board_B.png)

Schematic: [`out/schematic.pdf`](out/schematic.pdf). Board: `kicad/brim_aaa.kicad_pcb`. JLC files: `fab/` (for a quote only). 37 placed parts, all in JLC's library.
It started from the routed rev C board, so the module, accelerometer, LED and buzzer circuits are the ones v1 will test.

- **Gone:** Qi charger and coil, LiPo, RT9080, FDC1004.
- **Regulator U8:** TPS63900 (C1518762), L2 2.2 µH 3.6 A, 10 µF in, 2 × 10 µF out plus 10 µF at the module. It gives 0.4 A from ≥ 2.0 V in;
  Wi-Fi peaks at ~0.35 A, so there is little margin.
- **R40 must be 16.2 kΩ** (3.3 V). TI's example circuit shows 36.5 kΩ, which gives **5 V** on this board and would destroy the ESP32. Check it on every board.
- **Reverse polarity:** Q2 (AO3401A) blocks both cells fitted backward.
- **Contact pads:** 8 × 5.8 mm, top and bottom, for hand-soldered contacts. No contact chosen; JLC has none. Up to 6.5 mm of room at each end.
- **Water temperature U3:** Mysentech M117Z (C3010933, $0.46 at 100), I2C address 0x44, between the bottom contacts, with C20 beside it.
  Same pads as the TMP117 (C699536, about $1.10), so either can be fitted; the firmware finds out which.
  Only the **Z** version will do: the plain M117 is ±0.1 °C just at 28–43 °C, and the M117B is ±0.5 °C at another address.
  A thermistor was tried on paper and dropped: about ±0.9 °C (±1.9 °C worst case) without calibrating each unit, and units will not be calibrated.
- **Under the cells:** no copper on the back within 3 mm of where they touch, except the contacts. The electrode lanes run on an inner layer. Still use the 0.2 mm film.
- **Bench supply:** take the cells out before feeding TP1 (3.3 V) or TP7 (battery).

Checks: 0 clearance errors, 0 unconnected, 0 track joints or copper notches under 90°, all 184 pins agree with the schematic (`tools/check_board.py`).
Tools: `tools/board.py schematic`, `tools/drc.py`, `tools/check_board.py`, `tools/board.py jlc_outputs DIR --variant=both`.
`make_board.py`, `close_lanes.py`, `move_vias.py` and `swap_tmp117.py` built this board once; the board file is now the master, so don't re-run them.
To tidy tracks: `../tools/redraw45.py`, `close_gaps.py`, `fill_notches.py`, then check with `tools/angles.py` and `../tools/acid_traps.py` (both must say 0).
Don't use `tidy_board.py` or `no_acute.py`: they leave fragments, and `no_acute.py` misses branches that join partway along a track.

## Insulating cover (static protection)
Changing the cells exposes the board, so a clear 0.25 mm polycarbonate film ([`out/cover.dxf`](out/cover.dxf), 36 × 37.7 mm) covers the electronics
and test pads. It is meant to keep fingers and sparks off the main chip's reset, boot and USB pads. Not tested.

- Taped (0.1 mm) to the module's metal can only, clear of the antenna end. Opening for the buzzer wires.
- Stops 1.5 mm short of the battery contacts and well below the vent, so neither is blocked. The two plug posts are 0.35 mm shorter to make room.
- It stays in place at a battery change. Solder the buzzer wires and flash the board before fitting it.

## Next board revision
- **Static protection diode, D2:** space for one across the battery input (BATT_IN to GND), next to BT1. **It must be the two-way (bidirectional) kind:**
  a one-way diode there would short the cells if they are fitted backward. 5 V working voltage, well under 1 µA leakage at 3.6 V (sleep is ~12 µA).
  Leave it unfitted unless a static test shows it is needed. Part not chosen.
- **Buzzer wires:** they join the board to the back cover, which the user now removes. Use sprung contacts or a connector, or leave enough slack.

## Water temperature accuracy (not measured)
The M117Z is rated ±0.1 °C at 0–50 °C (±0.2 °C to 60 °C) with no calibration, against ±0.5 °C in SYS-PF-03. That is the maker's claim: before
ordering in number, put a handful in the same warm water as a TMP117 and compare. The wall and board in between add lag and probably a low
reading. If v1's water test shows the same offset on every unit, one fixed correction in the firmware covers it. The metal battery
contacts sit next to the sensor here, so check v2's offset as well.

## Firmware changes (only the temperature sensor is done)
- Pins: as v1. GPIO8 (touch guard channel), GPIO13 (Qi) and GPIO40 (charge) are not connected. The M117Z driver is done (`watertemp.c`, builds and passes host tests, not run on a chip yet).
- After new cells, let the level sensing re-learn its dry values by itself: the cells' metal sits behind the electrodes.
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
1. v1 passes with **touch sensing** (the sensing comparison), and its water-temperature offset is known.
2. Choose the battery contact. Cells, contacts and vent patch in hand, measured against `build.py` and the pads.
3. Look at U8, Q2, U3 and U7 in JLC's placement preview: their rotation is not confirmed for this board.
4. Bench: Wi-Fi peaks from two nearly empty cells, and sleep current.
5. Spring fingers: ~1.9 N each on paper against 0.17 N of float. Check the feel and that they don't snap off.
6. Static test (IEC 61000-4-2) at the seam, screws and vent when closed, and at the battery contacts when open. It should survive and restart by itself.
