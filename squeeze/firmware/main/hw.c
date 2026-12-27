#include "hw.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

#include "board.h"
#include "cli.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "driver/usb_serial_jtag.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_core_dump.h"
#include "esp_log.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "sdkconfig.h"
#include "settings.h"
#ifdef ESP_PLATFORM
#include "esp_attr.h"
#include "soc/gpio_reg.h"
#include "soc/soc.h"
#endif

static const char *TAG = "hw";

/* ---------------- watchdog ---------------- */
#if !CONFIG_ESP_TASK_WDT_PANIC
#error "the watchdog must restart the chip: build with ./build.sh (sdkconfig.defaults sets CONFIG_ESP_TASK_WDT_PANIC)"
#endif

void watchdog_start(void)
{
    esp_err_t err = esp_task_wdt_add(NULL);
    if (err != ESP_OK)
        ESP_LOGE(TAG, "watchdog not running (%d): a freeze would not restart this unit", (int)err);
}

void watchdog_feed(void) { esp_task_wdt_reset(); }

#ifdef ESP_PLATFORM
/* Every crash and watchdog restart passes here first (linker option --wrap in CMakeLists.txt): switch the servo off before
 * the report is printed and written to flash, which takes a while. */
void __real_esp_panic_handler(void *info);
void IRAM_ATTR __wrap_esp_panic_handler(void *info)
{
    REG_WRITE(GPIO_OUT_W1TC_REG, 1u << PIN_SERVO_EN);
    __real_esp_panic_handler(info);
}
#endif

void crash_show(void)
{
    if (esp_core_dump_image_check() != ESP_OK) {
        cli_print("no crash is stored\n");
        return;
    }
    char why[160];
    if (esp_core_dump_get_panic_reason(why, sizeof why) == ESP_OK)
        cli_print("%s\n", why);
    esp_core_dump_summary_t *s = malloc(sizeof *s);
    if (s && esp_core_dump_get_summary(s) == ESP_OK)
        cli_print("in task %s at 0x%08lx, called from 0x%08lx (cause %lu)\n", s->exc_task, (unsigned long)s->exc_pc,
                  (unsigned long)s->ex_info.ra, (unsigned long)s->ex_info.mcause);
    free(s);
    cli_print("on the computer, idf.py coredump-info shows the line of code\n");
}

void crash_clear(void) { cli_print(esp_core_dump_image_erase() == ESP_OK ? "cleared\n" : "nothing to clear\n"); }

/* ---------------- USB console ---------------- */
int usb_getc(void)
{
    unsigned char c;
    return read(fileno(stdin), &c, 1) == 1 ? c : -1;   /* without its interrupt driver, the USB console never waits */
}

void usb_write(const char *s, int n)
{
    fflush(stdout);   /* log lines first */
    while (n > 0) {
        int k = (int)write(fileno(stdout), s, (size_t)n);
        if (k <= 0)
            return;
        s += k;
        n -= k;
    }
}

/* ---------------- servo: LEDC timer 0, 50 Hz, 14 bit ---------------- */
#define SERVO_CH   LEDC_CHANNEL_0
#define SERVO_BITS 14
#define SERVO_OFF_DELAY_MS 500

static bool s_servo_init;
static bool s_servo_on;
static uint32_t s_rest_since;

static uint32_t deg_to_duty(float deg)
{
    if (deg < 0) deg = 0;
    if (deg > 180) deg = 180;
    if (setting(SET_REVERSE))
        deg = 180 - deg;
    int lo = setting(SET_SERVO_MIN), hi = setting(SET_SERVO_MAX);
    float us = lo + (hi - lo) * deg / 180.0f;
    return (uint32_t)lroundf(us * (float)(1u << SERVO_BITS) / 20000.0f);
}

static void servo_duty(uint32_t duty)
{
    ledc_set_duty(LEDC_LOW_SPEED_MODE, SERVO_CH, duty);
    ledc_update_duty(LEDC_LOW_SPEED_MODE, SERVO_CH);
}

void servo_init(void)
{
    gpio_config_t en = { .pin_bit_mask = 1ULL << PIN_SERVO_EN, .mode = GPIO_MODE_OUTPUT };
    gpio_config(&en);
    gpio_set_level(PIN_SERVO_EN, 0);
    ledc_timer_config_t t = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = SERVO_BITS,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = 50,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_timer_config(&t);
    ledc_channel_config_t ch = {
        .gpio_num = PIN_SERVO_PWM,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = SERVO_CH,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0, /* no pulses = the servo does nothing */
    };
    ledc_channel_config(&ch);
    s_servo_init = true;
}

void servo_set(float deg, bool at_rest, uint32_t now_ms)
{
    if (!at_rest) {
        if (!s_servo_on) {
            /* Pulses at rest first, then power: an MG90S jumps to whatever it is
             * told the moment it gets power. */
            servo_duty(deg_to_duty(setting(SET_REST)));
            gpio_set_level(PIN_SERVO_EN, 1);
            s_servo_on = true;
        }
        servo_duty(deg_to_duty(deg));
        s_rest_since = now_ms;
        return;
    }
    if (s_servo_on) {
        servo_duty(deg_to_duty(deg));
        if ((uint32_t)(now_ms - s_rest_since) > SERVO_OFF_DELAY_MS)
            servo_off();
    }
}

void servo_off(void)
{
    if (!s_servo_init)
        return; /* quick wake: never powered; SERVO_EN is held low by its pull-down */
    gpio_set_level(PIN_SERVO_EN, 0);
    servo_duty(0);
    s_servo_on = false;
}

/* ---------------- LED: LEDC timer 1, 5 kHz, 10 bit (common anode, see board.h) ---------------- */
static const int LED_PINS[3] = { PIN_LED_R, PIN_LED_G, PIN_LED_B };

void led_init(void)
{
    ledc_timer_config_t t = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_10_BIT,
        .timer_num = LEDC_TIMER_1,
        .freq_hz = 5000,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ledc_timer_config(&t);
    for (int i = 0; i < 3; i++) {
        ledc_channel_config_t ch = {
            .gpio_num = LED_PINS[i],
            .speed_mode = LEDC_LOW_SPEED_MODE,
            .channel = LEDC_CHANNEL_1 + i,
            .timer_sel = LEDC_TIMER_1,
            .duty = 0,
            .flags.output_invert = LED_ACTIVE_LOW, /* common anode: duty 0 = pin high = off */
        };
        ledc_channel_config(&ch);
    }
}

void led_rgb(uint32_t rgb, float brightness)
{
    if (brightness < 0) brightness = 0;
    if (brightness > 1) brightness = 1;
    /* Perceptual curve on the brightness, not per channel (squaring each channel turns orange into red),
     * with a visible floor so "faint" states really show through the silicone. */
    float g = brightness <= 0.0f ? 0.0f : 0.03f + 0.97f * brightness * brightness;
    for (int i = 0; i < 3; i++) {
        float v = ((rgb >> (16 - 8 * i)) & 0xFF) / 255.0f * g;
        uint32_t duty = (uint32_t)lroundf(v * 1023.0f);
        ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1 + i, duty);
        ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_1 + i);
    }
}

/* ---------------- power ---------------- */
static adc_oneshot_unit_handle_t s_adc;
static adc_cali_handle_t s_cali;

void power_init(void)
{
    adc_oneshot_unit_init_cfg_t u = { .unit_id = ADC_UNIT_1 };
    if (adc_oneshot_new_unit(&u, &s_adc) != ESP_OK)
        return;
    adc_oneshot_chan_cfg_t ch = { .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT };
    adc_oneshot_config_channel(s_adc, ADC_CH_5V, &ch);
    adc_cali_curve_fitting_config_t cc = { .unit_id = ADC_UNIT_1, .chan = ADC_CH_5V,
                                           .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT };
    if (adc_cali_create_scheme_curve_fitting(&cc, &s_cali) != ESP_OK) {
        ESP_LOGW(TAG, "no ADC calibration; supply voltage is approximate");
        s_cali = NULL;
    }
}

int power_5v_mv(void)
{
    if (!s_adc)
        return 0;
    int sum = 0;
    for (int i = 0; i < 8; i++) {
        int raw = 0, mv = 0;
        adc_oneshot_read(s_adc, ADC_CH_5V, &raw);
        if (s_cali)
            adc_cali_raw_to_voltage(s_cali, raw, &mv);
        else
            mv = raw * 2500 / 4095;
        sum += mv;
    }
    return sum / 8 * V5_DIV_NUM / V5_DIV_DEN;
}

/* A computer sends a frame mark every millisecond; a charger or a power bank does not. */
bool power_computer(void) { return usb_serial_jtag_is_connected(); }
