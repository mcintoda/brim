# brim v2 case changes

v1 (`hardware/release/revC-proto-2026-11-23/`, made by `hardware/mech/`) is **ordered: don't change it**.
Fixes found since then go here. Files to print are in [`out/`](out/); rebuild and check with
`python3 hardware/v2/build.py`. Nothing here has been printed or tested yet.

| Part | v1 as ordered | v2 | Why |
|---|---|---|---|
| Plug | Flat inside | 0.26 mm raised pad, 31 mm across, behind the coil | The coil is 0.94 mm thick but 1.2 mm was left for it, so the foam hardly pressed. v1 needs a loose 0.25 mm shim, v2 doesn't |
| Plug | Qi ring 2 mm below the coil's center | Centered on the coil | Correct aim on the charger |
| Plug | Rating line missing (it fell off the shorter case) | 8 mm from the bottom edge | It has to be readable |
| Bracket | Keyholes 36 mm apart | 44 mm apart | Pressed 30 mm cups get 9 mm between them, not 1 mm |
| Bracket | Upper drain slot cuts into a keyhole pocket | Slots moved between the keyholes, 4.75 mm clear | No weak spot |
| Bracket | Plate corners R3, 0.5 mm sliver at the side wall | R1 | No sliver |
| Cup | – | Unchanged | A v2 plug also fits a v1 cup |

Both versions use the same O-ring (82 × 1.5 mm), 1/16" soft foam and 30 mm suction cups.

## Decide after testing v1
- **O-ring squeeze:** set `GLAND_DEPTH` from whichever v1 plug (nominal, tight or loose) seals best.
- **IP68 in the rating line:** a target, not a result. Remove it from any unit that hasn't passed the leak test.
- **Clamp posts:** they stop 0.2 mm short of the radio module on purpose, so they can't bend the board. Shorten that gap
  only if the top of the board moves in v1.
