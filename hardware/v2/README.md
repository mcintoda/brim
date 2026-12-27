# brim v2 case changes (Qi version)

> The current v2 direction is the lower-cost AAA version in [`../v2-aaa/`](../v2-aaa/). This one is kept as the alternative.

v1 (`hardware/release/revC-proto-2026-11-23/`, made by `hardware/mech/`) is **ordered: don't change it**.
Fixes found since then go here. Files to print are in [`out/`](out/); rebuild and check with
`python3 hardware/v2/build.py`. Nothing here has been printed or tested yet.

| Part | v1 as ordered | v2 | Why |
|---|---|---|---|
| Plug | Flat inside | 0.26 mm raised pad, 31 mm across, behind the coil | The coil is 0.94 mm thick but 1.2 mm was left for it, so the foam hardly pressed. v1 needs a loose 0.25 mm shim, v2 doesn't |
| Plug | Qi ring 2 mm below the coil's center | Centered on the coil | Correct aim on the charger |
| Plug | Rating line missing (it fell off the shorter case); it said IP68 | 8 mm from the bottom edge, without IP68 | It has to be readable, and IP68 isn't proven yet |
| Bracket | Keyholes 36 mm apart | 50 mm apart | Takes 40 mm cups. The 30 mm cups v1 needs are small enough to be a choking hazard |
| Bracket | Slots run up | Slots run sideways, one each way | Lifting brim out can't slide the bracket up and off its cups |
| Bracket | Upper drain slot cuts into a keyhole pocket | Slots moved between the keyholes, 10.75 mm clear | No weak spot |
| Bracket | Plate corners R3, 0.5 mm sliver at the side wall | R1 | No sliver |
| Plug | Screw holes open into the case, behind the O-ring | They end in solid plastic, at least 1 mm thick | Water at a screw could get in without passing the O-ring |
| Cup, plug | 0.1 mm between the screw head recess and the edge | 0.8 mm; lower screws moved to clear the coil | It could chip |
| Plug | 0.6 mm lip under the O-ring | 0.9 mm | Under JLC's 0.8 mm minimum |
| Plug | 0.1 mm gap to the cup | 0.2 mm, same 22 % squeeze when centered | JLC's tolerance is about ±0.2 mm, so it could jam |
| Plug | 1.5 mm back, lettering 0.35 mm deep | 2.0 mm back, bold lettering 0.5 mm deep | Room for the above. The case is 0.5 mm thicker (10.95 mm), and so is the gap to the Qi pad |
| Cup, plug | Old logo (as ordered) | New B logo and BRIM wordmark | New branding. **v1 and v2 parts don't mix:** order a full set |

Both versions use the same O-ring (82 × 1.5 mm) and 1/16" soft foam. The v2 bracket takes 40 mm suction cups.
**Don't order any v2 parts until v1 is fully tested.**

## Decide after testing v1
- **O-ring squeeze:** with the wider gap, a plug pushed fully to one side has 8 % squeeze on the loose side (v1: 15 %). The screws are meant to
  center it. Set `GLAND_DEPTH` from whichever v1 plug (nominal, tight or loose) seals best.
- **IP68:** put it back in `brand.RATING` (`build.py`) only once units have passed the leak test.
- **Clamp posts:** they stop 0.2 mm short of the radio module on purpose, so they can't bend the board. Shorten that gap
  only if the top of the board moves in v1.
