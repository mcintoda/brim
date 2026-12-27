# Command line, saved settings, crash record, debugger

Everything here works over the unit's own USB-C socket, with a data cable to a computer. Without a computer the unit ignores all of it.
**Tested on the simulated units only, not on a real board yet.**

```
cd squeeze/firmware && . ~/esp/esp-idf/export.sh
idf.py -B build-parent monitor        # build-child for the other one. Ctrl-] leaves
```
Any serial terminal works too. Type `help` and Enter.

| Command | What it does |
|---|---|
| `status` | Supply, pressure, servo angle and current, partner and signal strength, restarts, late turns of the main loop |
| `servo 80`, `servo off` | Move the plates to a servo angle, from `rest_deg` (in) to `rest_deg + swell_deg` (full squeeze). They go back after 10 s |
| `push 60 800` | Feel a squeeze as if the partner sent it: strength in %, length in ms |
| `squeeze 800 1200` | Send one to the partner as if you squeezed: length in ms, pressure in Pa |
| `led FF8000`, `led off` | Show a color for 10 s |
| `trace on`, `trace off` | Live readings, 5 a second |
| `set`, `set stall_ma 350` | Show all settings with their limits, or change one. It counts at once |
| `save`, `defaults` | Keep the changed settings; go back to the built-in values (then `save`) |
| `crash`, `crash clear` | What the last crash or freeze left behind |
| `selftest`, `reboot` | Restart with the self-test (**the plates move**), or without it |
| `freeze` | Hang the software on purpose. The watchdog must restart the unit after 3 s |

- **The protection stays on** during every command: near-stall and strong-grip limits, supply check, watchdog. `stall_ma` and `yield_pa` have limits and cannot be
  switched off here. A badly set limit still protects badly: the stall limit is a guess until the servo is measured.
- **Keep fingers off the cam** with the skin removed: `servo`, `push` and `selftest` move the plates.
- `save` and `crash clear` are refused while the plates are out, because writing to flash stops the main loop for a moment.
- A saved setting **stays after flashing new firmware**. `defaults` and `save` forget it. Each unit has its own settings.

## After a crash
`crash` shows the reason, the task and the address. With the same build still on the computer, this shows the line of code:
```
idf.py -B build-parent coredump-info
```
The record is overwritten by the next crash. It is kept when the unit is unplugged.

## Debugger
The chip has a debug port (JTAG) on the same USB cable, so no extra parts are needed. In two terminals:
```
idf.py -B build-parent openocd        # terminal 1
idf.py -B build-parent gdb            # terminal 2
```
- **Unplug the servo from the board first.** While the program is paused nothing watches the servo: if it was pushing, it keeps pushing.
- Pausing does not restart the unit: OpenOCD's script for this chip switches the watchdogs off at each pause. They **stay off** until the next restart, so unplug the
  unit and plug it in again before anyone plays.
- While paused, the partner sees the unit as gone.
