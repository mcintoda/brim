# squeeze virtual test bench

The real firmware (`../main/*.c`, unmodified) is compiled **twice**, once as the parent's build and once as the
child's (`sdkconfig.in.h`). Each build is linked against stand-ins for every ESP-IDF call it makes (`shim/`, `shim.c`),
and the two copies run together in one simulated world (`world.c`). Results and findings:
[docs/virtual-experiments.md](../../docs/virtual-experiments.md).

```
make                    # ./sim         (the working tree's firmware)
make before             # ./sim_before  (the firmware in git HEAD, for before/after; only versions for the same board revision)
make SIM=sim_pat TAG=pat MODE=PATTERN   # ./sim_pat (pattern mode); experiments.py --sim sim_pat --window 8
./sim scenarios/game_from_sleep.txt out/game      # -> out/game.events.csv, out/game.log
python3 experiments.py --tag after                # all bring-up and usability runs, summary on stdout
make asan && python3 fuzz.py --runs 60            # random abuse with memory-error checks
                                                      # --check with experiments.py: PASS or FAIL for each requirement
python3 plot_timeline.py child_wakes 128.5 145 ../../docs/img/sim_child_wakes.png
```

## How it works
- **Two copies of one firmware.** `ld -r` joins each build into one object. `objcopy` then prefixes every symbol
  (`uA_`, `uB_`) except the ones it imports, so both copies, statics included, link into one program.
- **Time.** Each unit runs in its own thread, but a lockstep scheduler lets only one run at a time, and only between
  blocking calls (`vTaskDelay`, queue waits, sleep). A seed makes a run repeatable. `esp_timer` restarts at 0 after a
  deep-sleep reboot (`longjmp` back to `app_main`).
- **BMP581:** a register model. ID 0x50; forced and normal modes with the datasheet's conversion times; pressure in
  1/64 Pa; it logs an error if the firmware changes mode without going through standby.
- **ADC, GPIO, PWM.** The 5 V input, as the ADC sees it. The servo angle is decoded
  from the real LEDC duty (500–2400 µs). The LEDs are read from the inverted PWM (common anode) and classified as a
  colour and a level.
- **Servo, cam, plates.** The servo follows at 600°/s when its 5 V is enabled, and returns to rest when unpowered.
  Plate lift comes from the oval cam (8 × 5 mm).
- **Hand and air:**
  - a squeeze adds 72 Pa per newton (rev B: 47.8 cm³ of air; rev A had 43 and 80 Pa);
  - plates pushing into a held hand add 225 Pa/mm, or 18 Pa/mm in free air;
  - the holder feels the plates at 4 N/mm, and a squeeze counts as felt above 1 N;
  - a held unit's air warms towards +5 °C (300 s time constant), adding +0.34 kPa/°C;
  - 2 Pa of sensor noise.
  - a steady grip (`A grip 4`: picked up, N) plus hand tremor (`A tremor 0.5`: an Ornstein-Uhlenbeck wobble, N rms).
- **Supply sag:** 0.35 Ω (source, cable, contacts, fuse) times the current, seen by the ADC through its 50 ms filter. If the 3.3 V rail
  falls too far, the chip restarts.
- **Overload:** above 26 N per plate the servo stalls (500 mA at 5 V) and the event log gets `overload_start` / `overload_end`.
- **Current monitor** (INA232): the servo's current averaged over 18 ms, with a 0.9 A surge whenever the servo has 12° or more to go. `B at 8 jam 1`: the mechanism is stuck.
- **Leak** (`A leak 0.5`): the pressure decays with that time constant, s.
- **Time the calls take:** I2C transfers at the real clock, ADC reads, radio sends, log lines, and 1 ms of calculation per turn of the main loop (the last three are
  estimates). Late or rushed turns get a `loop_gap` event, and each unit a `loops` summary.
- **Sensor wires** (`B at 12 bus 1`): 1 = shorted until `bus 0`: a transfer times out, and each later one blocks for 50 ms, as in ESP-IDF v5.3.6. 2 = a chip holds the data wire until it gets extra clocks.
- **Freeze** (`B at 12 freeze 1`): the program stops while pins and PWM carry on. The watchdog counts while the chip is awake; when it runs out the chip restarts with its variables cleared (`RTC_NOINIT_ATTR` kept).
- **Flash:** saved settings and the crash record survive every restart. Saving takes 50 ms, clearing the record 0.5 s (estimates).
- **Radio:** ESP-NOW broadcast, delivered in ~2 ms only if the receiver's radio is on, on the same channel, in range, and
  not lost (`loss`).
- **Current at 5 V, by state:**
  - light sleep 130 µA plus the board's own share, plus ~1.2 ms at 20 mA per wake;
  - CPU 20 mA, radio receiving 65 mA;
  - LED up to 6 mA per channel;
  - servo 8 / 180 / +40 mA per mm (idle / moving / pushing a hand).
- **People** (`A parent t force rounds`, `B child force`): the parent sends 3 kinds of pattern and waits for the reply.
  The child copies what it felt, with ±20 % timing. Both can hold the unit with a grip and a tremor while they play (U12).

## Scenario files
```
duration 230            # s
seed 1
loss 0.02               # radio frame loss
out_of_range 20 60      # s
A start 0               # power on (A = parent's build, B = child's)
A host 1 | A leak 0.5 | A sensor 0 | A supply 4.4 | A held 155 1e9      # host: a computer on the data wires; supply: V
A uptime_days 30 | A cable_ohm 1.2    # switched on 30 days ago | a thin cable: the servo's start can restart the chip
A at 20 sensor 0        # a change at a given time: sensor, ina (current monitor), jam, freeze, bus, host, supply, grip
B type 12 servo 80      # typed on the computer at B (needs host 1): the rest of the line and Enter; answers appear in the .log with ">"
junk 40                 # damaged and fake radio frames per second (until: junk_until 60, loss_until 60)
A grip 4 | A tremor 0.5   # while held: a steady grip and a tremor, N
B squeeze 130.0 0.3 8   # t, duration s, force N
A parent 130 20 3       # start t, force N, rounds
B child 8               # copies what it feels, at 8 N
```

## Limits
These are stand-ins and models, not the chip: see [virtual-experiments.md](../../docs/virtual-experiments.md),
section 3.
