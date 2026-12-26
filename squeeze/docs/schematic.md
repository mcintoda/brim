# squeeze main board: netlist (rev C)

Generated from `hardware/tools/parts.py` by `netlist_doc.py`: the board is built from the same data, so this
is what is on the copper. The circuit blocks are explained in [design.md](design.md) section 5. The routed board:
![board](img/pcb_layers.png)

## Parts

| Ref | Part | LCSC | Pins → nets | Notes |
|---|---|---|---|---|
| C14 | 10uF 25V X5R 0805 | C15850 | 1: +5V; 2: GND | also the input capacitor of the servo switch. 10 uF is USB's plug-in limit |
| C15 | 10uF 10V X5R 0603 | C19702 | 1: +3V3; 2: GND |  |
| C16 | 100nF 50V X7R 0402 | C307331 | 1: +5V; 2: GND |  |
| C17 | 22uF 25V X5R 0805 | C45783 | 1: VSERVO; 2: GND |  |
| C18 | 22uF 25V X5R 0805 | C45783 | 1: VSERVO; 2: GND |  |
| C19 | 10nF 50V X7R 0402 | C15195 | 1: SW_CT; 2: GND | turn-on ramp 46.62 / 10000 = 4.7 V/ms: filling C17 + C18 takes 0.2 A for 1 ms |
| C24 | 100nF 16V X7R 0402 | C1525 | 1: V5_SENSE; 2: GND |  |
| C25 | 100nF 16V X7R 0402 | C1525 | 1: +3V3; 2: GND |  |
| C26 | 100nF 16V X7R 0402 | C1525 | 1: +3V3; 2: GND |  |
| C30 | 10uF 10V X5R 0603 | C19702 | 1: +3V3; 2: GND |  |
| C31 | 100nF 16V X7R 0402 | C1525 | 1: +3V3; 2: GND |  |
| C32 | 1uF 10V X5R 0402 | C52923 | 1: EN; 2: GND |  |
| D1 | XL-1615RGBC-RF | C965840 | 1: TAB_A; 2: TAB_R; 3: TAB_G; 4: TAB_B | common anode, on the break-off tab |
| D2 | TPD1E10B06DPYR (UMW) | C2987697 | 1: USB_DP; 2: GND | static protection of the USB data line, 12 pF. Bidirectional: works either way round. TI original: C48260 (few in stock) |
| D3 | TPD1E10B06DPYR (UMW) | C2987697 | 1: USB_DN; 2: GND | static protection of the USB data line, 12 pF. Bidirectional: works either way round. TI original: C48260 (few in stock) |
| D4 | SMF5.0A | C151296 | 1: +5V; 2: GND | surge clamp, 9.2 V at most: a long cable plugged in live rings up to ~10 V. Everything on +5V is rated 16 V or more |
| D5 | BAV99 | C2500 | 1: +5V; 2: LED_A; 3: — | two diodes in series: 5 V - 1.4 V = 3.6 V for the LED. An LED that is off must not lift its GPIO above 3.6 V |
| D6 | SMF5.0A | C151296 | 1: VSERVO; 2: GND | clamp for what the servo motor feeds back when it brakes or is pushed; same part as D4 |
| F1 | nSMD200-12V | C22436017 | 1: VBUS; 2: +5V | resettable fuse: holds 2 A, trips at 3.5 A, 12 V. A short on the board should not burn |
| J1 | TYPE-C-31-E-17 | C7424785 | A1,A12,B1,B12,S1: GND; A4,A9,B4,B9: VBUS; A5: CC1; A6,B6: USB_DP; A7,B7: USB_DN; A8,B8: —; B5: CC2 | upright USB-C socket with a rubber sealing ring, 6.0 mm high, IPX5, 5 A. Data for flashing and the log; a power bank ignores it |
| J2 | Servo MG90S *(hand)* |  | 1: SERVO_5V; 2: GND; 3: SERVO_SIG | metal gears (not the plastic SG90). Cut the plug off: red to 1, brown to 2, orange to 3 |
| J4 | SM04B-SRSS-TB | C160404 | 1: LED_A; 2: LED_RK; 3: LED_GK; 4: LED_BK; MP: — | socket for the light's cable: a 100 mm Qwiic / STEMMA QT cable to J5, wired straight through. Common anode. Not an I2C port |
| J5 | SM04B-SRSS-TB | C160404 | 1: TAB_A; 2: TAB_R; 3: TAB_G; 4: TAB_B; MP: — | same socket, on the underside of the LED tab |
| R4 | 100k 1% 0402 | C25741 | 1: +5V; 2: V5_SENSE | +5V x 56/156: 5.5 V reads 1.97 V. Shows a weak supply or cable |
| R5 | 56k 1% 0402 | C25796 | 1: V5_SENSE; 2: GND |  |
| R6 | 4.7k 1% 0402 | C25900 | 1: +3V3; 2: SDA |  |
| R7 | 4.7k 1% 0402 | C25900 | 1: +3V3; 2: SCL |  |
| R10 | 2.2k 1% 0402 | C25879 | 1: SERVO_EN; 2: GND | servo off while the ESP32 boots, flashes or sleeps: GPIO20 (U0RXD) has a ~45k pull-up after reset, so EN sits at 0.15 V (on above 1.13 V) |
| R11 | 100 1% 0402 | C25076 | 1: SERVO_PWM; 2: SERVO_SIG |  |
| R12 | 5.1k 1% 0402 | C25905 | 1: CC1; 2: GND | tells the USB-C source to give 5 V. One resistor per CC pin: a shared one fails with some cables |
| R13 | 5.1k 1% 0402 | C25905 | 1: CC2; 2: GND |  |
| R16 | 220 1% 0402 | C25091 | 1: LED_R; 2: LED_RK |  |
| R17 | 100 1% 0402 | C25076 | 1: LED_G; 2: LED_GK |  |
| R18 | 100 1% 0402 | C25076 | 1: LED_B; 2: LED_BK |  |
| R19 | 50m 1% 0805 750mW | C42389461 | 1: VSERVO; 2: SERVO_5V | servo current sense: 1 A gives 50 mV and 50 mW. Behind C17 + C18, so it sees the servo alone |
| R20 | 22 1% 0402 | C25092 | 1: USB_DP; 2: USB_DP_U | USB series resistor by the ESP32 (Espressif: 22 or 33 ohm). Also keeps most of a static discharge in D2 |
| R21 | 22 1% 0402 | C25092 | 1: USB_DN; 2: USB_DN_U | as R20, for D3 |
| R30 | 10k 1% 0402 | C25744 | 1: +3V3; 2: EN | EN pull-up; with C32 a ~10 ms reset delay |
| R31 | 10k 1% 0402 | C25744 | 1: +3V3; 2: IO2 |  |
| R32 | 10k 1% 0402 | C25744 | 1: +3V3; 2: IO8 |  |
| TP1 | BOOT *(hand)* |  | 1: BOOT |  |
| TP2 | TXD *(hand)* |  | 1: TXD |  |
| TP3 | GND *(hand)* |  | 1: GND |  |
| TP5 | +3V3 *(hand)* |  | 1: +3V3 |  |
| TP6 | +5V *(hand)* |  | 1: +5V |  |
| U1 | ESP32-C3-MINI-1U-N4 | C2911374 | 1,2,11,14,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53: GND; 3: +3V3; 5: IO2; 6: LED_R; 8: EN; 12: V5_SENSE; 16: SERVO_PWM; 18: LED_G; 19: LED_B; 20… | External antenna on the module's U.FL: adhesive 2.4 GHz FPC antenna (hand part) |
| U3 | TLV76733DRVR | C2848334 | 1,2: +3V3; 3,5,7: GND; 4,6: +5V | 1 A LDO, input up to 16 V (18 V absolute), so it outlives D4's clamp voltage. SNS (2) to OUT |
| U4 | BMP581 | C5362283 | 1,6,10: +3V3; 2: SCL; 3,5,7,8,9: GND; 4: SDA | I2C address 0x46 (SDO to GND), CSB high = I2C, INT unused = GND. Keep its port hole free of coating. Replaces the BMP280 (discontinued) |
| U5 | TPS22810DBVR | C205990 | 1: +5V; 2: GND; 3: SERVO_EN; 4: SW_CT; 5,6: VSERVO | 2 A load switch, 79 mohm, 20 V, thermal shutdown. Off: servo disconnected and its capacitors emptied (QOD) |
| U6 | INA226AQDGSRQ1 | C2653835 | 1,2,7: GND; 3: —; 4: SDA; 5: SCL; 6: +3V3; 8,9: SERVO_5V; 10: VSERVO | servo current and voltage monitor, I2C address 0x40. 0.05 mA per step, up to 1.64 A. ALERT (3) unused |

## Nets

| Net | Connects |
|---|---|
| +3V3 | C15.1 C25.1 C26.1 C30.1 C31.1 R6.1 R7.1 R30.1 R31.1 R32.1 TP5.1 U1.3 U3.1 U3.2 U4.1 U4.6 U4.10 U6.6 |
| +5V | C14.1 C16.1 D4.1 D5.1 F1.2 R4.1 TP6.1 U3.4 U3.6 U5.1 |
| BOOT | TP1.1 U1.23 |
| CC1 | J1.A5 R12.1 |
| CC2 | J1.B5 R13.1 |
| EN | C32.1 R30.2 U1.8 |
| GND | C14.2 C15.2 C16.2 C17.2 C18.2 C19.2 C24.2 C25.2 C26.2 C30.2 C31.2 C32.2 D2.2 D3.2 D4.2 D6.2 J1.A1 J1.A12 J1.B1 J1.B12 J1.S1 J2.2 R5.2 R10.2 R12.2 R13.2 TP3.1 U1.1 U1.2 U1.11 U1.14 U1.36 U1.37 U1.38 U1.39 U1.40 U1.41 U1.42 U1.43 U1.44 U1.45 U1.46 U1.47 U1.48 U1.49 U1.50 U1.51 U1.52 U1.53 U3.3 U3.5 U3.7 U4.3 U4.5 U4.7 U4.8 U4.9 U5.2 U6.1 U6.2 U6.7 |
| IO2 | R31.2 U1.5 |
| IO8 | R32.2 U1.22 |
| LED_A | D5.2 J4.1 |
| LED_B | R18.1 U1.19 |
| LED_BK | J4.4 R18.2 |
| LED_G | R17.1 U1.18 |
| LED_GK | J4.3 R17.2 |
| LED_R | R16.1 U1.6 |
| LED_RK | J4.2 R16.2 |
| SCL | R7.2 U1.21 U4.2 U6.5 |
| SDA | R6.2 U1.20 U4.4 U6.4 |
| SERVO_5V | J2.1 R19.2 U6.8 U6.9 |
| SERVO_EN | R10.1 U1.30 U5.3 |
| SERVO_PWM | R11.1 U1.16 |
| SERVO_SIG | J2.3 R11.2 |
| SW_CT | C19.1 U5.4 |
| TAB_A | D1.1 J5.1 |
| TAB_B | D1.4 J5.4 |
| TAB_G | D1.3 J5.3 |
| TAB_R | D1.2 J5.2 |
| TXD | TP2.1 U1.31 |
| USB_DN | D3.1 J1.A7 J1.B7 R21.1 |
| USB_DN_U | R21.2 U1.26 |
| USB_DP | D2.1 J1.A6 J1.B6 R20.1 |
| USB_DP_U | R20.2 U1.27 |
| V5_SENSE | C24.1 R4.2 R5.1 U1.12 |
| VBUS | F1.1 J1.A4 J1.A9 J1.B4 J1.B9 |
| VSERVO | C17.1 C18.1 D6.1 R19.1 U5.5 U5.6 U6.10 |
