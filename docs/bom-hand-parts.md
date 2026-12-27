# BOM: parts JLC does not supply

One list for everything that is not on the JLC assembly BOM (`hardware/fab/bom_jlc.csv`): the hand-fitted parts and
the enclosure consumables. Quantities cover **3 prototype builds** plus spares. The source of truth is
[`hardware/bom_hand_parts.csv`](../hardware/bom_hand_parts.csv) (open it in a spreadsheet, or upload the Digi-Key
rows to Digi-Key's BOM Manager, which matches on the manufacturer part number).

| # | Qty | Part | MPN | Supplier | Supplier # | ~US$ | Where / notes |
|---|---|---|---|---|---|---|---|
| 1 | 3 | LiPo cell 3.7 V 320 mAh (300 mAh min), 25.5 x 36 x 4.3 mm, protection PCM (overcharge, overdischarge, overcurrent, short), 2 wires, ~6 g | 320 mAh 25.5 × 36 × 4.3 mm LiPo | Amazon | [listing](https://a.co/d/00saOwxL) | ~6 | Behind the electrodes, wires to the BATT pads (red to the square pad marked +). Cut off the plug and solder: J1 is pads, not a connector, so plug model and size don't matter, only polarity. Listing confirms 3.7 V, 320/300 mAh, 25.5 x 36 x 4.3 mm, ~6 g, PCM (overcharge, over-discharge, overcurrent, short), UL 1642 / UL 62133-2, UN38.3 (UL file MH20555). Polarity is not standard across sellers: meter the leads before soldering. Check on arrival: <= 4.4 mm thick |
| 2 | 4 | Qi receiver coil 30 x 29.6 x 0.9 mm, 8.23 uH | TDK WR303050-12F5-ID | Digi-Key | [link](https://www.digikey.com/en/products/detail/tdk-corporation/WR303050-12F5-ID/6124579) | 4.5 | Behind the battery, leads to L1. Also Mouser 810-WR303050-12F5-ID |
| 3 | 5 | Piezo bender 20 mm, 6.3 kHz, wire leads | PUI Audio AB2063B-2-LW50 | Digi-Key | [link](https://www.digikey.com/en/products/detail/pui-audio-inc/AB2063B-2-LW50/22535104) | 0.66 | Bonded (cyanoacrylate) inside the plug at PCB (19, 23.5), leads to BZ1 |
| 4 | 0 | **Not needed** since the 100 mm board (no TMP117 tab, no thermal window): thermal gap pad 40 x 40 x 0.5 mm, 16.6 W/m-K | t-Global Technology TG-A1660-40-40-0.5 | Digi-Key | [1168-TG-A1660-40-40-0.5-ND](https://www.digikey.com/en/products/detail/t-global-technology/TG-A1660-40-40-0-5/11617038) | 8 | Cut 10 x 7 mm pieces: TMP117 tab to the thermal window |
| 5 | 1 | Silicone grease, 85 ml | MG Chemicals 8462-85ML | Digi-Key | [473-1232-ND](https://www.digikey.com/en/products/detail/mg-chemicals/8462-85ML/6035523) | 10 | Thin film on the O-ring |
| 6 | 1 | Humidity indicator cards, 3-spot (can of 125) | SCS 3HIC125 | Digi-Key | [SCP667-ND](https://www.digikey.com/product-detail/en/scs/3HIC125/SCP667-ND/1621628) | 20 | Cut one spot, stick it inside the cup as the leak indicator |
| 7 | 1 | O-ring 82 mm ID × 1.5 mm cross-section (85 mm OD), nitrile (NBR), pack of 5 | uxcell | Amazon | [B00DN15NRS](https://www.amazon.com/dp/B00DN15NRS) | 8 | Plug groove. Must be exactly 1.5 mm cross-section: a 2 mm ring doesn't fit. NBR is fine in bath water and with silicone grease |
| 8 | 1 | Screw, flat head, thread-forming for plastic, 18-8 stainless, Torx drive, M2 x 6 mm (pack of 50; 4 per device) | McMaster-Carr 95893A165 | McMaster-Carr | [95893A165](https://www.mcmaster.com/95893A165/) | 13.33 | Side walls into the plug, 4 per device. Fits the existing M2 holes (2.3 mm clearance, 1.6 mm pilot). The tip reaches 1.5 mm past the plug skirt, 0.9 mm clear of the coil: checked in fit_and_render.py |
| 9 | 1 | Quick-recovery urethane foam (PORON-type), 1/16 in, **soft: 3–9 psi** at 25 % compression, small sheet | any (e.g. PORON 4701-30) | McMaster-Carr | [filter by 1/16 in and softness](https://www.mcmaster.com/products/quick-recovery-foam/) | 17 | Cut 30 mm discs: between the shim (item 14) and the plug. Also the battery-swelling buffer |
| 10 | 1 | Suction cups **30 mm**, clear PVC, mushroom head, no hooks (small pack) | any | Amazon | [search](https://www.amazon.com/s?k=30mm+mushroom+head+suction+cups+clear+without+hooks) | 10 | 2 per bracket, for the ordered v1 bracket. **v1 tests without children only: a choking size** (docs/enclosure.md 2.7). The later v2 bracket takes 40 mm |
| 11 | 3 | Qi wireless charging pad, 10 W (brim takes 5 W), USB powered. Needs a 5 V / 2 A USB charger, not included | Anker 313 Wireless Charger (Pad) A2503 | Amazon | [search](https://www.amazon.com/s?k=Anker+313+Wireless+Charger+Pad) | 15 | One per prototype. Any Qi pad works; avoid vertical stands |
| 12 | 1 | 0603 ceramic capacitor assortment incl. C0G 1–10 nF and X7R 10–220 nF | any | Amazon | [search](https://www.amazon.com/s?k=0603+ceramic+capacitor+assortment+C0G) | 12 | Qi tuning spares: C_d = C4 3.3 nF (try 2.7 / 3.9 nF); C_s = 3 × 100 nF + C23 10 nF (swap C23 for 22–47 nF) |
| 13 | 1 | 0402 resistor assortment, 1 % | any | Amazon | [search](https://www.amazon.com/s?k=0402+resistor+assortment+1%25) | 10 | FOD tuning spares: R2 = 196R (try 150–249R) |
| 14 | 1 | Clear PET or polycarbonate sheet, 0.25 mm (0.010 in) thick | any | Amazon | [search](https://www.amazon.com/s?k=0.25mm+clear+PET+sheet) | 8 | Cut 30 mm discs: between the coil and the foam. Flat clear packaging of that thickness works. No metal or metallized film |
| 15 | 1 | Thermal putty or soft gap filler, non-conductive, small tub | any | Amazon | [search](https://www.amazon.com/s?k=thermal+putty+non+conductive) | 10 | Dab between TH1 and the edge of the battery (docs/enclosure.md 2.5) |
| 16 | 1 | Neutral-cure silicone sealant, small tube (says "neutral cure"; not the vinegar-smelling kind) | any | Amazon | [search](https://www.amazon.com/s?k=neutral+cure+silicone+sealant+small+tube) | 8 | Seals the four screw holes of the ordered v1 plug, which open into the case ([enclosure.md 2.5](enclosure.md)) |

**Three suppliers only:** Amazon (items 1, 7, 10–16), Digi-Key (items 2–6) and McMaster-Carr (items 8, 9). Approximate total: **about US$210** plus shipping. Prices are search snapshots: check them in the cart.

**Bundling a charger in production:** a plain 5 W Qi pad is a commodity part. OEM factories quote it per 1,000 units
(Alibaba / Global Sources listings for higher-power Qi2 pads sit around US$4.6–5.8 at 100–1,000 MOQ, so a basic 5 W pad
should land lower; get quotes, with FCC/CE/RoHS and Qi certification). A branded "brim nest" sized to the coil ring
makes alignment foolproof. Phones with Samsung Wireless PowerShare (Galaxy S10 and later S series, Z Fold / Z Flip) or
Google Pixel Battery Share (Pixel 5 to 9 series) can also charge brim back-to-back.

## Before ordering
- **Battery:** marketplace cells vary. On arrival check thickness (≤ 4.4 mm), that a protection board sits under the tape, and polarity (red to the square pad marked "+" under BATT). Cut the connector off and solder the wires to J1, so the listing's connector model, size and polarity warnings don't apply, as long as red goes to pin 1. The case is sized for 25.5 × 36 × 4.3 mm, with room for +10 % swelling (see enclosure.md).
- **Screws:** McMaster 95893A165 (M2 x 6 mm, 18-8, Torx, thread-forming for plastic, pack of 50). They fit the case's existing M2 holes.
- **O-ring:** nitrile (NBR) in the exact 82 mm ID × 1.5 mm size (85 mm OD; 80 mm also works, at ~7 % stretch). Check the cross-section in the listing: a 2 mm ring will not fit the groove. EPDM would be ideal but isn't sold in this size by these three suppliers; NBR is fine at bath temperatures. FKM (Tameson S26DT-X5) is the upgrade if you ever order elsewhere.
- **Foam:** 1/16" and soft. The old pick, 86375K132, is 18 psi: at the installed 22 % squeeze it would push with roughly 80–90 N on a 1.5 mm plastic wall and on the battery. A 3–5 psi foam pushes with about 15–25 N. Confirm the thickness and psi on the product page.
- **Shim:** the coil is 0.94 mm thick, but the case leaves 1.2 mm for it. Without the 0.25 mm disc the foam is squeezed only about 6 % and barely presses the board on the front wall.
- **Suction cups:** 30 mm for v1. Check the head (8–12 mm wide, ≤ 3.5 mm thick) and neck (≤ 6 mm) before buying: listings rarely give them. Keep them out of children's reach, and hold the bracket when lifting brim out. Buy 40 mm cups only with the v2 bracket.

Not in this list: the PCB and its SMD parts (JLC PCBA), the enclosure prints (`hardware/mech/out/`, JLC3DP), and a USB-C cable for the first flash.

**Bring-up cable (not a part to buy):** any USB data cable from the drawer, far end cut off; GND/D+/D− soldered to TP2/TP5/TP6, red +5 V taped off. See docs/bring-up.md §0.
