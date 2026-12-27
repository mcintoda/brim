/* ESP-IDF stand-ins for one unit. Compiled together with the real firmware sources into one object per unit
 * (symbols then prefixed uA_ / uB_, see Makefile); hardware access goes to the simulated world. */
#include <math.h>
#include <setjmp.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/usb_serial_jtag.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_sleep.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "esp_core_dump.h"
#include <unistd.h>
#include <stdio.h>
#include "esp_system.h"
#include "sdkconfig.h"
#include "world.h"

void app_main(void);

static const world_api_t *W;
static int U;
static int64_t boot_us;
static esp_sleep_wakeup_cause_t cause;
static jmp_buf reboot;
static uint64_t sleep_timer_us;
static int wifi_channel = 1;
static bool wifi_started;
static bool dump;            /* a crash record is in flash */
static esp_now_recv_cb_t recv_cb;
static struct { uint32_t freq, bits; } timers[4];
static struct { int gpio, timer, invert, configured; uint32_t duty; } chans[6];

/* ---------------- logging, time, sleep ---------------- */
static esp_reset_reason_t reset_reason;
esp_reset_reason_t esp_reset_reason(void) { return reset_reason; }

/* Task watchdog (task_wdt.c with CONFIG_ESP_TASK_WDT_PANIC): counts while the chip is awake, stands still in light sleep. */
static bool wdt_on, in_light_sleep;
static int64_t wdt_fed;
esp_err_t esp_task_wdt_add(void *task) { (void)task; wdt_on = true; wdt_fed = W->now_us(); return ESP_OK; }
esp_err_t esp_task_wdt_reset(void) { wdt_fed = W->now_us(); return wdt_on ? ESP_OK : ESP_ERR_INVALID_STATE; }

/* Every blocking call passes here: where a frozen program stops, and where a missed feed restarts the chip. */
static void wdt_check(int64_t t)
{
    bool frozen = W->frozen(U);
    int64_t due = wdt_fed + CONFIG_ESP_TASK_WDT_TIMEOUT_S * 1000000LL;
    if (wdt_on && !in_light_sleep && (frozen || t > due)) {
        W->wait_until(U, due);
        W->chip_reset(U);
        longjmp(reboot, 3);
    }
    while (frozen)          /* nobody watches: stuck until unplugged */
        W->wait_until(U, W->now_us() + 1000000);
}

static void wait_until(int64_t t)
{
    wdt_check(t);
    W->wait_until(U, t);
    if (W->browned_out(U))
        longjmp(reboot, 2);
    wdt_check(0);           /* frozen meanwhile */
}

/* What the real calls take (nothing else in the simulator uses up time). CPU: a turn of the main loop is a few hundred
 * software floating-point operations; 1 ms is a generous guess. */
#define LOOP_US 1000
#define SEND_US 150          /* esp_now_send: copy and queue */
#define ADC_US  40           /* one adc_oneshot_read */
#define LOG_US  100
static void busy(int64_t us) { wait_until(W->now_us() + us); }

void sim_log(char level, const char *tag, const char *fmt, ...)
{
    /* the USB console waits for a computer until 50 ms after the start, then drops what nobody reads */
    int64_t up = W->now_us() - boot_us;
    busy(!W->usb_host(U) && up < 50000 ? 50000 - up : LOG_US);
    char msg[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(msg, sizeof msg, fmt, ap);
    va_end(ap);
    W->log(U, level, tag, msg);
}

static int64_t uptime_us;   /* 0, or the scenario's "uptime": as if switched on that long ago */
int64_t esp_timer_get_time(void) { return W->now_us() - boot_us + uptime_us; }   /* restarts at 0 on every boot */
TickType_t xTaskGetTickCount(void) { return (TickType_t)((W->now_us() - boot_us) / 1000); }
void vTaskDelay(TickType_t t) { wait_until(W->now_us() + (int64_t)t * 1000); }

void vTaskDelayUntil(TickType_t *prev, TickType_t inc)
{
    static int64_t turn;     /* only the main loop uses this call */
    busy(LOOP_US);
    *prev += inc;            /* as FreeRTOS: after an overrun it does not wait until it has caught up with the clock */
    int64_t t = boot_us + (int64_t)*prev * 1000;
    if (t > W->now_us())
        wait_until(t);
    if (turn > boot_us && W->now_us() - turn < 1000000)
        W->loop_gap(U, (W->now_us() - turn) / 1000.0);
    turn = W->now_us();
}

esp_err_t esp_sleep_enable_timer_wakeup(uint64_t us) { sleep_timer_us = us; return ESP_OK; }
esp_sleep_wakeup_cause_t esp_sleep_get_wakeup_cause(void) { return cause; }

void esp_deep_sleep_start(void)
{
    wifi_started = false;
    W->radio_on(U, false, wifi_channel);
    W->deep_sleep(U, (int64_t)sleep_timer_us);
    longjmp(reboot, 1);
}

esp_err_t esp_light_sleep_start(void)
{
    W->light_sleep(U, true);
    in_light_sleep = true;
    W->wait_until(U, W->now_us() + (int64_t)sleep_timer_us);
    in_light_sleep = false;
    W->light_sleep(U, false);
    wdt_fed += (int64_t)sleep_timer_us;
    if (W->browned_out(U))
        longjmp(reboot, 2);
    wdt_check(0);
    return ESP_OK;
}

/* A restart clears the firmware's variables, except RTC_NOINIT_ATTR (the Makefile puts them in this section). */
#define CAT2(a, b) a##b
#define CAT(a, b) CAT2(a, b)
extern char CAT(__start_, FW_RAM)[], CAT(__stop_, FW_RAM)[];
static void ram_init(void)
{
    static char *fresh;
    size_t n = (size_t)(CAT(__stop_, FW_RAM) - CAT(__start_, FW_RAM));
    if (!fresh)
        memcpy(fresh = malloc(n), CAT(__start_, FW_RAM), n);
    else
        memcpy(CAT(__start_, FW_RAM), fresh, n);
}

void sim_unit_run(const world_api_t *w, int unit)
{
    W = w;
    U = unit;
    cause = ESP_SLEEP_WAKEUP_UNDEFINED;
    uptime_us = W->uptime_us(unit);
    reset_reason = ESP_RST_POWERON;
    ram_init();
    int why = setjmp(reboot);
    if (why >= 2) {
        ram_init();
        wifi_started = false;
        recv_cb = NULL;
    }
    if (why == 2) {
        reset_reason = ESP_RST_BROWNOUT;
        cause = ESP_SLEEP_WAKEUP_UNDEFINED;
        uptime_us = 0;
    } else if (why >= 3) {
        reset_reason = why == 3 ? ESP_RST_TASK_WDT : ESP_RST_SW;
        dump |= why == 3;
        cause = ESP_SLEEP_WAKEUP_UNDEFINED;
        uptime_us = 0;
    } else if (why) {
        reset_reason = ESP_RST_DEEPSLEEP;
        wait_until(W->now_us() + (int64_t)sleep_timer_us);
        cause = ESP_SLEEP_WAKEUP_TIMER;
        uptime_us = 0;
    }
    for (;;) {
        memset(timers, 0, sizeof timers);   /* peripherals reset on a (deep sleep) reboot */
        memset(chans, 0, sizeof chans);
        wdt_on = in_light_sleep = false;
        boot_us = W->now_us();
        wait_until(boot_us + 30000);   /* ROM + bootloader (skip-validate-in-deep-sleep): ~30 ms */
        boot_us = W->now_us() - 0;           /* esp_timer starts near 0 at app start */
        app_main();
        /* app_main never returns on the chip; if it did, idle */
        for (;;)
            wait_until(W->now_us() + 1000000);
    }
}

/* ---------------- FreeRTOS queue ---------------- */
typedef struct { uint32_t len, size, head, count; uint8_t *buf; } q_t;

QueueHandle_t xQueueCreate(uint32_t len, uint32_t size)
{
    q_t *q = calloc(1, sizeof *q);
    q->len = len; q->size = size; q->buf = calloc(len, size);
    return q;
}

BaseType_t xQueueReset(QueueHandle_t h) { ((q_t *)h)->count = 0; return pdTRUE; }

BaseType_t xQueueSend(QueueHandle_t h, const void *item, TickType_t ticks)
{
    (void)ticks;
    q_t *q = h;
    if (q->count == q->len)
        return pdFALSE;
    memcpy(q->buf + ((q->head + q->count) % q->len) * q->size, item, q->size);
    q->count++;
    return pdTRUE;
}

static void pump_radio(void)
{
    uint8_t buf[256];
    int n;
    static uint8_t src[6] = { 2, 0, 0, 0, 0, 0 };
    while (wifi_started && recv_cb && (n = W->radio_take(U, buf, sizeof buf)) >= 0) {
        esp_now_recv_info_t info = { .src_addr = src, .des_addr = NULL, .rx_ctrl = &(wifi_pkt_rx_ctrl_t){ .rssi = -45 } };
        recv_cb(&info, buf, n);   /* the Wi-Fi task's callback */
    }
}

BaseType_t xQueueReceive(QueueHandle_t h, void *item, TickType_t ticks)
{
    q_t *q = h;
    int64_t deadline = W->now_us() + (int64_t)ticks * 1000;
    for (;;) {
        pump_radio();
        if (q->count) {
            memcpy(item, q->buf + q->head * q->size, q->size);
            q->head = (q->head + 1) % q->len;
            q->count--;
            return pdTRUE;
        }
        if (W->now_us() >= deadline)
            return pdFALSE;
        wdt_check(deadline);
        W->wait_radio(U, deadline);
    }
}

/* ---------------- I2C ---------------- */
struct sim_i2c_bus { int x; };
struct sim_i2c_dev { uint16_t addr; uint32_t hz; };
static struct sim_i2c_bus the_bus;
static struct sim_i2c_dev the_dev[4];
static int n_dev;

esp_err_t i2c_new_master_bus(const i2c_master_bus_config_t *c, i2c_master_bus_handle_t *r) { (void)c; *r = &the_bus; return ESP_OK; }
esp_err_t i2c_master_bus_add_device(i2c_master_bus_handle_t b, const i2c_device_config_t *c, i2c_master_dev_handle_t *r)
{
    (void)b;
    int i = 0;
    while (i < n_dev && the_dev[i].addr != c->device_address) i++;   /* a reboot adds the same devices again */
    if (i == n_dev) n_dev++;
    the_dev[i].addr = c->device_address;
    the_dev[i].hz = c->scl_speed_hz;
    *r = &the_dev[i];
    return ESP_OK;
}

/* The time on the wires, and what i2c_master.c (ESP-IDF v5.3.6) does when they are stuck: the first transfer times out, the
 * next ones first try to free the bus with clock pulses, for up to 50 ms (I2C_CLR_BUS_TIMEOUT_MS). */
static esp_err_t i2c_go(i2c_master_dev_handle_t d, int bits, int to)
{
    static bool timed_out;
    int bus = W->bus(U);
    if (bus == 2 && timed_out) {
        W->bus_cleared(U);
        bus = 0;
        busy(100);
    }
    if (bus) {
        busy(timed_out ? 50000 : to * 1000);
        timed_out = true;
        return ESP_ERR_TIMEOUT;
    }
    timed_out = false;
    bool there = W->i2c_present(U, (uint8_t)d->addr);
    busy(60 + (there ? bits : 11) * 1000000LL / d->hz);   /* 60 us: driver and interrupts */
    return there ? ESP_OK : ESP_FAIL;                      /* NACK */
}

esp_err_t i2c_master_transmit(i2c_master_dev_handle_t d, const uint8_t *w, size_t n, int to)
{
    esp_err_t e = i2c_go(d, 2 + 9 * (int)(1 + n), to);
    if (e != ESP_OK)
        return e;
    if (d->addr == 0x40) {
        if (n == 3) W->ina_write(U, w[0], (uint16_t)(w[1] << 8 | w[2]));
    } else if (n >= 2)
        W->i2c_write(U, w[0], w[1]);
    return ESP_OK;
}

esp_err_t i2c_master_transmit_receive(i2c_master_dev_handle_t d, const uint8_t *w, size_t wn, uint8_t *r, size_t rn, int to)
{
    esp_err_t e = i2c_go(d, 3 + 9 * (int)(2 + wn + rn), to);
    if (e != ESP_OK)
        return e;
    if (d->addr == 0x40) {
        uint16_t v = W->ina_read(U, w[0]);
        r[0] = (uint8_t)(v >> 8);
        if (rn > 1) r[1] = (uint8_t)v;
    } else
        W->i2c_read(U, w[0], r, rn);
    return ESP_OK;
}

/* ---------------- GPIO, LEDC, ADC ---------------- */
esp_err_t gpio_config(const gpio_config_t *c) { (void)c; return ESP_OK; }
esp_err_t gpio_set_level(int g, uint32_t l) { W->gpio_set(U, g, (int)l); return ESP_OK; }
bool usb_serial_jtag_is_connected(void) { return W->usb_host(U); }


esp_err_t ledc_timer_config(const ledc_timer_config_t *c)
{
    timers[c->timer_num].freq = c->freq_hz;
    timers[c->timer_num].bits = (uint32_t)c->duty_resolution;
    return ESP_OK;
}

esp_err_t ledc_channel_config(const ledc_channel_config_t *c)
{
    chans[c->channel].gpio = c->gpio_num; chans[c->channel].timer = c->timer_sel;
    chans[c->channel].invert = c->flags.output_invert; chans[c->channel].duty = c->duty;
    chans[c->channel].configured = 1;
    ledc_update_duty(LEDC_LOW_SPEED_MODE, c->channel);
    return ESP_OK;
}

esp_err_t ledc_set_duty(ledc_mode_t m, ledc_channel_t ch, uint32_t duty)
{
    (void)m;
    if (!chans[ch].configured)
        return ESP_ERR_INVALID_STATE;   /* as the IDF: "LEDC is not initialized" */
    chans[ch].duty = duty;
    return ESP_OK;
}

esp_err_t ledc_update_duty(ledc_mode_t m, ledc_channel_t ch)
{
    (void)m;
    if (!chans[ch].configured)
        return ESP_ERR_INVALID_STATE;
    double frac = chans[ch].duty / (double)(1u << timers[chans[ch].timer].bits);
    if (chans[ch].invert)
        frac = 1.0 - frac;
    W->pwm(U, chans[ch].gpio, frac, timers[chans[ch].timer].freq);
    return ESP_OK;
}

struct sim_adc { int x; };
struct sim_cali { int x; };
static struct sim_adc the_adc;
static struct sim_cali the_cali;
esp_err_t adc_oneshot_new_unit(const adc_oneshot_unit_init_cfg_t *c, adc_oneshot_unit_handle_t *r) { (void)c; *r = &the_adc; return ESP_OK; }
esp_err_t adc_oneshot_config_channel(adc_oneshot_unit_handle_t h, adc_channel_t ch, const adc_oneshot_chan_cfg_t *c) { (void)h; (void)ch; (void)c; return ESP_OK; }
esp_err_t adc_oneshot_read(adc_oneshot_unit_handle_t h, adc_channel_t ch, int *raw)
{
    (void)h;
    busy(ADC_US);
    int mv = W->adc_mv(U, ch);
    *raw = mv > 2500 ? 4095 : mv * 4095 / 2500;   /* 12 dB attenuation: ~2.5 V full scale */
    return ESP_OK;
}
esp_err_t adc_cali_create_scheme_curve_fitting(const adc_cali_curve_fitting_config_t *c, adc_cali_handle_t *r) { (void)c; *r = &the_cali; return ESP_OK; }
esp_err_t adc_cali_raw_to_voltage(adc_cali_handle_t h, int raw, int *mv) { (void)h; *mv = raw * 2500 / 4095; return ESP_OK; }

/* ---------------- Wi-Fi / ESP-NOW ---------------- */
esp_err_t nvs_flash_init(void) { return ESP_OK; }
esp_err_t nvs_flash_erase(void) { return ESP_OK; }

/* flash: outlives every restart (this is not one of the firmware's variables) */
static struct { char key[16]; int32_t v; bool used; } flash[32];
static int flash_find(const char *key)
{
    for (int i = 0; i < 32; i++)
        if (flash[i].used && !strcmp(flash[i].key, key))
            return i;
    return -1;
}
esp_err_t nvs_open(const char *space, nvs_open_mode_t mode, nvs_handle_t *h) { (void)space; (void)mode; *h = 1; return ESP_OK; }
esp_err_t nvs_get_i32(nvs_handle_t h, const char *key, int32_t *v)
{
    (void)h;
    int i = flash_find(key);
    if (i < 0)
        return ESP_ERR_NVS_NOT_FOUND;
    *v = flash[i].v;
    return ESP_OK;
}
esp_err_t nvs_set_i32(nvs_handle_t h, const char *key, int32_t v)
{
    (void)h;
    int i = flash_find(key);
    if (strlen(key) > 15)
        return ESP_FAIL;
    for (int k = 0; i < 0 && k < 32; k++)
        if (!flash[k].used)
            i = k;
    snprintf(flash[i].key, sizeof flash[i].key, "%s", key);
    flash[i].used = true;
    flash[i].v = v;
    return ESP_OK;
}
esp_err_t nvs_erase_key(nvs_handle_t h, const char *key)
{
    (void)h;
    int i = flash_find(key);
    if (i < 0)
        return ESP_ERR_NVS_NOT_FOUND;
    flash[i].used = false;
    return ESP_OK;
}
esp_err_t nvs_commit(nvs_handle_t h) { (void)h; busy(50000); return ESP_OK; }   /* a flash sector: ~50 ms */
void nvs_close(nvs_handle_t h) { (void)h; }

esp_err_t esp_core_dump_image_check(void) { return dump ? ESP_OK : ESP_ERR_NOT_FOUND; }
esp_err_t esp_core_dump_image_erase(void) { bool was = dump; dump = false; busy(500000); return was ? ESP_OK : ESP_ERR_NOT_FOUND; }
esp_err_t esp_core_dump_get_panic_reason(char *b, size_t n) { snprintf(b, n, "Task watchdog got triggered"); return ESP_OK; }
esp_err_t esp_core_dump_get_summary(esp_core_dump_summary_t *s)
{
    *s = (esp_core_dump_summary_t){ .exc_task = "main", .exc_pc = 0x42001234, .ex_info = { .ra = 0x42005678 } };
    return ESP_OK;
}

/* the USB console, as the USB-serial-JTAG driver of ESP-IDF without interrupts */
ssize_t read(int fd, void *b, size_t n)
{
    (void)fd; (void)n;
    int c = W->usb_host(U) ? W->typed(U) : -1;
    if (c < 0)
        return -1;
    *(char *)b = (char)c;
    return 1;
}
ssize_t write(int fd, const void *b, size_t n)
{
    (void)fd;
    static char line[512];
    static size_t used;
    for (size_t i = 0; i < n; i++) {
        char c = ((const char *)b)[i];
        if (c != '\n' && used < sizeof line - 1)
            line[used++] = c;
        if (c == '\n') {
            line[used] = 0;
            used = 0;
            W->log(U, '>', "cli", line);
        }
    }
    busy((int64_t)n * 16);      /* 64 bytes a millisecond */
    return (ssize_t)n;
}
void esp_restart(void) { W->chip_reset(U); longjmp(reboot, 4); }
uint32_t esp_get_minimum_free_heap_size(void) { return 100000; }
uint32_t uxTaskGetStackHighWaterMark(void *task) { (void)task; return 4000; }
esp_err_t esp_netif_init(void) { return ESP_OK; }
esp_err_t esp_event_loop_create_default(void) { return ESP_OK; }
esp_err_t esp_read_mac(uint8_t *mac, esp_mac_type_t t) { (void)t; uint8_t m[6] = { 0x24, 0x58, 0x7c, 0, 0, (uint8_t)U }; memcpy(mac, m, 6); return ESP_OK; }
esp_err_t esp_wifi_init(const wifi_init_config_t *c) { (void)c; return ESP_OK; }
esp_err_t esp_wifi_set_storage(wifi_storage_t s) { (void)s; return ESP_OK; }
esp_err_t esp_wifi_set_mode(wifi_mode_t m) { (void)m; return ESP_OK; }
esp_err_t esp_wifi_set_protocol(wifi_interface_t i, uint8_t b) { (void)i; (void)b; return ESP_OK; }
esp_err_t esp_wifi_start(void)
{
    wait_until(W->now_us() + 35000);   /* RF init with stored calibration: ~35 ms */
    wifi_started = true;
    W->radio_on(U, true, wifi_channel);
    return ESP_OK;
}
esp_err_t esp_wifi_stop(void)
{
    wifi_started = false;
    W->radio_on(U, false, wifi_channel);
    return ESP_OK;
}
esp_err_t esp_wifi_set_channel(uint8_t p, wifi_second_chan_t s) { (void)s; wifi_channel = p; W->radio_on(U, wifi_started, p); return ESP_OK; }
esp_err_t esp_wifi_set_ps(wifi_ps_type_t t) { (void)t; return ESP_OK; }
esp_err_t esp_now_init(void) { return wifi_started ? ESP_OK : ESP_ERR_INVALID_STATE; }
esp_err_t esp_now_deinit(void) { return ESP_OK; }
esp_err_t esp_now_register_recv_cb(esp_now_recv_cb_t cb) { recv_cb = cb; return ESP_OK; }
esp_err_t esp_now_add_peer(const esp_now_peer_info_t *p) { (void)p; return ESP_OK; }
esp_err_t esp_now_send(const uint8_t *a, const uint8_t *d, size_t n)
{
    (void)a;
    if (!wifi_started)
        return ESP_ERR_INVALID_STATE;
    busy(SEND_US);
    W->radio_send(U, d, (int)n);
    return ESP_OK;
}
