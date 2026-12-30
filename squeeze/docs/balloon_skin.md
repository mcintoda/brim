# squeeze: the balloon skin (first prototype)

The first unit uses a **pumped-up balloon inside a woven cotton cover** in place of the cast silicone skin. The printed parts, the board and
the firmware stay the same. Nothing here has been built yet: the numbers are hand estimates (`hardware/tools/balloon_check.py`).

It works like a football: the balloon holds the air, the cover holds the shape.

![balloon version](img/balloon_version.png)

## What to buy (per unit)

| Item | Size that matters |
|---|---|
| Clear latex balloon | Laid flat: **45–62 mm wide**, at least 90 mm long without the neck. Wider ones wrinkle and leak at the ring |
| Small **woven** cotton drawstring bag, 3 × 4 in | Taken in with a seam to **74 mm wide** laid flat (148 mm around). **Not stretchy**. With the plates fully out it must still slide: tighter, and the plates push against the cloth, not the hand. Looser feels squeezes less, so try it before you sew the final seam |
| O-ring, 38 mm inside × 1.5 mm | Fits the groove already in the base |
| 60 ml syringe, catheter (cone) tip, no needle | The pump |
| Soft open-cell foam sheet, 1/16 in (1/8 in is too thick under the cover) | Padding over the plates and any edges, not over the light |
| Small rubber band | Closes the neck |

Links are in [buy_list.md](buy_list.md).

## Why the cover must not stretch

If the wall can bulge, a squeeze blows it up a little and the pressure hardly rises. The firmware counts a squeeze from 150 Pa.

| Cover over the balloon | Rise from a medium squeeze (estimate) |
|---|---|
| None | 33 Pa: not noticed |
| Stretchy sock | 70 Pa: not noticed |
| Woven cotton | 400–700 Pa |

A hand round the unit supports the wall too, so real numbers should be higher. Measure them.

## Put it on

**Static:** fit the balloon with the unit **unplugged** and the base already closed, so no hand or balloon touches the bare board. Touch bare grounded metal first (a tap, a computer case).
In dry winter air, a wipe of the cloth with diluted fabric softener, left to dry, keeps the charge down. Don't put it on the latex.

1. Finish steps 1–9 of [ordering.md](ordering.md) section 5, close the base with its three screws and fit the light pipe (step 10). File every sharp edge of the chassis, the base's rim and the light pipe's tip.
2. Lay the foam over both plates and round the top's edges. **Leave the tip of the light pipe, beside the middle of the top, uncovered.** Hold it with a little tape on the sides, not on the plates' edges: the plates must move freely.
3. Cut the balloon straight across its **closed end**, opposite the neck. Pull that wide opening down over the chassis, so the **neck is on top**.
   Pull it past the groove in the base, without wrinkles.
4. Snip a 5 mm hole in the middle of the bag's bottom seam and take out the drawstring. Pull the bag over the balloon, upside down, with the neck
   through the hole and the open end past the groove.
5. Roll the O-ring over both until it drops into the groove. Trim the cloth and the latex 5 mm below it.

## Pump it

1. Push the syringe's tip into the neck and pinch the neck round it.
2. Push air in slowly: about **15–20 ml**, until the unit feels like a ripe peach. It should give easily when you hold it. Too hard, and the plates never reach the hand.
3. Pinch the neck, pull the syringe out, twist the neck, fold it over and close it with the rubber band.
4. Tuck the neck under the cloth, to one side, so it doesn't cover the light.

To let air out or add some, undo the rubber band. The estimated loss through the latex is about 0.4 ml a day, so expect to top it up every week or two. If it goes soft within an hour, there is a leak.

**Stay at about 1–3 kPa (0.15–0.4 psi).** With a computer attached and `SQZ_TRACE=y`, the console shows the pressure: compare it before and after pumping.
Never use a bicycle pump, a compressor or a gas canister.

## Bring back the pebble shape (optional)

Without the thick silicone sides the body is a slimmer oval on a wide base. Put a piece of soft foam (a makeup sponge cut in half) on each **narrow** side,
outside the cotton cover, and pull a toddler sock or another soft sleeve over everything. Choose a **thin, white or pale** one: a dark or colored sock dims the light and changes its colors. This outer layer may stretch: the cotton underneath does the work.
Try the squeeze and the push without it first.

## Try it

- [ ] Held but not squeezed: calm, no false squeezes.
- [ ] A light squeeze shows more than 150 Pa on the console, a firm one more than 800 Pa. If not: take the cover in, or pump a little more.
- [ ] The push is easy to feel in the hand. If not: let out some air, or use thinner foam.
- [ ] After an hour the pressure is nearly the same. If not, find the leak as in step 10 of [ordering.md](ordering.md) section 5.

## Care

- **Not for anyone with a latex allergy.**
- Pieces of a torn balloon are a choking hazard. Keep the cover on, look the unit over before play, and throw a torn balloon away at once.
- Foam and cotton burn more easily than silicone. Unplug the unit when nobody is using it, and stop if it gets warm.
- Latex ages. Change the balloon when it looks cloudy, sticky or cracked.

The cast silicone skin is still in the design for later: [skin_quote.md](skin_quote.md) to have it made, section 4 of [ordering.md](ordering.md) to cast it.
