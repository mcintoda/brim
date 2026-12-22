/* TI INA226 on I2C: measures what the wireless charger delivers (0.1 ohm R19 between the charger and the battery). */
#pragma once
#include "esp_err.h"

esp_err_t ina226_init(void);                 /* after bmp581_init(), which opens the bus; leaves the chip switched off */
esp_err_t ina226_start(void);                /* measure continuously, 0.33 mA; first result after 0.3 s */
esp_err_t ina226_read(float *ma, int *mv);   /* average over 0.3 s: charge current (positive = charging), charger output */
esp_err_t ina226_sleep(void);                /* ~0.5 uA */
