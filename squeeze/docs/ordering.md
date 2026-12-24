# squeeze: what to order, where, and how to put it together

Everything for **one pair** (a parent's unit and a child's unit). Prices are rough (USD, late 2026).

| # | Order | From | Files | ~$ |
|---|---|---|---|---|
| 1 | Main board, assembled (all parts on top) | **JLCPCB** PCB + PCBA | `hardware/fab/squeeze-gerbers.zip`, `bom_jlc.csv`, `cpl_jlc.csv` | 60–90 for 2 assembled (5 bare) |
| 2 | Printed parts for both units + the skin mold | **JLC3DP** | `hardware/mech/out/*.stl` | 40–60 |
| 3 | Parts JLC does not mount (coil, battery, servo, antenna, O-rings, screws) | DigiKey or Mouser (coil) / Amazon | `hardware/fab/hand_parts.csv`, list below | 50–70 |
| 4 | Silicone for the skins | Smooth-On dealer / Amazon | the mold from #2 | 70–80 |

The skin is the one part JLC can't make. JLC3DP prints, but it doesn't cast silicone, and its flexible
print material (TPU, about Shore 88A) is far too stiff to squeeze. You cast the two skins at home in the
printed mold, in about 30 minutes of work plus curing (section 4). If you'd rather not, a vacuum-casting service
(for example PCBWay's) can make them from `out/skin.step`; ask for the softest silicone they offer (about Shore 10–20A).

## Order in two steps

The mechanics have never been built, so prove them on **one unit** before paying for the rest:

1. **First:** one set of printed parts with the mold and `cam_gauge.stl` (section 2), one servo, O-rings, screws and the
   silicone. Fit the horn, cast a skin, assemble it without electronics and turn the servo with a cheap servo tester.
   Check that it closes, the plates move freely, and a push against your hand feels right.
2. **Then:** the boards, the second set of prints and the remaining hand parts. Do the drop test with a dummy battery
   ([battery.md](battery.md)) before a real battery goes into any unit.

---

## 1. JLCPCB: the main board

Upload `hardware/fab/squeeze-gerbers.zip` at jlcpcb.com → *Order now*.

| Setting | Value | Why |
|---|---|---|
| Layers | **4** | Solid ground plane under the module and the charger |
| PCB thickness | **1.0 mm** | Height budget inside the base |
| Surface finish | **ENIG** | Flat pads for the QFN, the LGA sensor and the module |
| Via covering | Tented (default) | |
| Min via hole / diameter | 0.2 / 0.45 mm (JLC standard for 4 layers) | 97 of the 152 vias are 0.45/0.2 (fan-out, ground); the rest 0.5/0.25 |
| Quantity | 5 (minimum) | Assemble 2, or 3 to keep a spare |
| Everything else | default | |

The outline includes the **LED tab** above the top edge. It is joined by one 5.9 mm neck with mouse-bite holes, and JLC
routes it as one board.

`hardware/tools/check_dfm.py` measures the board against JLC's published limits (tracks, holes, pads, mask, edge, tab, order
files): all pass. Run it with `--stock` just before ordering: it asks JLC for the live stock of every line in the BOM.

**PCB Assembly** (switch it on in the same order):
- Choose **Standard PCBA**, not Economic: Economic does not offer this board's 1.0 mm thickness with ENIG.
- The board is 43 × 38 mm and Standard assembly needs at least 70 × 70 mm, so ask for **edge rails and fiducials added by
  JLCPCB**, or let JLC panelise it. Remark for the order: "Please add rails, do not break off the LED tab."
- Assemble **top side**, quantity 2 (or 3). Tooling holes: added by JLC.
- Upload `bom_jlc.csv` and `cpl_jlc.csv`.
- **BOM check:** every line carries its JLC part number, and all 35 were in stock on 2026-12-22. The scarcest are the ESP32
  module (2,637) and the current monitor (3,783).
- **Placement preview: check pin 1 of the polarised parts.** KiCad and JLC sometimes disagree by 90/180°.
  `hardware/fab/cpl_jlc.csv` already carries the known corrections from the JLC rotation database:
  U3 RT9080 (TSOT-23) +180°, J3 USB-C +180°. The rest have no database entry, so compare
  JLC's red pin-1 dot with **[docs/img/pin1_check.png](img/pin1_check.png)** (red ring = pad 1):

  | Part | Pad 1 should be | Board mark |
  |---|---|---|
  | U1 ESP32-C3-MINI-1U | GND, near the bottom-right corner of the module (module rotated 180°, antenna socket up) | silk circle |
  | U2 BQ51050B | top-left corner pad (PGND) | silk triangle |
  | U3 RT9080 | VIN pad, bottom-left | silk triangle |
  | U4 BMP581 | right side, lower of the two pads (VDDIO) | silk triangle at the bottom-right corner |
  | U5 TPS61023 | top-left (FB) | silk triangle |
  | U6 INA226 | bottom-right (A1) | silk triangle |
  | D1 RGB LED | the LED's pin 1 (red cathode) is at top-left, by the silk dot (datasheet-checked) | silk dot |
  | J3 USB-C | mouth at the board edge (keyed shell) | outline |

  Rotate any that are wrong in the preview. JLC's engineers also review it before production.
  D2 and D3 (next to the USB-C) work either way round. If C2987697 is out of stock, C48260 is the same part from TI.
  **D1:** the footprint was checked against the XL-1615RGBC-RF datasheet (outline, page 8): pin 1 R top-left,
  pin 2 common anode bottom-left, pin 3 G top-right, pin 4 B bottom-right, pads as the recommended pattern.
  In the preview, JLC's pin-1 dot should sit on the top-left pad, next to the silk dot.
- The coil, battery, servo and LED wires are **not** placed: they are through-hole wire pads you solder yourself.

## 2. JLC3DP: the printed parts

Upload the STLs from `hardware/mech/out/`. Quantities are for the pair; in the first step order 1 of each:

| File | Qty | Material | Notes |
|---|---|---|---|
| `base.stl` | 2 | SLA resin, white (standard resin) | Flat 1.2 mm floor over the Qi coil |
| `chassis.stl` | 2 | SLA **8228** | Carries every load. See "Which resin" below |
| `plate_pos.stl` | 2 | SLA **8228** | Smooth surface: the bosses slide in the chassis tunnels |
| `plate_neg.stl` | 2 | SLA **8228** | |
| `guard_a.stl`, `guard_b.stl` | 2 each | SLA **8001** (tougher) | Guards round the battery's ends. Clear any support marks from the inside: nothing sharp may face the battery |
| `cam.stl` | 2 | SLA **8228** | The most loaded part. Has the pocket for the servo horn |
| `cam_gauge.stl` | 1 | same as the cam | Three horn pockets: 1 notch = 0.4 mm narrower, 2 = as in `cam.stl`, 3 = 0.4 mm wider |
| `mold_half_a.stl`, `mold_half_b.stl`, `mold_core.stl` | 1 each | SLA resin, **high detail** | One mold casts both skins. See the silicone warning in section 4 |

(`skin.stl` is the cast part: don't print it.)

- Units are **mm**. All files pass `hardware/mech/check_print.py`: closed surfaces, no sealed hollows, walls ≥ 0.8 mm, and
  room for JLC's ±0.2 mm tolerance in every fit.
- Ask for **no support marks inside the mold cavity or on the core's dome** (order remark): they would show on the skin.
- Expect to sand support marks off the plates' bosses. If a screw is hard to start, clear its hole in the chassis with a
  1.7 mm drill: resin can crack.
- **Which resin:** "tough" resins bend further before they break, but most are *weaker* under a steady load. JLC's data sheets give 8228
  62 MPa and 6.8 % stretch, 8001 48 MPa and 12 % (read through a web search on 2026-12-23: check them when ordering). Calculated with
  those figures, the frame and cam need 8228, and the guards keep their margin in 8001. Numbers in [design.md](design.md), section 4.
  If 8228 isn't offered, take the resin with the highest tensile strength, 60 MPa or more.
- Choose SLA resin, not FDM (layers leak air and show on the skin) and not nylon (porous).

## 3. Hand parts (per pair)

| Qty | Part | Where | Notes |
|---|---|---|---|
| 2 | **TDK WR303050-12F5-ID** Qi receiver coil | **DigiKey** (445-174581-ND) or Mouser. LCSC (C6357742) had none on 2026-12-21; check stock before ordering the boards | Same coil as brim. Lies ferrite side up under the board |
| 3 | **503030 LiPo, 4.20 V, 420 mAh or more, with protection** (cell not settled, see battery.md) | see **[battery.md](battery.md)** | Two units and a spare. **Don't order before the seller has sent the test reports and confirmed a trip current of 3 A or more.** Test each one before it goes in |
| 3 | **Polarised 2-pin plug pair with wires, rated 3 A or more** | Amazon / DigiKey | Mated at most 25 × 8 × 4.5 mm. Covered contacts on the battery's half. Check + and − against the battery |
| 2 | **MG90S micro servo** (metal gears, 180° type, not "continuous rotation") | Amazon | Body 22.8 × 12.2 mm. Cut the mounting tabs and the plug off. Not the SG90: its plastic gears can strip. Keep the two-arm horn and its screw |
| 2 | **2.4 GHz FPC antenna with U.FL, adhesive**, ~100 mm cable | e.g. TE/Linx ANT-2.4-FPC-LH100UF (DigiKey), SparkFun 18086 | 45 × 7 mm fits the tall side column. Clicks onto the module's U.FL |
| 4 | Silicone O-ring **10 mm ID × 1.5 mm** | Amazon / McMaster | Plate return bands, 2 per unit |
| 4 | **M2 × 12 thread-forming screws for plastic**, pan head ≤ 4 mm | Amazon / McMaster | 2 per unit, base into chassis. Shorter ones do not reach |
| 8 | **M2 × 6 thread-forming screws for plastic**, pan head ≤ 4 mm | Amazon / McMaster | 4 per unit, two for each battery guard |
| 4 | O-ring **2 mm ID × 1 mm** | Amazon / McMaster | Under each screw head: seals the air volume |
| — | 5-minute epoxy | | Fixes the horn in the cam |
| — | 1.6 mm PORON foam (brim's sheet), 30 AWG silicone wire, foam tape | | |
| 2 | Qi charging pad (5 W) | Any; brim's works | |

## 4. Skins (the only home process)

Smooth-On **Dragon Skin 10 MEDIUM** (Shore 10A, translucent) + **Silc Pig** pigment (blue and orange) +
**Ease Release 200** + clear acrylic spray. About 25 g of silicone per skin.

1. **Seal the mold first.** Many SLA resins stop platinum silicone from curing. Post-cure the mold parts fully in
   sunlight or UV, spray two coats of clear acrylic, and **test-cure a dab of silicone on the mold** before the real pour.
2. Spray release on the cavity and the core. Bolt or tape the two halves together, cavity up. Try the core dry: its four pins must drop into the halves.
3. Mix 25 g (1A:1B by weight) with a few drops of pigment. Pour it into the cavity until it is about 60 % full.
4. Slowly push the core in. Excess silicone leaves through the 8 vent holes in its lid. Weight it down.
5. Wait 5 h (MEDIUM), then demold and trim the vents. Post-bake at 60 °C for 2 h for full cure (skin-safe).
6. Repeat with the other colour.

## 5. Assembly and first flash (per unit)

1. **Coil:** lay it ferrite side **up** on the base floor (glue dot). Put a 1.6 mm PORON pad over it. Feed its two leads
   up through the **COIL** holes of the board and solder.
2. **First thread every wire through the chassis floor**, before soldering: the battery plug's pigtail, servo (plug cut off), LED and the antenna
   cable go from above down through the large opening beside the tall column (LED wires: the small opening at the front). They cannot be passed through later.
   **Battery plug:** solder the pigtail, **with no battery on it**: red to **BAT +** (the square pad), black to **BAT −** (1.2 mm holes: wire up to 20 AWG). Then measure: the + contact must lead to BAT +, and + and − must not be joined. Plug in the [tested battery](battery.md) only when a step asks for it. Never solder to the battery or near it. Keep the wires under about 5 cm in all. If they must be longer, or the unit restarts when the servo moves, solder a 100 µF / 10 V capacitor across BAT + and BAT − (its + to BAT +). The board needs the battery to run, even when flashing.
3. **Servo:** cut the plug off and solder red / brown / orange to **5V / GND / SIG**.
4. **LED tab:** snap it off at the mouse bites with pliers and file the board edge smooth, so it fits the base pocket. Solder 4 thin wires, about 70 mm long, from **A R G B** on the
   tab to **A R G B** on the board.
5. **Antenna:** click the U.FL onto the module.
6. **Flash** (USB-C). Plug in the battery first, then USB. USB does not charge it: if the battery is low, use a Qi pad first:
   ```
   cd squeeze/firmware
   . ~/esp/esp-idf/export.sh
   ./build.sh parent flash monitor      # the parent's unit
   ./build.sh child flash monitor       # the child's unit
   ```
   The script makes one shared pair secret (`sdkconfig.pair`, keep it), and stops if a build has the wrong role. The first
   log lines name the unit. It stays awake while USB is plugged in.
7. **Horn and cam, on the bench:**
   - Leave USB attached so the servo goes to rest (45°), then unplug USB, then the battery at its plug.
   - Trim the two-arm horn to 10 mm overall. Try it in `cam_gauge.stl`; if only the 1- or 3-notch pocket fits, change
     `HORN_ARM_W` in `squeeze_unit.py` by ∓0.4 mm and reprint the cam.
   - Epoxy the horn into the cam's pocket, keeping epoxy out of the screw hole and the spline. Let it cure.
   - Push the horn onto the shaft so that the cam's **short axis** points front and back (toward the plates), as close as
     the spline teeth allow. Fit the horn screw now: it can't be reached later.
   - Turn the cam a quarter by hand, slowly, so its long axis points front and back.
8. **Mechanics:**
   - Slide the servo, with its cam, into the cradle from the battery side, its cable in the slot of the cradle wall. Fix it with a dot of hot glue.
   - **First build it with the dummy battery** and do the drop test in [battery.md](battery.md). Only then use the real one.
   - **Guard A, before the battery** (the one without a wire channel, on the side of the short column): put it in from the back, lower its
     key into the slot in the floor and drive its two M2 × 6 screws, just tight.
   - **Battery, before the plates:** slide it in from the side of the tall column, on its edge, between the servo and the low post,
     with its wires low and towards that column. Fix it to the servo with **thin** double-sided tape (0.2 mm; foam is too thick): leave the
     tape's liner on until the battery is in place, then pull it out. Never force or bend it.
   - Lay the plug in front of the servo, clear of the cam. Lead the wires through the channel in **guard B**, fit the guard like guard A, and
     check that no wire is pinched and that neither guard presses on the battery.
   - Plug in the battery: the servo returns to rest. Slide the plates' bosses into the tunnels and stretch the two
     10 mm O-rings across the pegs. The plates must sit on the housing, with the cam just free between them.
   - Press the bottom of each plate inwards: its foot must touch the post on the floor, and **the plate must not touch the
     battery** (about 1 mm of light between them). If it does, stop: don't use the unit.
   - Stick the antenna to the outer face of the tall side column and
     the LED tab to the post (LED facing up).
9. **Close:** put a 2 mm O-ring on each M2 × 12 screw. Lower the chassis until it stands on the base rim, and drive the two
   screws from below until the O-rings just flatten. Stretch the skin over until its bead snaps into the base groove.
   Try it first **without RTV**, so the base can still come off for reflashing. If the squeeze signal fades within a
   second (`SQZ_TRACE=y`), add a thin bead of RTV in the groove.

## Order checklist
- [ ] JLCPCB: gerbers + PCBA (BOM, CPL), 4 layers, 1.0 mm, ENIG, Standard PCBA with rails added by JLC, assemble 2. `check_dfm.py --stock` passes. Rotations checked in the preview
- [ ] DigiKey or Mouser: 2 × coil WR303050-12F5-ID (confirm stock first: nothing else fits)
- [ ] JLC3DP: one set of 7 parts + mold set + cam gauge first; the second set after the trial build
- [ ] MG90S servos, antennas, O-rings (10 × 1.5 and 2 × 1 mm), M2 × 12 and M2 × 6 screws, 3 A plug pairs, epoxy
- [ ] Batteries: only after the reports and the 3 A trip are confirmed in writing
- [ ] Drop test with the dummy battery passed, before a real battery goes in
- [ ] Dragon Skin 10 MEDIUM, Silc Pig, Ease Release 200, clear acrylic
