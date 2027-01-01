# squeeze: what to order, where, and how to put it together

> **The first prototype uses a pumped-up balloon, not a silicone skin: [balloon_skin.md](balloon_skin.md).** For now, leave out the three mold files
> (section 2), row 4 of the table below and all of section 4. Everything else stays the same.

Everything for **one pair** (a parent's unit and a child's unit). Prices are rough (USD, late 2026).

| # | Order | From | Files | ~$ |
|---|---|---|---|---|
| 1 | Main board, assembled (parts on both sides) | **JLCPCB** PCB + PCBA | `hardware/fab/squeeze-gerbers.zip`, `bom_jlc.csv`, `cpl_jlc.csv` | 60–90 for 2 assembled (5 bare), more for the second side: see the quote |
| 2 | Printed parts for both units | **JLC3DP** | `hardware/mech/out/*.stl` | 40–60 |
| 3 | Parts JLC does not mount (servo, O-rings, screws) | Amazon | `hardware/fab/hand_parts.csv`, list below | 30–50 |
| – | Two 5 V sources and USB cables, a USB power meter | [power.md](power.md) | | 30–90 |
| 4 | Silicone for the skins | Smooth-On dealer / Amazon | the mold from #2 | 70–80 |

The skin is the one part JLC can't make. JLC3DP prints, but it doesn't cast silicone, and its flexible
print material (TPU, about Shore 88A) is far too stiff to squeeze. You cast the two skins at home in the
printed mold, in about 30 minutes of work plus curing (section 4). If you'd rather not, a vacuum-casting service
(for example PCBWay's) can make them from `out/skin.step`; ask for the softest silicone they offer (about Shore 10–20A).
The text to send is in [skin_quote.md](skin_quote.md). Then leave the three mold files and the casting supplies out of your orders.

## Order in two steps

The mechanics have never been built, so prove them on **one unit** before paying for the rest:

1. **First:** one set of printed parts with `cam_gauge.stl` (section 2), one servo, O-rings, screws and the
   balloon skin's parts. Fit the horn, pump up a balloon skin, assemble it without electronics and turn the servo with a cheap servo tester.
   Check that it closes, the plates move freely, and a push against your hand feels right.
   Buy one or two loose USB-C sockets too (LCSC **C7424785**, about $1.50): scrape the ribs of the base's pocket until a socket slides in firmly with its rubber ring on,
   and check that your real cable goes in all the way.
2. **Then:** the boards, the second set of prints and the remaining hand parts.

---

## 1. JLCPCB: the main board

Upload `hardware/fab/squeeze-gerbers.zip` at jlcpcb.com → *Order now*.

| Setting | Value | Why |
|---|---|---|
| Layers | **4** | Solid ground plane under the module |
| PCB thickness | **1.6 mm** | Stiff enough for a plug pushed into the socket. The case is made for it |
| Surface finish | **ENIG** | Flat pads for the LGA sensor, the regulator and the module |
| Via covering | Tented (default) | |
| Min via hole / diameter | 0.2 / 0.45 mm (JLC standard for 4 layers) | Two sizes: 0.45/0.2 and 0.5/0.25 |
| Quantity | 5 (minimum) | Assemble 2, or 3 to keep a spare |
| Everything else | default | |

`hardware/tools/check_dfm.py` measures the board against JLC's published limits (tracks, holes, pads, mask, edge, order
files): all pass. Run it with `--stock` just before ordering: it asks JLC for the live stock of every line in the BOM.

**PCB Assembly** (switch it on in the same order):
- Choose **Standard PCBA**, not Economic: Economic assembles one side only.
- The board is 43 × 30 mm and Standard assembly needs at least 70 × 70 mm, so ask for **edge rails and fiducials added by
  JLCPCB**, or let JLC panelize it. Remark for the order: "Please add rails."
- Assemble **both sides**, quantity 2 (or 3). Six parts are on the bottom: the USB-C socket J1, the fuse F1, R12, R13, D2 and D3. Tooling holes: added by JLC.
- Upload `bom_jlc.csv` and `cpl_jlc.csv`.
- **BOM check:** every line carries its JLC part number. All 28 were in stock on 2026-12-27. The scarcest are the
  USB-C socket (958) and the fuse (2,330).
- **Placement preview: check pin 1 of the polarized parts.** KiCad and JLC sometimes disagree by 90/180°.
  `hardware/fab/cpl_jlc.csv` already carries the corrections listed in the community's JLC rotation database:
  U5, U6 and D5 (SOT-23) +270°. U3 (WSON) has +270° too, taken from similar packages: the database doesn't list it. The rest have no entry.
  **Look hardest at U1:** related modules are turned 90° in that database, so it may well
  look wrong in the preview until you turn it. **Compare all of them** with
  **[docs/img/pin1_check.png](img/pin1_check.png)** (red ring = pad 1):

  | Part | Pad 1 should be | Board mark |
  |---|---|---|
  | U1 ESP32-C3-MINI-1 | GND, on the left side, just below the antenna. The antenna end points to the back edge, the one without copper | silk circle |
  | U3 TLV76733 | top-left (OUT) | silk triangle |
  | U4 BMP581 | right side, lower of the two pads (VDDIO) | silk triangle at the bottom-right corner |
  | U5 TPS22810 | top-right (VIN) | silk triangle |
  | U6 INA232 | top row, right end (IN+), nearest the servo pads | silk triangle |
  | D4 SMF5.0A | the band (cathode) on the left | silk bar at the left end |
  | D6 SMF5.0A | the band (cathode) towards the straight front edge | silk bar at that end |
  | D5 BAV99 | left one of the two pads nearest the straight front edge | silk triangle |
  | D1 RGB LED | the LED's pin 1 (red cathode) is at top-left, by the silk dot (datasheet-checked) | silk dot |

  Rotate any that are wrong in the preview. JLC's engineers also review it before production.
  On the bottom side, check only that every part **sits on its pads** in the preview: J1, D2, D3, F1, R12 and R13 all work either way round (J1 must lie along the board's short side). If C2987697 is out of stock, C48260 is the same part from TI.
  **D4 the wrong way round would short the 5 V input** (the fuse trips): its band must be on the +5V side. **D6 the wrong way round** would short the servo's supply.
- The servo's wires are **not** placed: they are through-hole wire pads you solder yourself. The light is already on the board.

## 2. JLC3DP: the printed parts

Upload the STLs from `hardware/mech/out/`. Quantities are for the pair; in the first step order 1 of each:

> **Don't order these yet.** The case is drawn for a servo height **estimated from photos** (29.9 mm from its bottom to the top of
> the raised part, about ±1 mm) and for an arm that nobody has measured. Measure the servo and its arm with calipers first, put the numbers in `SERVO` and
> `HORN_...` in `hardware/mech/squeeze_unit.py`, and run it and the checks again. A servo up to about 1 mm shorter can be raised
> with a flat shim under it; one more than about 0.4 mm taller doesn't fit.
> The taller chassis is estimated slightly below the strength target of 2 in two of three tests (side push 1.92, the harder grip 1.96,
> hard grip 2.1): make its columns a little stronger when the real numbers are in.

| File | Qty | Material | Notes |
|---|---|---|---|
| `base.stl` | 2 | SLA resin, white (standard resin) | Solid floor with the pocket for the USB-C socket |
| `chassis.stl` | 2 | SLA **8228** | Carries every load. See "Which resin" below |
| `plate_pos.stl` | 2 | SLA **8228** | Smooth surface: the bosses slide in the chassis tunnels |
| `plate_neg.stl` | 2 | SLA **8228** | |
| `servo_bar.stl` | 2 | SLA **8228** | Closes the servo's cradle. Walls are 1 mm or more, so MJF nylon (PA12) works too |
| `cam.stl` | 2 | SLA **8228** | The most loaded part. Has the pocket for the servo horn |
| `cam.stl`, again | 1, with the first set | **MJF nylon PA12** | A spare to compare with the resin cam: estimated about 2.5 times stronger if the servo stalls. Resin is estimated to hold 2.3 times the 6 V stall torque in the datasheet (2.2 kgf·cm). Keep the one that fits the horn and turns more freely; if it is the nylon one, order one more for the second unit. A separate line in the order, about $1 |
| `cam_gauge.stl` | 1 | same as the cam | Three horn pockets: 1 notch = 0.4 mm narrower, 2 = as in `cam.stl`, 3 = 0.4 mm wider |
| `mold_half_a.stl`, `mold_half_b.stl`, `mold_core.stl` | 1 each | SLA resin, **high detail** | One mold casts both skins. See the silicone warning in section 4 |
| `stand.stl` | 2, optional | PLA or PETG on a home printer, or any resin | Holds a unit upright while plugged in. Print it standing as it is, without supports. Stick four small rubber feet under it |

(`skin.stl` is the cast part: don't print it.)

- Units are **mm**. All files pass `hardware/mech/check_print.py`: closed surfaces, no sealed hollows, walls ≥ 0.8 mm, and
  0.2 mm or more of play in the moving fits. Tighter on purpose, so they may need a file or fine sandpaper: the USB socket's pocket (scraped to fit) and the mold's pins and keys (0.13 mm).
- **JLC may ask about thin walls.** Its minimum is 0.8 mm, but its general advice is 2 mm or more. Here the base's rim behind the skin's groove is 1.0 mm all the way round,
  and small spots of the chassis are 0.8 mm. Accept the warning if it says "thin wall"; stop and ask if it says a part cannot be printed.
- **Keep the resin parts cool:** 8228 starts to soften at about 56 °C (JLC's data sheet). Never leave a unit in a hot car, and never put resin parts in the oven with the skins.
- Ask for **no support marks inside the mold cavity or on the core's dome** (order remark): they would show on the skin.
- **Print direction** (order remark): "chassis upright, plates standing on their long edge". The strength figures assume this: lying the other way, the chassis came out
  at 1.3 instead of about 2 in the hard-grip calculation.
- Expect to sand support marks off the plates' bosses. If a screw is hard to start, clear its hole in the chassis with a
  1.7 mm drill: resin can crack.
- **Which resin:** "tough" resins bend further before they break, but most are *weaker* under a steady load. JLC's data sheets give 8228
  62 MPa and 6.8 % stretch, 8001 48 MPa and 12 % (read through a web search on 2026-12-23: check them when ordering). Calculated with
  those figures, the frame and cam need 8228. Numbers in [design.md](design.md), section 4.
  If 8228 isn't offered, take the resin with the highest tensile strength, 60 MPa or more.
- Choose SLA resin, not FDM (layers leak air and show on the skin) and not nylon for the base or chassis (porous). The cam and servo bar hold no air, so nylon is fine there.

## 3. Hand parts (per pair)

**Makers, part numbers and buy links for everything: [buy_list.md](buy_list.md).**

| Qty | Part | Where | Notes |
|---|---|---|---|
| 2 | **Small power bank**, 5 V 2 A or more, and a **short USB-C cable** | see [power.md](power.md) | |
| 1 | **USB power meter** with maximum hold | Amazon | For the current checks at bring-up |
| 2 | **MG90S micro servo** (metal gears, 180° type, not "continuous rotation") | Amazon, DiGiYes 2-pack ([buy_list.md](buy_list.md)) | Body 22.8 × 12.2 mm: measure it before ordering the printed parts. Cut the mounting tabs and the plug off. Not the SG90: its plastic gears can strip. Keep the two-arm horn and its screw |
| 4 | Silicone O-ring **10 mm ID × 1.5 mm** | Amazon / McMaster | Plate return bands, 2 per unit |
| 4 | **M2 × 12 thread-forming screws for plastic**, pan head ≤ 4 mm | Amazon / McMaster | 2 per unit, base into chassis. Shorter ones do not reach. An "M2 self-tapping, pan head" kit with 6, 10 and 12 mm covers all three lengths. Not machine screws, not M2.6 |
| 2 | the same, **M2 × 10** | | 1 per unit, the third base screw, at the front |
| 4 | the same, **M2 × 6** | | 2 per unit, for the servo bar |
| 6 | O-ring **2 mm ID × 1 mm** | Amazon / McMaster | Under the heads of the three base screws: seals the air volume |
| — | 5-minute epoxy | | Fixes the horn in the cam |
| 2 | Loose USB-C socket **HRO TYPE-C-31-E-17** | LCSC C7424785 | Only to fit the base's pocket before the boards arrive |
| 2 pieces, 56.7 mm | **Clear acrylic rod, 3 mm** | [buy_list.md](buy_list.md) | The light pipe: it carries the light from the board to the top. One 300 mm rod is enough. 1/8 in (3.2 mm) rod only fits if the printed holes come out true |
| — | **Neutral-cure** RTV silicone | | For the skin's groove, if it leaks. Not the kind that smells of vinegar: it corrodes copper |

## 4. Cast silicone skins (later: not needed for the balloon version)

Smooth-On **Dragon Skin 10 MEDIUM** (Shore 10A, translucent) + **Silc Pig** pigment (blue and orange) +
**Ease Release 200** + clear acrylic spray. About 65 g of silicone per skin.

1. **Seal the mold first.** Many SLA resins stop platinum silicone from curing. Post-cure the mold parts fully in
   sunlight or UV, spray two coats of clear acrylic, and **test-cure a dab of silicone on the mold** before the real pour.
2. Spray release on the cavity and the core. Bolt or tape the two halves together, cavity up. Try the core dry: its four pins must drop into the halves.
3. Mix 65 g (1A:1B by weight) with a few drops of pigment. Pour it into the cavity until it is about half full.
4. Slowly push the core in. Excess silicone leaves through the 8 vent holes in its lid. Weight it down.
5. Wait 5 h (MEDIUM), then demold and trim the vents. Post-bake at 60 °C for 2 h for full cure (skin-safe).
6. Repeat with the other color.

## 5. Assembly and first flash (per unit)

1. **Check the board.** Look at the socket's solder joints. Measure between **TP6 (5 V)** and **TP3 (GND)**: they must not be joined. Plug the board into the power bank:
   4.75–5.25 V there, and 3.3 V at **TP5**. Nothing may get warm. Unplug it.
2. **Fit the base's pocket.** With a loose socket (or carefully with the board), scrape the six ribs a little at a time until the socket slides in **firmly**. Loose is worse than
   tight: the ribs are what protects the solder joints from a knock on the plug. A plug must go through the opening freely; file the opening if not.
3. **Light pipe:** cut the 3 mm acrylic rod to 56.7 mm. Sand both ends flat (400, then 1000 grit). Polish the **bottom** end until it is clear (plastic polish or toothpaste). Leave the **top** end frosted, so it glows instead of throwing a spot.
   Keep the sides clean and unscratched, with no paint or glue on them.
4. **Thread the chassis, before soldering:** the servo's wires (plug cut off) go from above down through the opening in its floor.
   They cannot be passed through later. Then solder the servo's red / brown (or dark gray) / orange to **5V / GND / SIG**, trim the ends below the board to 1 mm. Cut the wires so that about 40 mm of slack is left with the parts side by side. Leave board, base and chassis lying loose side by side.
5. **Flash** through the socket, from a computer:
   ```
   cd squeeze/firmware
   . ~/esp/esp-idf/export.sh
   ./build.sh parent flash monitor      # the parent's unit
   ./build.sh child flash monitor       # the child's unit
   ```
   The script makes one shared pair secret (`sdkconfig.pair`, keep it), and stops if a build has the wrong role. The first
   log lines name the unit, and the self-test runs at once: follow the bring-up list in [design.md](design.md) §9. It stays awake while a computer is attached. Later you can flash again through the same socket, with the unit closed.
6. **Horn and cam, on the bench:**
   - Leave the unit plugged in so the servo goes to rest (45°), then unplug it.
   - Trim the two-arm horn to 10 mm overall. Try it in `cam_gauge.stl`; if only the 1- or 3-notch pocket fits, change
     `HORN_ARM_W` in `squeeze_unit.py` by ∓0.4 mm and reprint the cam.
   - Epoxy the horn into the cam's pocket, keeping epoxy out of the screw hole and the spline. Let it cure.
   - Push the horn onto the shaft so that the cam's **short axis** points front and back (toward the plates), as close as
     the spline teeth allow. Fit the horn screw now: it can't be reached later.
   - Turn the cam a quarter by hand, slowly, so its long axis points front and back.
7. **Board into the base** (unplugged): push it down evenly, with a thumb either side of the socket, until it lies on its four ledges and the rubber ring is in the pocket. No silicone
   here: it can harm the fuse beside the socket.
8. **Try the plug:** hold the board down and plug the cable in and out ten times. It must click in fully, and the socket must not rock.
9. **Mechanics:**
   - Slide the servo, with its cam, into the cradle from the open side, its cable in the slot of the cradle wall. Screw on the **servo bar** (two M2 × 6).
   - Plug the unit in: the servo returns to rest. Unplug it. Slide the plates' bosses into the tunnels and stretch the two
     10 mm O-rings across the pegs. The plates must sit on the housing, with the cam just free between them.
   - Press the bottom of each plate inwards: its foot must touch the post on the floor.
   - Fold the servo wires' slack flat against the column beside the servo and hold it with a small cable tie or tape, **away from the cam, the plates and the light pipe's hole** in the floor.
10. **Close:** put a 2 mm O-ring on the two M2 × 12 and the M2 × 10 screw. Lower the chassis until it stands on the base rim: its three pins end just above the board. If it
    rocks on the pins instead, shorten them a little. Drive the three screws from below until the O-rings just flatten.
    **Drop the light pipe in from the top**, polished end first, through the guide beside the cam housing until it rests on the ring: that is 0.7 mm above the light on the board. Blow out any dust first. Fix it with one small dab of epoxy at the top of the guide. Plug in and check that its tip glows in every color. Fit the balloon skin and pump it up ([balloon_skin.md](balloon_skin.md)), or stretch the
    silicone skin over until its bead snaps into the base groove.
    Try it first **without RTV** in the groove. If the squeeze signal fades within a second (type `trace on`: [console.md](console.md)), air leaks. Cover the USB-C opening with tape, then the three
    screw holes, and see when it stops. For the groove, add a thin bead of RTV. For the opening, add a thin ring of RTV in the pocket, round the socket's front only.
11. **Before anyone plays:** no sharp edges, no warm spots after 10 minutes, the plug pulls out easily, and the rules for the cord in
    [power.md](power.md). Someone qualified should check the design and the first unit.

## Order checklist
- [ ] JLCPCB: gerbers + PCBA (BOM, CPL), 4 layers, 1.6 mm, ENIG, Standard PCBA on both sides with rails added by JLC, assemble 2. `check_dfm.py --stock` passes. Rotations checked in the preview
- [ ] Two loose USB-C sockets for fitting (LCSC C7424785), two small power banks (5 V, 2 A or more), two short cables, a USB power meter
- [ ] JLC3DP: one set of 6 parts + cam gauge + one extra cam in MJF nylon (PA12) first (no mold files for the balloon version); the second set after the trial build
- [x] MG90S servos: DiGiYes 2-pack, 180°, ordered December 2026
- [ ] Servo measured (body, height, horn) and it matches the case, **before the printed parts are ordered**
- [ ] O-rings (10 × 1.5 and 2 × 1 mm), M2 × 12, 10 and 6 screws, epoxy, RTV, 3 mm clear acrylic rod
- [ ] Base's pocket fitted to a loose socket, cable goes in fully
- [ ] Balloon skin: balloons, woven cotton bags, 38 × 1.5 mm O-rings, 60 ml syringe, soft open-cell foam ([buy_list.md](buy_list.md))
