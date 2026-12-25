# squeeze: what to order, where, and how to put it together

Everything for **one pair** (a parent's unit and a child's unit). Prices are rough (USD, late 2026).

| # | Order | From | Files | ~$ |
|---|---|---|---|---|
| 1 | Main board, assembled (all parts on top) | **JLCPCB** PCB + PCBA | `hardware/fab/squeeze-gerbers.zip`, `bom_jlc.csv`, `cpl_jlc.csv` | 60–90 for 2 assembled (5 bare) |
| 2 | Printed parts for both units + the skin mold | **JLC3DP** | `hardware/mech/out/*.stl` | 40–60 |
| 3 | Parts JLC does not mount (USB-C socket board, servo, antenna, O-rings, screws) | Amazon / DigiKey | `hardware/fab/hand_parts.csv`, list below | 40–60 |
| – | Two 5 V sources and USB cables, a USB power meter | [power.md](power.md) | | 30–90 |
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
   Fit the USB-C socket board in the foot too, and plug your real cable in and out a few times (section 5, step 11).
2. **Then:** the boards, the second set of prints and the remaining hand parts.

---

## 1. JLCPCB: the main board

Upload `hardware/fab/squeeze-gerbers.zip` at jlcpcb.com → *Order now*.

| Setting | Value | Why |
|---|---|---|
| Layers | **4** | Solid ground plane under the module |
| PCB thickness | **1.0 mm** | Height budget inside the base |
| Surface finish | **ENIG** | Flat pads for the LGA sensor, the regulator and the module |
| Via covering | Tented (default) | |
| Min via hole / diameter | 0.2 / 0.45 mm (JLC standard for 4 layers) | 44 of the 104 vias are 0.45/0.2; the rest 0.5/0.25 |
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
- **BOM check:** every line carries its JLC part number. All 23 were in stock on 2026-12-24. The scarcest are the
  fuse (2,440) and the ESP32 module (2,624).
- **Placement preview: check pin 1 of the polarised parts.** KiCad and JLC sometimes disagree by 90/180°.
  `hardware/fab/cpl_jlc.csv` already carries the corrections listed in the community's JLC rotation database:
  U5 and D5 (SOT-23) +270°, U3 (WSON) +270°. The rest have no database entry. **Compare all of them** with
  **[docs/img/pin1_check.png](img/pin1_check.png)** (red ring = pad 1):

  | Part | Pad 1 should be | Board mark |
  |---|---|---|
  | U1 ESP32-C3-MINI-1U | GND, near the bottom-right corner of the module (module rotated 180°, antenna socket up) | silk circle |
  | U3 TLV76733 | top-left (OUT) | silk triangle |
  | U4 BMP581 | right side, lower of the two pads (VDDIO) | silk triangle at the bottom-right corner |
  | U5 TPS22810 | top-right (VIN) | silk triangle |
  | D4 SMF5.0A | the band (cathode) on the left, towards the fuse | silk bar at the left end |
  | D5 BAV99 | top-left of the two pads on the left side | silk triangle |
  | D1 RGB LED | the LED's pin 1 (red cathode) is at top-left, by the silk dot (datasheet-checked) | silk dot |

  Rotate any that are wrong in the preview. JLC's engineers also review it before production.
  D2 and D3 (next to the USB data wires) work either way round, and so does the fuse F1. If C2987697 is out of stock, C48260 is the same part from TI.
  **D4 the wrong way round would short the 5 V input** (the fuse trips): its band must be on the +5V side.
- The USB, servo and LED wires are **not** placed: they are through-hole wire pads you solder yourself.

## 2. JLC3DP: the printed parts

Upload the STLs from `hardware/mech/out/`. Quantities are for the pair; in the first step order 1 of each:

| File | Qty | Material | Notes |
|---|---|---|---|
| `base.stl` | 2 | SLA resin, white (standard resin) | With the hollow foot for the USB-C socket |
| `chassis.stl` | 2 | SLA **8228** | Carries every load. See "Which resin" below |
| `plate_pos.stl` | 2 | SLA **8228** | Smooth surface: the bosses slide in the chassis tunnels |
| `plate_neg.stl` | 2 | SLA **8228** | |
| `bottom.stl` | 2 | SLA **8228** | Closes the foot and carries the USB-C socket board on its bracket |
| `servo_bar.stl` | 2 | SLA **8228** | Closes the servo's cradle |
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
  those figures, the frame and cam need 8228. Numbers in [design.md](design.md), section 4.
  If 8228 isn't offered, take the resin with the highest tensile strength, 60 MPa or more.
- Choose SLA resin, not FDM (layers leak air and show on the skin) and not nylon (porous).

## 3. Hand parts (per pair)

| Qty | Part | Where | Notes |
|---|---|---|---|
| 2 | **Adafruit 4090**, USB Type C Breakout Board, *Downstream Connection* | [adafruit.com/product/4090](https://www.adafruit.com/product/4090), about $3 | Not the plug version, and not another maker's board: the foot is made for this outline and these holes. Buy a spare. Leave the pin header off |
| 2 | **Small power bank**, 5 V 2 A or more, and a **short USB-C cable** | see [power.md](power.md) | |
| 1 | **USB power meter** with maximum hold | Amazon | For the current checks at bring-up |
| 2 | **MG90S micro servo** (metal gears, 180° type, not "continuous rotation") | Amazon | Body 22.8 × 12.2 mm. Cut the mounting tabs and the plug off. Not the SG90: its plastic gears can strip. Keep the two-arm horn and its screw |
| 2 | **2.4 GHz FPC antenna with U.FL, adhesive**, ~100 mm cable | e.g. TE/Linx ANT-2.4-FPC-LH100UF (DigiKey), SparkFun 18086 | 45 × 7 mm fits the tall side column. Clicks onto the module's U.FL |
| 4 | Silicone O-ring **10 mm ID × 1.5 mm** | Amazon / McMaster | Plate return bands, 2 per unit |
| 4 | **M2 × 12 thread-forming screws for plastic**, pan head ≤ 4 mm | Amazon / McMaster | 2 per unit, base into chassis. Shorter ones do not reach |
| 2 | the same, **M2 × 10** | | 1 per unit, the third base screw, at the front |
| 16 | the same, **M2 × 6** | | 8 per unit: 4 for the bottom plate, 2 for the USB-C socket board, 2 for the servo bar |
| 6 | O-ring **2 mm ID × 1 mm** | Amazon / McMaster | Under the heads of the three base screws: seals the air volume |
| — | 5-minute epoxy | | Fixes the horn in the cam |
| — | Silicone wire: **24 AWG** (at most 1.6 mm thick) red and black, **28 AWG** white and green, 30 AWG; thin foam tape, **neutral-cure** RTV silicone | | 24 and 28 AWG for the USB-C socket, 30 AWG for the LED. RTV seals the wires' slot in the base. Not the kind that smells of vinegar: it corrodes copper |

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

1. **USB-C socket board first, on its own.** Solder 80 mm wires into its pads **from the top** (the side with the socket) and trim them to 1 mm underneath: red 24 AWG to
   **VBUS**, black 24 AWG to **GND**, white 28 AWG to **D−**, green 28 AWG to **D+**. Keep the free ends apart, plug it into the power bank and
   measure: red to black must be **+5 V** (4.75–5.25 V). Unplug it.
2. **Wires up through the slot, before soldering the other end.** Feed the four wires from below through the slot in the base's floor. They cannot be passed through
   later. Solder them **from under the main board**: red to **5V**, black to **GND**, white to **D−**, green to **D+**. Trim the ends short.
   Measure: 5V and GND must not be joined.
3. **LED tab:** snap it off at the mouse bites with pliers and file the board edge smooth, so it fits the base. Solder 4 thin wires, about 70 mm long, to **A R G B** on the
   tab.
4. **Thread the chassis, before soldering:** the servo (plug cut off), LED and antenna wires go from above down through the openings in its floor. They
   cannot be passed through later. Then solder the servo's red / brown / orange to **5V / GND / SIG** and the LED wires to **A R G B** on the board, and
   click the antenna's U.FL onto the module. Leave board, base and chassis lying loose side by side.
5. **Flash** through the socket, from a computer:
   ```
   cd squeeze/firmware
   . ~/esp/esp-idf/export.sh
   ./build.sh parent flash monitor      # the parent's unit
   ./build.sh child flash monitor       # the child's unit
   ```
   The script makes one shared pair secret (`sdkconfig.pair`, keep it), and stops if a build has the wrong role. The first
   log lines name the unit, and the self-test runs at once: follow the bring-up list in [design.md](design.md) §9. (If the computer doesn't see the
   unit, swap white and green.) It stays awake while a computer is attached. Later you can flash again through the same socket, with the unit closed.
6. **Horn and cam, on the bench:**
   - Leave the unit plugged in so the servo goes to rest (45°), then unplug it.
   - Trim the two-arm horn to 10 mm overall. Try it in `cam_gauge.stl`; if only the 1- or 3-notch pocket fits, change
     `HORN_ARM_W` in `squeeze_unit.py` by ∓0.4 mm and reprint the cam.
   - Epoxy the horn into the cam's pocket, keeping epoxy out of the screw hole and the spline. Let it cure.
   - Push the horn onto the shaft so that the cam's **short axis** points front and back (toward the plates), as close as
     the spline teeth allow. Fit the horn screw now: it can't be reached later.
   - Turn the cam a quarter by hand, slowly, so its long axis points front and back.
7. **Board into the base** (unplugged): set it on its four ledges with a small dab of neutral-cure silicone on each, and pull the USB wires' slack down into the foot.
   Keep silicone off the parts on the board: it can harm the fuse.
8. **Seal the slot:** fill it with silicone from below, working it in between the wires. Leave it for 24 hours.
9. **Mechanics:**
   - Slide the servo, with its cam, into the cradle from the open side, its cable in the slot of the cradle wall. Screw on the **servo bar** (two M2 × 6).
   - Plug the unit in: the servo returns to rest. Unplug it. Slide the plates' bosses into the tunnels and stretch the two
     10 mm O-rings across the pegs. The plates must sit on the housing, with the cam just free between them.
   - Press the bottom of each plate inwards: its foot must touch the post on the floor.
   - Stick the antenna to the outer face of the tall side column and
     the LED tab to the post (LED facing up).
10. **Close:** put a 2 mm O-ring on the two M2 × 12 and the M2 × 10 screw. Let the socket board hang out of the foot on its wires, out of the way of the screws. Lower the chassis until it stands on the base rim, and drive the three
    screws from below until the O-rings just flatten. Stretch the skin over until its bead snaps into the base groove.
    Try it first **without RTV** in the groove. If the squeeze signal fades within a second (`SQZ_TRACE=y`), air leaks: check the wire slot, then add a thin
    bead of RTV in the groove.
11. **Socket and bottom plate:** set the socket board on the bottom plate, mouth down in the opening, back against the bracket, and fix it with two M2 × 6 screws. Fold the
    wires into the foot, push the plate in and drive its four M2 × 6 screws until they just stop. No wire may be pinched. Plug the cable in and out ten times: the board must not move.
12. **Before anyone plays:** no sharp edges, no warm spots after 10 minutes, the plug pulls out easily, and the rules for the cord in
    [power.md](power.md). Someone qualified should check the design and the first unit.

## Order checklist
- [ ] JLCPCB: gerbers + PCBA (BOM, CPL), 4 layers, 1.0 mm, ENIG, Standard PCBA with rails added by JLC, assemble 2. `check_dfm.py --stock` passes. Rotations checked in the preview
- [ ] Two Adafruit 4090 USB-C socket boards (and a spare), two small power banks (5 V, 2 A or more), two short cables, a USB power meter
- [ ] JLC3DP: one set of 7 parts + mold set + cam gauge first; the second set after the trial build
- [ ] MG90S servos, antennas, O-rings (10 × 1.5 and 2 × 1 mm), M2 × 12, 10 and 6 screws, epoxy, RTV, silicone wire
- [ ] Socket board measured (5 V, right polarity) before it is joined to the main board
- [ ] Dragon Skin 10 MEDIUM, Silc Pig, Ease Release 200, clear acrylic
