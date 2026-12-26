# Datasheets checked

22 December 2026: every line of the order list, using the PDF that JLC holds for that exact part number, plus TI's and Espressif's own sites.
24 December 2026: the parts that rev B (USB power) added. 25 December 2026: the USB-C socket of rev C.

| Part | Datasheet | Checked against the board |
|---|---|---|
| U1 ESP32-C3-MINI-1-N4 | Espressif v2.3 | All 53 pins, land pattern (figure 11-1), antenna area; 3.0-3.6 V supply |
| U3 TLV76733DRVR | TI TLV767 | WSON-6 pins (OUT, SNS, GND, EN, GND, IN, pad to GND); 16 V input (18 V absolute); 1 A; 1.4 V dropout at most at 1 A; at least 1 uF out |
| U4 BMP581 | Bosch DS004-13, April 2025 | Pins, I2C wiring (CSB to supply, SDO and INT to ground), pads, no tracks, vias or solder mask under the sensor. Bosch draws one 100 nF at each supply pin; both pins share one supply here with a single 100 nF (C25), 3-4 mm away |
| U6 INA232AIDDFR | TI SBOSAA2 | Pins, address 0x40 (A0 to ground), 1.7-5.5 V supply, input up to 48 V, 50 uV offset (1 mA here), maker ID in register 0x3E, own 100 nF, separate sense tracks from the pads of R19 (50 mohm: 1.1 A gives 55 mV, range 1.64 A) |
| U5 TPS22810DBVR | TI TPS22810 | SOT-23-6 pins; 18 V input (20 V absolute); EN on above 1.23 V at most, off below 1.08 V; 10 nF on CT gives about 4.7 V/ms; QOD tied to VOUT, output capacitance under its 200 uF limit |
| F1 nSMD200-12V | TECHFUSE (LCSC's PDF) | Holds 2.0 A at 25 C and 1.42 A at the hottest it could plausibly get (60 C), trips at 3.5 A, 12 V, 18-80 mohm. **Silicone oils can harm this type of fuse:** keep RTV and mold release off the board |
| J1 TYPE-C-31-E-17 | HRO, drawing rev A (LCSC's PDF) | Pin names and pad layout seen from the mounting side, against the board's underside; 6.00 mm high; 5 A for all VBUS contacts together; floor in front of it at most 6.2 mm from the plug's end stop. The drawing suggests a 0.8 mm board, for its locating pins; ours is 1.6 mm, with holes right through |
| D4, D6 SMF5.0A | Littelfuse (LCSC's PDF) | One-way, band = cathode to +5V (D4) or the servo's 5 V (D6); starts to conduct at 6.4 V, 9.2 V at its full 21.7 A pulse; leaks up to 0.4 mA at 5 V |
| D5 BAV99 | Nexperia (LCSC's PDF) | Two diodes in series: pin 1 anode, pin 2 cathode, pin 3 the middle; 215 mA, 100 V |
| D1 XL-1615RGBC-RF | Xinglight, January 2026 | Pads and position of R, +, G, B. The datasheet calls red pin 1 and + pin 2; our footprint numbers those two the other way round, but the wiring is right |
| D2, D3 TPD1E10B06 | UMW January 2025 | 5.5 V, 12 pF, works either way round; 1.0 x 0.6 mm body, 0.65 mm pad pitch |
| Resistors and capacitors | Uniroyal, Ralec, Fojan, Yageo, Samsung | Value, tolerance, voltage and size of each part number |
