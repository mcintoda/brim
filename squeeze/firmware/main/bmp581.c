/* BMP581 driver (Bosch BST-BMP581-DS004-13). The chip does its own compensation: pressure = 24-bit register / 64 Pa.
 * Normal mode at 100 Hz, x4 pressure (0.4 Pa rms); main.c reads it at 50 Hz. Bring-up check: ~101 kPa at sea level.
 * Mode changes go through standby (section 4.3); deep standby is kept off, so forced samples start at once. */
#include "bmp581.h"

#include <stdbool.h>

#include "board.h"
#include "driver/i2c_master.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define REG_CHIP_ID    0x01 /* 0x50 */
#define REG_PRESS      0x20 /* xlsb, lsb, msb */
#define REG_STATUS     0x28
#define REG_OSR_CONFIG 0x36
#define REG_ODR_CONFIG 0x37
#define REG_CMD        0x7E

#define CHIP_ID        0x50
#define STATUS_NVM_RDY 0x02
#define STATUS_NVM_ERR 0x04

#define PRESS_EN     (1 << 6)
#define OSR_X4_X1    (PRESS_EN | (2 << 3)) /* pressure x4, temperature x1: 3.9 ms */
#define OSR_X1_X1    PRESS_EN              /* 2.0 ms */
#define ODR(mode)    (0x80 | (0x0A << 2) | (mode)) /* deep standby off, 100 Hz */
#define MODE_STANDBY 0
#define MODE_NORMAL  1
#define MODE_FORCED  2

static const char *TAG = "bmp581";
static i2c_master_bus_handle_t s_bus;
static i2c_master_dev_handle_t s_dev;

static esp_err_t wr(uint8_t reg, uint8_t val)
{
    uint8_t b[2] = { reg, val };
    return i2c_master_transmit(s_dev, b, 2, 20);
}

static esp_err_t rd(uint8_t reg, uint8_t *buf, size_t n)
{
    return i2c_master_transmit_receive(s_dev, &reg, 1, buf, n, 20);
}

/* Standby takes effect within 2.5 ms. */
static esp_err_t standby(void)
{
    ESP_RETURN_ON_ERROR(wr(REG_ODR_CONFIG, ODR(MODE_STANDBY)), TAG, "standby");
    vTaskDelay(pdMS_TO_TICKS(3) + 1);
    return ESP_OK;
}

esp_err_t bmp581_init(void)
{
    if (!s_bus) {
        i2c_master_bus_config_t bus = {
            .i2c_port = I2C_NUM_0,
            .sda_io_num = PIN_SDA,
            .scl_io_num = PIN_SCL,
            .clk_source = I2C_CLK_SRC_DEFAULT,
            .glitch_ignore_cnt = 7,
            .flags.enable_internal_pullup = false, /* 4.7k on the board */
        };
        ESP_RETURN_ON_ERROR(i2c_new_master_bus(&bus, &s_bus), TAG, "bus");
        i2c_device_config_t dev = {
            .dev_addr_length = I2C_ADDR_BIT_LEN_7,
            .device_address = BMP581_ADDR,
            .scl_speed_hz = 400000,
        };
        ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(s_bus, &dev, &s_dev), TAG, "dev");
    }
    uint8_t id = 0, st = 0;
    ESP_RETURN_ON_ERROR(rd(REG_CHIP_ID, &id, 1), TAG, "no BMP581 at 0x%02x", BMP581_ADDR);
    if (id != CHIP_ID) {
        ESP_LOGE(TAG, "unexpected chip id 0x%02x", id);
        return ESP_ERR_NOT_FOUND;
    }
    (void)wr(REG_CMD, 0xB6);         /* soft reset: the chip does not acknowledge this byte (section 7.36) */
    vTaskDelay(pdMS_TO_TICKS(5));    /* 2 ms */
    ESP_RETURN_ON_ERROR(rd(REG_STATUS, &st, 1), TAG, "status");
    if (!(st & STATUS_NVM_RDY) || (st & STATUS_NVM_ERR)) {
        ESP_LOGE(TAG, "sensor memory error, status 0x%02x", st);
        return ESP_ERR_INVALID_STATE;
    }
    /* INT is tied to GND: its output stays disabled (reset default). Filter bypassed (reset default). */
    return standby();
}

esp_err_t bmp581_read(float *pa)
{
    uint8_t b[3];
    ESP_RETURN_ON_ERROR(rd(REG_PRESS, b, sizeof b), TAG, "data");
    *pa = (float)((uint32_t)b[2] << 16 | (uint32_t)b[1] << 8 | b[0]) / 64.0f;
    return ESP_OK;
}

esp_err_t bmp581_start_stream(void)
{
    ESP_RETURN_ON_ERROR(standby(), TAG, "stream");
    ESP_RETURN_ON_ERROR(wr(REG_OSR_CONFIG, OSR_X4_X1), TAG, "osr");
    ESP_RETURN_ON_ERROR(wr(REG_ODR_CONFIG, ODR(MODE_NORMAL)), TAG, "normal");
    vTaskDelay(pdMS_TO_TICKS(20));
    return ESP_OK;
}

esp_err_t bmp581_one_shot(float *pa)
{
    ESP_RETURN_ON_ERROR(standby(), TAG, "one shot");
    ESP_RETURN_ON_ERROR(wr(REG_OSR_CONFIG, OSR_X4_X1), TAG, "osr");
    ESP_RETURN_ON_ERROR(wr(REG_ODR_CONFIG, ODR(MODE_FORCED)), TAG, "forced");
    for (int i = 0; i < 10; i++) {
        vTaskDelay(pdMS_TO_TICKS(i == 0 ? 6 : 2));
        uint8_t odr = 0;
        ESP_RETURN_ON_ERROR(rd(REG_ODR_CONFIG, &odr, 1), TAG, "mode");
        if ((odr & 3) == MODE_STANDBY)   /* back in standby: the sample is ready */
            return bmp581_read(pa);
    }
    return ESP_ERR_TIMEOUT;
}

/* Doze sampling (10 Hz while asleep). The caller light-sleeps through the conversion, then reads with bmp581_read(). */
esp_err_t bmp581_start_fast(void)
{
    ESP_RETURN_ON_ERROR(wr(REG_OSR_CONFIG, OSR_X1_X1), TAG, "osr");
    return wr(REG_ODR_CONFIG, ODR(MODE_FORCED));
}

esp_err_t bmp581_sleep(void) { return standby(); }


i2c_master_bus_handle_t bmp581_bus(void) { return s_bus; }
