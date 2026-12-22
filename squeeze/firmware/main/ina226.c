/* INA226 driver (TI SBOS547C). Registers are 16 bit, high byte first. */
#include "ina226.h"

#include "bmp581.h"
#include "board.h"
#include "esp_check.h"

#define REG_CONFIG  0x00
#define REG_SHUNT   0x01   /* signed, 2.5 uV per step */
#define REG_BUS     0x02   /* 1.25 mV per step */
#define REG_MAKER   0xFE   /* 0x5449 "TI" */
#define MAKER_TI    0x5449

#define CONFIG_BASE 0x4920 /* average 128 samples, 1.1 ms each for current and voltage; mode 0 = off */
#define MODE_RUN    0x0007 /* current and voltage, continuous */

static const char *TAG = "ina226";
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

esp_err_t ina226_init(void)
{
    if (!s_dev) {
        i2c_master_bus_handle_t bus = bmp581_bus();
        ESP_RETURN_ON_FALSE(bus, ESP_ERR_INVALID_STATE, TAG, "no bus");
        i2c_device_config_t dev = {
            .dev_addr_length = I2C_ADDR_BIT_LEN_7,
            .device_address = INA226_ADDR,
            .scl_speed_hz = 400000,
        };
        ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(bus, &dev, &s_dev), TAG, "dev");
    }
    uint16_t id = 0;
    ESP_RETURN_ON_ERROR(rd(REG_MAKER, &id), TAG, "no INA226 at 0x%02x", INA226_ADDR);
    ESP_RETURN_ON_FALSE(id == MAKER_TI, ESP_ERR_NOT_FOUND, TAG, "unexpected maker id 0x%04x", id);
    return ina226_sleep();   /* it powers up running */
}

esp_err_t ina226_start(void) { return wr(REG_CONFIG, CONFIG_BASE | MODE_RUN); }
esp_err_t ina226_sleep(void) { return wr(REG_CONFIG, CONFIG_BASE); }

esp_err_t ina226_read(float *ma, int *mv)
{
    uint16_t sh = 0, bus = 0;
    ESP_RETURN_ON_ERROR(rd(REG_SHUNT, &sh), TAG, "current");
    ESP_RETURN_ON_ERROR(rd(REG_BUS, &bus), TAG, "voltage");
    *ma = -(float)(int16_t)sh * 2.5f / (float)R_SENSE_MOHM;   /* uV / mohm = mA; IN+ is on the battery side */
    *mv = bus * 5 / 4;
    return ESP_OK;
}
