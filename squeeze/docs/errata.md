# Known chip errors (errata)

Checked 22 December 2026 against the makers' documents. Check again before a new board revision.

## ESP32-C3 (U1): Series SoC Errata v1.4, 11 December 2026
All four apply to every chip revision (v0.0–v1.1) and none will be fixed in silicon.

| Erratum | What goes wrong | Here |
|---|---|---|
| CPU-863 | A misaligned read followed directly by a write can crash the program | Safe: the compiler reads unaligned data byte by byte, the ROM `memcpy` only uses word reads on aligned data, our code has no pointer casts, and a scan of the built program found no read that is certainly misaligned before a write. The scan cannot see addresses computed at run time |
| RMT-897 | The RMT pulse unit can misreport its memory state | Not used: servo and LED run from the LED PWM unit |
| ADC-183 | ADC2 does not work with DMA | Not used: the battery is on ADC1 |
| ADC-270 | ADC DMA mode gives bad data after a restart | Not used: single readings only |

Power-up glitches (ESP32-C3 datasheet v2.5, Table 2-2): GPIO6, 7, 10 and 20 go low for 5 ns, GPIO18 goes high for 50 us. Harmless:
GPIO20 low means servo power off, and GPIO18 is a USB data line.

## Espressif notices for the C3 and ESP-IDF
| Notice | What goes wrong | Here |
|---|---|---|
| **CVE-2025-52471** | A malformed ESP-NOW radio packet can write to memory. Fixed in ESP-IDF 5.3.4 and 5.4.2 | **Applied to us** (we built with 5.3.2). Now built with **5.3.6**. `radio.c` also has Espressif's workaround: it rejects bad lengths |
| **AR2025-006** | C3 revision v1.1 reboots for ever when the console is not the default one (ours is USB). Fixed in 5.3.2 | Safe from 5.3.2 |
| AR2024-009 | Revision v1.1 needs ESP-IDF 5.2 or later | Met |
| AR2024-002, -004, -005, AR2023-009 | Weak Wi-Fi, trouble after deep sleep, corrupted RTC memory, radio start failure | Fixed before 5.3 |
| AR2026-003 | WPA3 login fails after an update | Not used: ESP-NOW only, no Wi-Fi login |
| AR2023-003 | Flash corruption with auto suspend | Not used: the option is off |
| AR2023-007, AR2022-006 | Secure boot and flash encryption | Not used |

`firmware/CMakeLists.txt` stops the build on ESP-IDF versions with the first two faults.

## The other chips
| Chip | Found |
|---|---|
| BQ51050B (U2) | No errata on TI's product page. Datasheet rev F corrected the current-limit constant (300 to 314) and the thermistor beta (3380): both are the values used here |
| TPS61023 (U5) | No errata on TI's product page. Datasheet rev B changes only labels and a figure unit |
| BMP581 (U4) | Bosch's website could not be reached. The driver source on GitHub mentions no errata. Its one mode trap (deep standby must be off above 5 Hz) is handled in `bmp581.c` |
| RT9080 (U3), ESD diodes (D2, D3), LED (D1) | Not checked: no errata document was looked up for these |
