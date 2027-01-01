# squeeze: pass a squeeze across the house

Two soft, glowing pebbles, one for a parent and one for a child. Squeeze yours and the other one squeezes
its holder's hand with the same rhythm and strength, live. Squeeze a pattern; get it squeezed back.
It doesn't judge or score; it just passes squeezes back and forth.

![outside, inside, exploded](docs/img/unit_views.png)

- **Sense:** the whole pebble is a sealed air volume under a soft silicone skin (2 mm over the plates). A squeeze raises the pressure
  0.5–2 kPa, read by a BMP581. Auto-ranging, so a child's squeeze counts as much as an adult's.
- **Squeeze back:** an MG90S servo turns an oval cam that pushes two curved plates 3 mm out into the palm and
  fingers, in proportion to the partner's squeeze.
- **Link:** ESP-NOW between the two units' ESP32-C3 modules: no router, no app, ~5 ms. Turn-taking: whoever squeezes first
  has the floor, and a squeeze back during the partner's still gets through (duplex sensing).
- **Power:** a USB-C socket in the bottom; a small power bank (5 V, 2 A) or a wall adapter
  ([`docs/power.md`](docs/power.md)). No battery inside. Sleeps by itself and wakes on a squeeze or when the partner calls.
- **First prototype:** a pumped-up balloon in a woven cotton cover replaces the silicone skin ([`docs/balloon_skin.md`](docs/balloon_skin.md)).
- **Enclosure:** 76 × 42 × 78 mm, a wide smooth pebble. Cast Dragon Skin 10 skin in each person's colour, glowing from inside. The 3D-printed
  mold is included.

| | |
|---|---|
| [`docs/design.md`](docs/design.md) | Requirements, sensing, mechanism, electronics, radio, behaviour and LED legend, enclosure and casting, build plan, safety, risks |
| [`docs/ordering.md`](docs/ordering.md) | **What to order where** (JLCPCB board + assembly, JLC3DP prints, hand parts), skin casting, assembly and first flash |
| [`docs/power.md`](docs/power.md) | **USB power:** what power bank and cable to buy, currents, protection, and why there is no battery |
| [`docs/schematic.md`](docs/schematic.md) | The board's netlist, part by part (generated from `hardware/tools/parts.py`) |
| [`hardware/fab/`](hardware/fab/) | JLC order files: gerbers zip, `bom_jlc.csv`, `cpl_jlc.csv`, `hand_parts.csv` |
| [`firmware/`](firmware/) | ESP-IDF 5.3.6 (ESP32-C3). Unit tests for everything but `main.c`: `make -C firmware/test` |
| [`hardware/mech/`](hardware/mech/) | CadQuery model, fit check, build check and renders. STEP/STL in `out/` |
| [`docs/virtual-experiments.md`](docs/virtual-experiments.md) | Bring-up and usability rehearsed in simulation before ordering: ten rounds, before and after |
| [`firmware/sim/`](firmware/sim/) | Test bench: the real firmware for both units against simulated hardware and people |

```
# host tests and the two-unit simulation (no hardware)
make -C squeeze/firmware/test
(cd squeeze/firmware/sim && make && python3 experiments.py)
python3 squeeze/hardware/tools/erc.py              # static electrical checks

# firmware: one build per unit (same code, different role/colour/strength)
cd squeeze/firmware
. ~/esp/esp-idf/export.sh                          # ESP-IDF v5.3.6 (verified: all builds, 0 warnings); older has known bugs: docs/errata.md
./build.sh parent flash monitor                    # checks that the build really is the parent's
./build.sh child flash monitor
idf.py -B build-parent monitor                     # command line: type help (docs/console.md)
./build.sh child pattern flash monitor             # pattern mode (sends the whole sequence once you pause)

# main board (KiCad 7: apt install kicad kicad-footprints kicad-symbols)
cp squeeze/hardware/kicad/squeeze.kicad_pcb /tmp/old.kicad_pcb            # the finished tracks are reused
OLD_BOARD=/tmp/old.kicad_pcb python3 squeeze/hardware/tools/gen_pcb.py    # board from parts.py: outline, placement, power, USB, planes
# after moving many parts: gen_pcb.py without OLD_BOARD, then autoroute.py --jar freerouting-1.9.0.jar
python3 squeeze/hardware/tools/widen.py           # widen power tracks where the copper allows, add the 5 V copper areas
python3 squeeze/hardware/tools/drc.py             # must say "unconnected: 0"; if not, route.py draws what is missing
python3 squeeze/hardware/tools/tidy.py            # redraw the tracks neatly (minutes): set TIDY_ONLY to every net but USB, VBUS, CC1, CC2, SERVO_PWM
python3 squeeze/hardware/tools/widen.py           # again, after tidy; check_tracks.py measures the result
python3 squeeze/hardware/tools/stitch.py 4.5      # ground vias
python3 squeeze/hardware/tools/render_pcb.py      # docs/img/pcb_layers.png
python3 squeeze/hardware/tools/drc.py             # DRC summary
python3 squeeze/hardware/tools/jlc_outputs.py     # hardware/fab: gerbers zip, BOM, CPL, hand parts
python3 squeeze/hardware/tools/check_dfm.py --stock   # can JLC make it: limits, order files, live stock
/usr/bin/python3 squeeze/hardware/tools/check_files.py board   # do the order files match the board? "case": the print files
python3 squeeze/hardware/tools/netlist_doc.py     # docs/schematic.md

# enclosure
python3 squeeze/hardware/mech/squeeze_unit.py     # STEP/STL
python3 squeeze/hardware/mech/stand.py            # desk stand for a unit that is plugged in (optional)
python3 squeeze/hardware/mech/fit_and_render.py   # interference check at rest and full swell, renders
python3 squeeze/hardware/mech/check_print.py      # can the STLs be printed: closed, walls, fits (pip install trimesh rtree scipy)
python3 squeeze/hardware/mech/check_board_fit.py  # does the real board (KiCad outline and parts) fit the case
python3 squeeze/hardware/mech/check_build.py      # can it be built: one-piece parts, screws, horn, assembly paths, mold
```

Status: **rev D (USB-C socket on the main board, through the bottom; the light on the board, under a light pipe), not yet built.** An independent review found faults that would have stopped the first units from working; they are
fixed (docs/virtual-experiments.md §6). Order **one mechanical set first**, then the boards: [docs/ordering.md](docs/ordering.md).
The firmware builds with ESP-IDF v5.3.6 and runs on the PC test bench, but has not run on the chip. The first boards need the checks in
design.md §9.
