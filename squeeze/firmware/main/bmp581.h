/* Bosch BMP581 barometric pressure sensor on I2C: the squeeze sensor. */
#pragma once
#include "driver/i2c_master.h"
#include "esp_err.h"

esp_err_t bmp581_init(void);          /* probe, reset, settings */
esp_err_t bmp581_start_stream(void);  /* normal mode, 100 Hz, x4 pressure oversampling */
esp_err_t bmp581_read(float *pa);     /* latest sample */
esp_err_t bmp581_one_shot(float *pa); /* forced mode: one x4 sample, then standby */
esp_err_t bmp581_start_fast(void);    /* forced x1 conversion (~2 ms); read it with bmp581_read() */
esp_err_t bmp581_sleep(void);         /* standby, ~1 uA */
i2c_master_bus_handle_t bmp581_bus(void); /* the I2C bus, for the INA226; opened by bmp581_init() */
