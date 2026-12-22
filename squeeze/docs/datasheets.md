# Datasheets checked

22 December 2026: every line of the order list, using the PDF that JLC holds for that exact part number, plus TI's and Espressif's own sites.

| Part | Datasheet | Checked against the board |
|---|---|---|
| U1 ESP32-C3-MINI-1U-N4 | Espressif v2.3 | All 53 pins; 3.0-3.6 V supply |
| U2 BQ51050B | TI SLUSB42F, June 2017 | All pins, AD to ground, AD-EN open, clamp 0.47 uF, boot 10 nF, RECT 2 x 10 uF + 0.1 uF, limits. Charge current of 200 mA is below TI's specified range: U6 measures it |
| U3 RT9080-33 | Richtek DS9080-05, June 2017 | TSOT-23-5 pins; at least 1 uF in and out; 5.5 V maximum input |
| U4 BMP581 | Bosch DS004-13, April 2025 | Pins, I2C wiring (CSB to supply, SDO and INT to ground), pads, no tracks, vias or solder mask under the sensor. Bosch draws one 100 nF at each supply pin; both pins share one supply here with a single 100 nF (C25), 3-4 mm away |
| U5 TPS61023 | TI SLVSF14B, August 2020 | Pins; same values as TI's 5 V design (732 k / 100 k, 1 uH, 10 uF in, 2 x 22 uF out). Never add a third output capacitor: above 40 uF TI recommends a feedforward capacitor, which this board lacks. **Layout redone to TI's figure 10-1:** input capacitor 0.6 mm from VIN, output capacitor 0.5 mm from both VOUT and GND, short switching track, wide copper |
| U6 INA226 | TI SBOS547C, August 2026 | Pins, address 0x40, 2.7-5.5 V supply, own 100 nF, separate sense tracks from R19 (0.1 ohm: 20 mV at 200 mA, range 819 mA) |
| L2 FNR4030S1R0 | cjiang 2019 | 1 uH, saturates at 5.26 A; about 2.5 A peak at worst with 1 A to the servo; pads 1.1 x 3.7, gap 1.9 |
| D1 XL-1615RGBC-RF | Xinglight, January 2026 | Pads and position of R, +, G, B. The datasheet calls red pin 1 and + pin 2; our footprint numbers those two the other way round, but the wiring is right |
| D2, D3 TPD1E10B06 | UMW January 2025 | 5.5 V, 12 pF, works either way round; 1.0 x 0.6 mm body, 0.65 mm pad pitch |
| J3 TYPE-C-31-M-12 | HRO, December 2020 | All contacts; pad positions |
| L1 WR303050-12F5-ID | TDK, November 2018 | 8.23 uH: resonance capacitors 310 nF and 3.3 nF give 100 kHz and 1 MHz; 0.94 mm thick |
| TH1 NCP15XH103F03RC | Murata | 10 k, B 3380 K, as TI's charger expects |
| Resistors and capacitors | Uniroyal, Ralec, Fojan, Yageo, Samsung | Value, tolerance, voltage and size of each part number |
