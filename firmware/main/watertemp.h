// Water temperature from a TMP117 or a Mysentech M117Z (same pads, both rated ±0.1 °C at bath temperatures), whichever is
// fitted. Powered from a GPIO only while measuring.
#pragma once
#include "esp_err.h"

// one averaged reading in degrees C
esp_err_t watertemp_read(float *temp_c);

// "TMP117", "M117" or "none": the part that answered last
const char *watertemp_part(void);
