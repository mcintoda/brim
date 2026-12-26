/* INA232 driver (TI SBOSAA2; the INA226 has the same registers, but its maker ID is at 0xFE). Registers are 16 bit, high byte first. */
#include "ina232.h"

#include "bmp581.h"
#include "board.h"
#include "esp_check.h"

#define REG_CONFIG  0x00
#define REG_SHUNT   0x01   /* signed, 2.5 uV per step */
#define REG_MAKER   0x3E   /* 0x5449 "TI" */
#define MAKER_TI    0x5449

#define CONFIG_BASE 0x4520 /* average of 16 x 1.1 ms = 18 ms, about one servo pulse period; mode 0 = off */
#define MODE_RUN    0x0005 /* current only, continuous */

static const char *TAG = "ina232";
static i2c_master_dev_handle_t s_dev;

static esp_err_t wr(uint8_t reg, uint16_t val)
{
    if (!s_dev)
        return ESP_ERR_INVALID_STATE;
    uint8_t b[3] = { reg, (uint8_t)(val >> 8), (uint8_t)val };
    return i2c_master_transmit(s_dev, b, 3, 20);
}

static esp_err_t rd(uint8_t reg, uint16_t *val)
{
    if (!s_dev)
        return ESP_ERR_INVALID_STATE;
    uint8_t b[2];
    esp_err_t e = i2c_master_transmit_receive(s_dev, &reg, 1, b, 2, 20);
    if (e == ESP_OK)
        *val = (uint16_t)(b[0] << 8 | b[1]);
    return e;
}

esp_err_t ina232_init(void)
{
    if (!s_dev) {
        i2c_master_bus_handle_t bus = bmp581_bus();
        ESP_RETURN_ON_FALSE(bus, ESP_ERR_INVALID_STATE, TAG, "no bus");
        i2c_device_config_t dev = {
            .dev_addr_length = I2C_ADDR_BIT_LEN_7,
            .device_address = INA232_ADDR,
            .scl_speed_hz = 400000,
        };
        ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(bus, &dev, &s_dev), TAG, "dev");
    }
    uint16_t id = 0;
    esp_err_t e = rd(REG_MAKER, &id);
    if (e != ESP_OK)
        return e;
    if (id != MAKER_TI)
        return ESP_ERR_NOT_FOUND;
    return ina232_sleep();   /* it powers up running */
}

esp_err_t ina232_start(void) { return wr(REG_CONFIG, CONFIG_BASE | MODE_RUN); }
esp_err_t ina232_sleep(void) { return wr(REG_CONFIG, CONFIG_BASE); }

esp_err_t ina232_read(float *ma)
{
    uint16_t sh = 0;
    esp_err_t e = rd(REG_SHUNT, &sh);
    if (e == ESP_OK)
        *ma = (float)(int16_t)sh * 2.5f / (float)R_SENSE_MOHM;   /* uV / mohm = mA */
    return e;
}
