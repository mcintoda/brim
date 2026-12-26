/* TI INA232 on I2C: the servo's current, through R19 (50 mohm between the servo supply and the servo's red wire). */
#pragma once
#include "esp_err.h"

esp_err_t ina232_init(void);        /* after bmp581_init(), which opens the bus; probes, then sleeps */
esp_err_t ina232_start(void);       /* measure continuously: a new 18 ms average each time */
esp_err_t ina232_sleep(void);       /* 2.2 uA */
esp_err_t ina232_read(float *ma);   /* latest average; no log on errors: read 50 times a second */
