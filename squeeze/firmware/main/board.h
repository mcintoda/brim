/* squeeze main board rev D (USB powered; same pins as rev B): ESP32-C3-MINI-1 (hardware/tools/parts.py is the source of truth).
 * Strapping pins: GPIO2 and GPIO8 pulled up (unused), GPIO9 = BOOT test pad (internal pull-up). */
#pragma once

#define ADC_CH_5V       ADC_CHANNEL_0   /* GPIO0: the 5 V input x 56/156 (100k / 56k + 100 nF) */
#define V5_DIV_NUM      156
#define V5_DIV_DEN      56
#define PIN_LED_R       3   /* RGB LED cathodes via 220 / 100 / 100 ohm; common anode at ~3.6 V: active low */
#define PIN_LED_G       4
#define PIN_LED_B       5
#define PIN_SDA         6   /* BMP581, INA232 */
#define PIN_SCL         7
#define I2C_HZ          300000  /* not 400000: ESP-IDF then holds SCL low for 1.25 us, and the INA232 needs 1.3 us (hardware/tools/timing_sim.py) */
#define PIN_SERVO_PWM   10  /* 100 ohm to the servo signal wire */
#define PIN_SERVO_EN    20  /* TPS22810 EN (2.2k pull-down): 5 V to the servo, disconnected when low */

#define LED_ACTIVE_LOW  1
#define BMP581_ADDR     0x46 /* SDO to GND */
#define INA232_ADDR     0x40 /* A0 to GND */
#define R_SENSE_MOHM    50   /* R19, in the servo's 5 V wire */
