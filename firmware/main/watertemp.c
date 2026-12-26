#include "watertemp.h"

#include "board.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "m117.h"
#include "sensor_bus.h"

static const char *TAG = "watertemp";
static uint8_t s_addr;                    // the part found; 0 = look again

// TMP117
#define REG_TEMP 0x00
#define REG_CONFIG 0x01
// CONFIG: MOD = 11 (one-shot), CONV = 000, AVG = 01 (8 averages, ~125 ms)
#define CONFIG_ONESHOT_AVG8 ((3u << 10) | (1u << 5))

// M117: single conversions of up to 10.5 ms. Four are averaged, as its noise is 0.03-0.07 °C each
#define M117_SAMPLES 4

static void wait_ms(int ms) { vTaskDelay(pdMS_TO_TICKS(ms) + 1); }    // + 1: a delay of n ticks can end up to one tick early

static esp_err_t read_tmp117(i2c_master_dev_handle_t dev, float *temp_c)
{
    uint8_t cfg[3] = {REG_CONFIG, CONFIG_ONESHOT_AVG8 >> 8, CONFIG_ONESHOT_AVG8 & 0xff};
    esp_err_t err = i2c_master_transmit(dev, cfg, sizeof(cfg), 50);
    if (err != ESP_OK) return err;
    wait_ms(140);
    uint8_t reg = REG_TEMP, buf[2];
    err = i2c_master_transmit_receive(dev, &reg, 1, buf, 2, 50);
    if (err == ESP_OK) *temp_c = (int16_t)((buf[0] << 8) | buf[1]) * 0.0078125f;
    return err;
}

static esp_err_t read_m117(i2c_master_dev_handle_t dev, float *temp_c)
{
    const uint8_t cmd[2] = {M117_CMD_CONVERT >> 8, M117_CMD_CONVERT & 0xff};
    float sum = 0;
    int good = 0;
    esp_err_t last = ESP_FAIL;
    for (int i = 0; i < M117_SAMPLES + 2 && good < M117_SAMPLES; i++) {      // two spare tries
        uint8_t buf[3];
        float c;
        last = i2c_master_transmit(dev, cmd, sizeof(cmd), 50);
        wait_ms(12);
        if (last == ESP_OK) last = i2c_master_receive(dev, buf, sizeof(buf), 50);
        if (last == ESP_OK && !m117_decode(buf, &c)) last = ESP_ERR_INVALID_CRC;
        if (last == ESP_OK) { sum += c; good++; }
    }
    if (good < M117_SAMPLES) return last == ESP_OK ? ESP_FAIL : last;
    *temp_c = sum / good;
    return ESP_OK;
}

const char *watertemp_part(void) { return s_addr == TMP117_ADDR ? "TMP117" : s_addr == M117_ADDR ? "M117" : "none"; }

esp_err_t watertemp_read(float *temp_c)
{
    i2c_master_bus_handle_t bus;
    sensor_lock();
    esp_err_t err = sensor_bus_acquire(&bus);
    if (err != ESP_OK) { sensor_unlock(); ESP_RETURN_ON_ERROR(err, TAG, "bus"); }
    if (!s_addr) {
        if (i2c_master_probe(bus, TMP117_ADDR, 50) == ESP_OK) s_addr = TMP117_ADDR;
        else if (i2c_master_probe(bus, M117_ADDR, 50) == ESP_OK) s_addr = M117_ADDR;
        if (s_addr) ESP_LOGI(TAG, "%s", watertemp_part());
    }
    err = s_addr ? ESP_OK : ESP_ERR_NOT_FOUND;
    i2c_master_dev_handle_t dev = NULL;
    i2c_device_config_t dev_cfg = {.dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = s_addr, .scl_speed_hz = 100000};
    if (err == ESP_OK) err = i2c_master_bus_add_device(bus, &dev_cfg, &dev);
    if (err == ESP_OK) err = s_addr == M117_ADDR ? read_m117(dev, temp_c) : read_tmp117(dev, temp_c);
    if (dev) i2c_master_bus_rm_device(dev);
    if (err != ESP_OK) s_addr = 0;        // look for either part next time
    sensor_bus_release();
    sensor_unlock();
    ESP_RETURN_ON_ERROR(err, TAG, "read failed");
    return ESP_OK;
}
