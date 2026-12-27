/* Host tests for the modules that talk to the chip: command line, saved settings, servo, LED, supply, both I2C chips, radio.
 * The ESP-IDF headers come from ../sim/shim; this file stands in for the functions behind them. make -C test */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>

#include "bmp581.h"
#include "board.h"
#include "cli.h"
#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_core_dump.h"
#include "esp_event.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_task_wdt.h"
#include "freertos/queue.h"
#include "hw.h"
#include "ina232.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "radio.h"
#include "sdkconfig.h"
#include "settings.h"

static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); fails++; } } while (0)
#define NEAR(a, b, tol) CHECK((double)(a) - (double)(b) <= (tol) && (double)(b) - (double)(a) <= (tol))

/* ================ stand-ins ================ */
static char logged[4096];
void sim_log(char level, const char *tag, const char *fmt, ...)
{
    (void)level; (void)tag;
    size_t n = strlen(logged);
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(logged + n, sizeof logged - n, fmt, ap);
    va_end(ap);
}

/* --- console: read() and write() are renamed in the Makefile --- */
static bool computer = true;
static char typed[1024], shown[8192];
static size_t typed_at;
bool usb_serial_jtag_is_connected(void) { return computer; }
ssize_t read(int fd, void *b, size_t n)
{
    (void)fd; (void)n;
    if (!typed[typed_at])
        return -1;
    *(char *)b = typed[typed_at++];
    return 1;
}
static int write_max = 1 << 20;   /* bytes taken per call */
ssize_t write(int fd, const void *b, size_t n)
{
    (void)fd;
    size_t u = strlen(shown);
    n = n < (size_t)write_max ? n : (size_t)write_max;
    if (u + n < sizeof shown) { memcpy(shown + u, b, n); shown[u + n] = 0; }
    return (ssize_t)n;
}

/* --- flash --- */
static struct { char key[16]; int32_t v; bool used; } flash[16];
static bool nvs_broken, nvs_empty;
static int commits;
static int slot(const char *key) { for (int i = 0; i < 16; i++) if (flash[i].used && !strcmp(flash[i].key, key)) return i; return -1; }
esp_err_t nvs_flash_init(void) { return ESP_OK; }
esp_err_t nvs_flash_erase(void) { return ESP_OK; }
esp_err_t nvs_open(const char *s, nvs_open_mode_t m, nvs_handle_t *h)
{
    (void)s;
    if (nvs_broken) return ESP_FAIL;
    if (nvs_empty && m == NVS_READONLY) return ESP_ERR_NVS_NOT_FOUND;   /* nothing was ever saved */
    *h = 7;
    return ESP_OK;
}
esp_err_t nvs_get_i32(nvs_handle_t h, const char *key, int32_t *v)
{
    CHECK(h == 7);
    int i = slot(key);
    if (i < 0) return ESP_ERR_NVS_NOT_FOUND;
    *v = flash[i].v;
    return ESP_OK;
}
esp_err_t nvs_set_i32(nvs_handle_t h, const char *key, int32_t v)
{
    CHECK(h == 7 && strlen(key) <= 15);
    int i = slot(key);
    for (int k = 0; i < 0; k++) if (!flash[k].used) i = k;
    snprintf(flash[i].key, sizeof flash[i].key, "%.15s", key);
    flash[i].v = v;
    flash[i].used = true;
    return ESP_OK;
}
esp_err_t nvs_erase_key(nvs_handle_t h, const char *key) { (void)h; int i = slot(key); if (i < 0) return ESP_ERR_NVS_NOT_FOUND; flash[i].used = false; return ESP_OK; }
esp_err_t nvs_commit(nvs_handle_t h) { (void)h; commits++; return ESP_OK; }
void nvs_close(nvs_handle_t h) { (void)h; }

/* --- crash record --- */
static bool dump;
esp_err_t esp_core_dump_image_check(void) { return dump ? ESP_OK : ESP_ERR_NOT_FOUND; }
esp_err_t esp_core_dump_image_erase(void) { bool was = dump; dump = false; return was ? ESP_OK : ESP_ERR_NOT_FOUND; }
esp_err_t esp_core_dump_get_panic_reason(char *b, size_t n) { snprintf(b, n, "Load access fault"); return ESP_OK; }
esp_err_t esp_core_dump_get_summary(esp_core_dump_summary_t *s)
{
    *s = (esp_core_dump_summary_t){ .exc_task = "main", .exc_pc = 0x42001234, .ex_info = { .mcause = 5, .ra = 0x42005678 } };
    return ESP_OK;
}

/* --- pins, PWM, ADC --- */
static int level[22], raw_adc;
static uint32_t duty_set[8], duty[8];
static bool cali_fails;
static uint32_t duty_at_power_on;    /* what the servo was told when its 5 V came on */
esp_err_t gpio_config(const gpio_config_t *c) { (void)c; return ESP_OK; }
esp_err_t gpio_set_level(int pin, uint32_t l) { if (pin == PIN_SERVO_EN && l && !level[pin]) duty_at_power_on = duty[0]; level[pin] = (int)l; return ESP_OK; }
esp_err_t ledc_timer_config(const ledc_timer_config_t *c) { (void)c; return ESP_OK; }
esp_err_t ledc_channel_config(const ledc_channel_config_t *c) { duty[c->channel] = c->duty; return ESP_OK; }
esp_err_t ledc_set_duty(ledc_mode_t m, ledc_channel_t c, uint32_t d) { (void)m; duty_set[c] = d; return ESP_OK; }
esp_err_t ledc_update_duty(ledc_mode_t m, ledc_channel_t c) { (void)m; duty[c] = duty_set[c]; return ESP_OK; }
esp_err_t adc_oneshot_new_unit(const adc_oneshot_unit_init_cfg_t *c, adc_oneshot_unit_handle_t *r) { (void)c; *r = (adc_oneshot_unit_handle_t)&raw_adc; return ESP_OK; }
esp_err_t adc_oneshot_config_channel(adc_oneshot_unit_handle_t h, adc_channel_t c, const adc_oneshot_chan_cfg_t *k) { (void)h; (void)c; (void)k; return ESP_OK; }
esp_err_t adc_oneshot_read(adc_oneshot_unit_handle_t h, adc_channel_t c, int *raw) { (void)h; (void)c; *raw = raw_adc; return ESP_OK; }
esp_err_t adc_cali_create_scheme_curve_fitting(const adc_cali_curve_fitting_config_t *c, adc_cali_handle_t *r) { (void)c; if (cali_fails) return ESP_FAIL; *r = (adc_cali_handle_t)&raw_adc; return ESP_OK; }
esp_err_t adc_cali_raw_to_voltage(adc_cali_handle_t h, int raw, int *mv) { (void)h; *mv = raw; return ESP_OK; }
esp_err_t esp_task_wdt_add(void *t) { (void)t; return ESP_OK; }
esp_err_t esp_task_wdt_reset(void) { return ESP_OK; }

/* --- I2C: two chips with registers --- */
static uint8_t bmp[256];
static uint16_t ina[256];
static bool bmp_gone, ina_gone;
static int forced_polls;     /* the forced sample is ready after this many looks */
static uint8_t modes[16];    /* every mode the pressure sensor was put in */
static int nmodes;
static struct { uint16_t addr; } devs[2];
static int ndev;
void vTaskDelay(TickType_t t) { (void)t; }
esp_err_t i2c_new_master_bus(const i2c_master_bus_config_t *c, i2c_master_bus_handle_t *r) { CHECK(c->sda_io_num == PIN_SDA && c->scl_io_num == PIN_SCL); *r = (i2c_master_bus_handle_t)&ndev; return ESP_OK; }
esp_err_t i2c_master_bus_add_device(i2c_master_bus_handle_t b, const i2c_device_config_t *c, i2c_master_dev_handle_t *r)
{
    (void)b;
    CHECK(c->scl_speed_hz == I2C_HZ);
    devs[ndev].addr = c->device_address;
    *r = (i2c_master_dev_handle_t)&devs[ndev++];
    return ESP_OK;
}
static bool is_bmp(i2c_master_dev_handle_t d) { return ((typeof(&devs[0]))d)->addr == BMP581_ADDR; }
esp_err_t i2c_master_transmit(i2c_master_dev_handle_t d, const uint8_t *w, size_t n, int ms)
{
    CHECK(ms > 0);
    if (is_bmp(d)) {
        if (bmp_gone) return ESP_ERR_TIMEOUT;
        CHECK(n == 2);
        if (w[0] == 0x7E) return ESP_FAIL;       /* reset: the byte is not acknowledged */
        bmp[w[0]] = w[1];
        if (w[0] == 0x37 && nmodes < 16) modes[nmodes++] = w[1] & 3;
        return ESP_OK;
    }
    if (ina_gone) return ESP_ERR_TIMEOUT;
    CHECK(n == 3);
    ina[w[0]] = (uint16_t)(w[1] << 8 | w[2]);
    return ESP_OK;
}
esp_err_t i2c_master_transmit_receive(i2c_master_dev_handle_t d, const uint8_t *w, size_t wn, uint8_t *r, size_t rn, int ms)
{
    CHECK(ms > 0 && wn == 1);
    if (is_bmp(d)) {
        if (bmp_gone) return ESP_ERR_TIMEOUT;
        if (w[0] == 0x37 && (bmp[0x37] & 3) == 2 && forced_polls-- <= 0) bmp[0x37] &= 0xFC;
        for (size_t i = 0; i < rn; i++) r[i] = bmp[w[0] + i];
        return ESP_OK;
    }
    if (ina_gone) return ESP_ERR_TIMEOUT;
    CHECK(rn == 2);
    r[0] = (uint8_t)(ina[w[0]] >> 8);
    r[1] = (uint8_t)ina[w[0]];
    return ESP_OK;
}

/* --- radio --- */
static struct { uint8_t b[16][sizeof(sq_msg_t)]; int n; } queue;
QueueHandle_t xQueueCreate(uint32_t len, uint32_t size) { CHECK(len == 16 && size == sizeof(sq_msg_t)); return &queue; }
BaseType_t xQueueReset(QueueHandle_t q) { (void)q; queue.n = 0; return pdTRUE; }
BaseType_t xQueueSend(QueueHandle_t q, const void *i, TickType_t t) { (void)q; (void)t; if (queue.n == 16) return pdFALSE; memcpy(queue.b[queue.n++], i, sizeof(sq_msg_t)); return pdTRUE; }
BaseType_t xQueueReceive(QueueHandle_t q, void *i, TickType_t t)
{
    (void)q; (void)t;
    if (!queue.n) return pdFALSE;
    memcpy(i, queue.b[0], sizeof(sq_msg_t));
    memmove(queue.b[0], queue.b[1], sizeof(sq_msg_t) * (size_t)--queue.n);
    return pdTRUE;
}
static esp_now_recv_cb_t on_air;
static uint8_t sent[SQ_PKT_MAX];
static size_t sent_n;
static int nsent, wifi;
esp_err_t esp_netif_init(void) { return ESP_OK; }
esp_err_t esp_event_loop_create_default(void) { return ESP_OK; }
esp_err_t esp_wifi_init(const wifi_init_config_t *c) { (void)c; return ESP_OK; }
esp_err_t esp_wifi_set_storage(wifi_storage_t s) { CHECK(s == WIFI_STORAGE_RAM); return ESP_OK; }
esp_err_t esp_wifi_set_mode(wifi_mode_t m) { (void)m; return ESP_OK; }
esp_err_t esp_wifi_start(void) { wifi = 1; return ESP_OK; }
esp_err_t esp_wifi_stop(void) { wifi = 0; return ESP_OK; }
esp_err_t esp_wifi_set_channel(uint8_t c, wifi_second_chan_t s) { (void)s; CHECK(c == CONFIG_SQZ_CHANNEL); return ESP_OK; }
esp_err_t esp_wifi_set_ps(wifi_ps_type_t t) { (void)t; return ESP_OK; }
esp_err_t esp_now_init(void) { return ESP_OK; }
esp_err_t esp_now_deinit(void) { return ESP_OK; }
esp_err_t esp_now_register_recv_cb(esp_now_recv_cb_t cb) { on_air = cb; return ESP_OK; }
esp_err_t esp_now_add_peer(const esp_now_peer_info_t *p) { (void)p; return ESP_OK; }
esp_err_t esp_now_send(const uint8_t *a, const uint8_t *d, size_t n) { (void)a; CHECK(wifi && n <= sizeof sent); memcpy(sent, d, n); sent_n = n; nsent++; return ESP_OK; }
esp_err_t esp_read_mac(uint8_t *m, esp_mac_type_t t) { (void)t; memset(m, 1, 6); return ESP_OK; }

/* ================ command line ================ */
static cli_req_t rq;
/* type this, run turns until it is all read, return what appeared */
static const char *type(const char *s, uint32_t now)
{
    snprintf(typed, sizeof typed, "%s", s);
    typed_at = 0;
    shown[0] = 0;
    for (int i = 0; i < 40; i++)
        cli_poll(&rq, now);
    CHECK(!typed[typed_at]);
    return shown;
}
#define SAYS(line, text) CHECK(strstr(type(line, 1000), text))

static void test_cli(void)
{
    /* no computer: nothing is read, nothing is shown, and a half-typed line is forgotten */
    computer = false;
    rq = (cli_req_t){ 0 };
    snprintf(typed, sizeof typed, "reboot\n");
    typed_at = 0; shown[0] = 0;
    cli_poll(&rq, 0);
    CHECK(!rq.restart && typed_at == 0 && !shown[0]);
    computer = true;
    CHECK(strstr(type("", 0), "type help"));
    type("reb", 0);
    computer = false; cli_poll(&rq, 0); computer = true;
    CHECK(strstr(type("oot\n", 0), "no such command") && !rq.restart);

    /* help names every command, and each line comes through whole */
    const char *h = type("help\n", 0);
    static const char *all[] = { "status", "servo", "push", "squeeze", "led", "trace", "set", "save", "defaults", "crash", "selftest", "reboot", "freeze" };
    for (size_t i = 0; i < sizeof all / sizeof *all; i++) CHECK(strstr(h, all[i]));
    CHECK(strstr(h, "built-in values (then save)\n") && strstr(h, "after 3 s\n"));

    /* typing: echo, backspace, Ctrl-U, CR, CRLF, tabs, arrow keys, a lone Esc before Enter */
    CHECK(!strncmp(type("reboox\bt\r", 0), "reboox\b \bt\n", 11) && rq.restart && !rq.selftest);
    rq.restart = false;
    type("\b\b\x7f", 0);
    type("reboot\x15" "selftest\r\n", 0);
    CHECK(rq.restart && rq.selftest);
    rq = (cli_req_t){ 0 };
    type("  \t servo\t80 \n", 1000);
    CHECK(rq.servo && rq.servo_deg == 80 && rq.servo_until == 1000 + CLI_SERVO_MS);
    type("servo off\x1b[A\x1b[1;5D\n", 0);
    CHECK(!rq.servo);
    type("freeze\x1b\n", 0);
    CHECK(rq.freeze);
    type("servo 60\n", 0);                      /* ...and that Esc does not eat the next command */
    CHECK(rq.servo_deg == 60);
    rq = (cli_req_t){ 0 };

    /* a long line is refused whole, and the next one works */
    char big[200];
    memset(big, 'a', sizeof big); memcpy(big, "reboot ", 7); strcpy(big + 150, "\n");
    SAYS(big, "too long");
    CHECK(!rq.restart);
    SAYS("1 2 3 4 5\n", "too many words");
    SAYS("\n\n", "> ");

    /* two commands at once: one per turn, so that the loop can carry out the first */
    snprintf(typed, sizeof typed, "push\nservo 50\n");
    typed_at = 0;
    cli_poll(&rq, 0);
    CHECK(rq.push_ms == 800 && rq.push_pct == 100 && !rq.servo);
    cli_poll(&rq, 0);
    CHECK(rq.servo);
    rq = (cli_req_t){ 0 };

    /* limits and nonsense */
    static const char *bad[] = { "servo", "servo 44", "servo 136", "servo 80x", "servo -1", "servo 99999999999999999999", "push 9", "push 101", "push 50 99", "push 50 4001",
                                 "push x", "squeeze 99", "squeeze 4001", "squeeze 800 3001", "squeeze 800 -5", "led", "led 12345", "led 1234567", "led 0x1234", "led -12345", "led GG0000", "Servo 80" };
    for (size_t i = 0; i < sizeof bad / sizeof *bad; i++) {
        char l[80];
        snprintf(l, sizeof l, "%s\n", bad[i]);
        rq = (cli_req_t){ 0 };
        type(l, 0);
        cli_req_t none = { 0 };
        if (memcmp(&rq, &none, sizeof rq)) { printf("FAIL: '%s' was accepted\n", bad[i]); fails++; }
    }
    type("servo 45\n", 0); CHECK(rq.servo);
    type("servo 135\n", 0); CHECK(rq.servo_deg == 135);
    type("push 60 700\n", 0); CHECK(rq.push_pct == 60 && rq.push_ms == 700);
    type("squeeze\n", 5000); CHECK(rq.squeeze_until == 5800 && rq.squeeze_pa == 1200);
    type("led ff8000\n", 5000); CHECK(rq.led && rq.led_rgb == 0xFF8000 && rq.led_until == 15000);
    type("led off\n", 0); CHECK(!rq.led);
    type("status\n", 0); CHECK(rq.status);

    /* crash record; flash is not written while the plates are out */
    rq = (cli_req_t){ 0 };
    SAYS("crash\n", "no crash is stored");
    dump = true;
    SAYS("crash\n", "Load access fault");
    SAYS("crash\n", "task main at 0x42001234, called from 0x42005678 (cause 5)");
    SAYS("crash foo\n", "crash clear");
    rq.plates_out = true;
    int c0 = commits;
    SAYS("crash clear\n", "not while the plates are out");
    SAYS("save\n", "not while the plates are out");
    CHECK(dump && commits == c0);
    rq.plates_out = false;
    SAYS("crash clear\n", "cleared");
    CHECK(!dump);

    /* a console that takes a few bytes at a time, or none */
    write_max = 3;
    CHECK(strstr(type("help\n", 0), "after 3 s\n"));
    write_max = 0;
    type("help\n", 0);
    write_max = 1 << 20;
}

/* ================ settings ================ */
static void test_settings(void)
{
    nvs_empty = true;
    settings_load();
    nvs_empty = false;
    for (int i = 0; i < SET_COUNT; i++) {
        const setting_info_t *s = &SETTINGS[i];
        CHECK(s->name && strlen(s->name) <= 15 && s->help && setting(i) == s->def && s->min < s->max);
        CHECK(s->def >= s->min && s->def <= s->max && setting_find(s->name) == i);
        CHECK(setting_change(i, s->min) && setting_change(i, s->max) && !setting_change(i, (long)s->max + 1) && !setting_change(i, (long)s->min - 1));
        CHECK(setting(i) == s->max);
    }
    CHECK(SETTINGS[SET_STALL].min > 0 && SETTINGS[SET_YIELD].min > 0);     /* protection cannot be switched off */
    CHECK(SETTINGS[SET_SERVO_MIN].max < SETTINGS[SET_SERVO_MAX].min);      /* ends can never cross */
    CHECK(SETTINGS[SET_REST].max + SETTINGS[SET_SWELL].max <= 180);
    settings_default();
    CHECK(!settings_unsaved());

    SAYS("set stall_ma 350\n", "not saved yet");
    CHECK(setting(SET_STALL) == 350 && settings_unsaved());
    SAYS("set\n", "not saved\n");
    SAYS("set stall_ma\n", "  350   100..800");
    SAYS("set stall_ma 0\n", "takes 100 to 800");
    SAYS("set stall_ma 1e3\n", "takes 100 to 800");
    SAYS("set nope 3\n", "no setting is called nope");
    type("trace on\n", 0);
    CHECK(setting(SET_TRACE) == 1);
    SAYS("save\n", "saved\n");
    CHECK(slot("stall_ma") >= 0 && slot("trace") >= 0 && slot("rest_deg") < 0);   /* defaults are not stored */
    settings_default();                 /* not saved: a restart brings the saved values back */
    settings_load();
    CHECK(setting(SET_STALL) == 350 && setting(SET_TRACE) == 1 && !settings_unsaved());

    /* a stored value that new firmware no longer allows is ignored, the others still count */
    flash[slot("stall_ma")].v = 5;
    logged[0] = 0;
    settings_load();
    CHECK(setting(SET_STALL) == SETTINGS[SET_STALL].def && setting(SET_TRACE) == 1 && strstr(logged, "not used"));
    type("defaults\n", 0);
    SAYS("save\n", "saved\n");
    CHECK(slot("stall_ma") < 0 && slot("trace") < 0);

    nvs_broken = true;                  /* no storage: defaults, and it says so */
    SAYS("save\n", "NOT saved");
    settings_load();
    CHECK(setting(SET_REST) == SETTINGS[SET_REST].def);
    nvs_broken = false;
}

/* ================ servo, LED, supply ================ */
static uint32_t us(float t) { return (uint32_t)(t * 16384 / 20000 + 0.5f); }

static void test_hw(void)
{
    servo_off();                                /* before servo_init: does nothing */
    servo_init();
    CHECK(!level[PIN_SERVO_EN] && duty[0] == 0);
    servo_set(45, true, 0);
    CHECK(!level[PIN_SERVO_EN] && duty[0] == 0);                /* at rest it stays off */
    servo_set(90, false, 1000);
    CHECK(level[PIN_SERVO_EN] && duty_at_power_on == us(975));  /* told "rest" before its power comes on */
    CHECK(duty[0] == us(1450));
    servo_set(-20, false, 1000); CHECK(duty[0] == us(500));     /* never past the ends */
    servo_set(300, false, 1000); CHECK(duty[0] == us(2400));
    setting_change(SET_REVERSE, 1);
    servo_set(45, false, 1000); CHECK(duty[0] == us(1925));
    setting_change(SET_REVERSE, 0);
    setting_change(SET_SERVO_MIN, 1000);
    servo_set(0, false, 0xFFFFFF00u); CHECK(duty[0] == us(1000));
    settings_default();
    servo_set(45, true, 0xFFFFFF00u + 500); CHECK(level[PIN_SERVO_EN]);    /* 0.5 s at rest, across the clock's wrap */
    servo_set(45, true, 0xFFFFFF00u + 501); CHECK(!level[PIN_SERVO_EN] && duty[0] == 0);

    led_init();
    led_rgb(0xFF8000, 1);
    CHECK(duty[1] == 1023 && duty[3] == 0); NEAR(duty[2], 513, 1);
    led_rgb(0xFF8000, 0.2f);                    /* dimmer, the same color */
    NEAR((float)duty[2] / duty[1], 128 / 255.0, 0.01); CHECK(duty[1] > 50 && duty[1] < 90);
    led_rgb(0xFFFFFF, 7); CHECK(duty[1] == 1023);
    led_rgb(0xFFFFFF, -1); CHECK(duty[1] == 0 && duty[2] == 0 && duty[3] == 0);

    CHECK(power_5v_mv() == 0);                  /* before power_init */
    power_init();
    raw_adc = 1795; NEAR(power_5v_mv(), 5000, 3);
    raw_adc = 0; CHECK(power_5v_mv() == 0);
    cali_fails = true;                          /* no calibration in the chip: about right */
    power_init();
    raw_adc = 2940; NEAR(power_5v_mv(), 5000, 5);
    cali_fails = false;
}

/* ================ the two I2C chips ================ */
static void test_i2c(void)
{
    float v = -1;
    CHECK(ina232_init() != ESP_OK && ina232_read(&v) != ESP_OK && v == -1);   /* the bus is not up yet */
    bmp_gone = true;
    CHECK(bmp581_init() != ESP_OK);
    bmp_gone = false;
    bmp[0x01] = 0x33; CHECK(bmp581_init() == ESP_ERR_NOT_FOUND);
    bmp[0x01] = 0x50;
    bmp[0x28] = 0; CHECK(bmp581_init() == ESP_ERR_INVALID_STATE);
    bmp[0x28] = 0x06; CHECK(bmp581_init() == ESP_ERR_INVALID_STATE);
    bmp[0x28] = 0x02; CHECK(bmp581_init() == ESP_OK);
    CHECK(ndev == 1);                           /* trying again does not add it twice */

    nmodes = 0;
    CHECK(bmp581_start_stream() == ESP_OK && nmodes == 2 && modes[0] == 0 && modes[1] == 1);   /* through standby */
    CHECK(bmp[0x37] & 0x80);                    /* deep standby off */
    uint32_t raw = 101325 * 64 + 16;            /* 101325.25 Pa, low byte first */
    bmp[0x20] = (uint8_t)raw; bmp[0x21] = (uint8_t)(raw >> 8); bmp[0x22] = (uint8_t)(raw >> 16);
    CHECK(bmp581_read(&v) == ESP_OK); NEAR(v, 101325.25, 0.01);
    forced_polls = 3; v = 0;
    CHECK(bmp581_one_shot(&v) == ESP_OK); NEAR(v, 101325.25, 0.01);
    forced_polls = 1000;
    CHECK(bmp581_one_shot(&v) == ESP_ERR_TIMEOUT);
    bmp_gone = true;
    v = 5; CHECK(bmp581_read(&v) != ESP_OK && v == 5);

    ina[0x3E] = 0x1234; CHECK(ina232_init() == ESP_ERR_NOT_FOUND);
    ina[0x3E] = 0x5449; CHECK(ina232_init() == ESP_OK && ndev == 2);
    CHECK((ina[0] & 7) == 0);                   /* off until it is needed */
    CHECK(ina232_start() == ESP_OK && (ina[0] & 7) == 5);
    ina[1] = 8000; CHECK(ina232_read(&v) == ESP_OK); NEAR(v, 400, 0.01);       /* 20 mV over 50 mohm */
    ina[1] = (uint16_t)-80; CHECK(ina232_read(&v) == ESP_OK); NEAR(v, -4, 0.01);
    ina_gone = true;
    v = 5; CHECK(ina232_read(&v) != ESP_OK && v == 5);
}

/* ================ radio ================ */
static void air(uint8_t type, uint16_t seq, const char *secret, int rssi)
{
    uint8_t b[SQ_PKT_MAX];
    sq_msg_t m = { .type = type, .seq = seq, .level = 9 };
    size_t n = sq_pack(b, sq_pair_id(secret), &m);
    esp_now_recv_info_t info = { .rx_ctrl = &(wifi_pkt_rx_ctrl_t){ .rssi = rssi } };
    on_air(&info, b, (int)n);
}

static void test_radio(void)
{
    const char *us = CONFIG_SQZ_PAIR_SECRET;
    sq_msg_t m;
    int rssi;
    uint32_t frames;
    radio_send(SQ_HEARTBEAT, 0, 0); CHECK(nsent == 0);          /* off: nothing goes out */
    radio_resume();                                             /* starts it the first time */
    CHECK(wifi);
    radio_send(SQ_LEVEL, 200, SQ_FLAG_LOW_POWER);
    CHECK(nsent == 1 && sq_unpack(sent, sent_n, sq_pair_id(us), &m) && m.level == 200 && m.seq == 1);
    uint8_t big[200] = { 1, 2, 3 };
    radio_send_data(SQ_PATTERN, 0, big, 200);                   /* too long: cut, not overflowed */
    CHECK(sent_n == SQ_PKT_MAX && sq_unpack(sent, sent_n, sq_pair_id(us), &m) && m.seq == 2 && m.data[2] == 3);

    air(SQ_LEVEL, 10, us, -60);
    air(SQ_LEVEL, 10, us, -60);                                 /* twice */
    air(SQ_LEVEL, 9, us, -60);                                  /* late */
    air(SQ_LEVEL, 11, "somebody else", -20);
    air(SQ_LEVEL, 12, us, -70);
    CHECK(radio_recv(&m, 0) && m.seq == 10 && radio_recv(&m, 0) && m.seq == 12 && !radio_recv(&m, 0));
    radio_info(&rssi, &frames);
    CHECK(rssi == -70 && frames == 4);                          /* a stranger's frame counts for nothing */
    esp_now_recv_info_t none = { 0 };
    on_air(&none, sent, -1);
    on_air(&none, sent, 3);                                     /* rubbish, and no signal strength */
    CHECK(!radio_recv(&m, 0));

    /* the partner restarts and counts from 1 again: its WAKE makes the small numbers count */
    air(SQ_LEVEL, 1, us, 0); CHECK(!radio_recv(&m, 0));
    air(SQ_WAKE, 1, us, 0); air(SQ_LEVEL, 2, us, 0);
    CHECK(radio_recv(&m, 0) && m.type == SQ_WAKE && radio_recv(&m, 0) && m.seq == 2);

    air(SQ_HEARTBEAT, 3, us, 0);
    radio_pause(); CHECK(!wifi);
    radio_pause();
    radio_resume(); CHECK(wifi);
    CHECK(!radio_recv(&m, 0));                                  /* nothing left over from before the sleep */
    air(SQ_LEVEL, 1, us, 0); CHECK(radio_recv(&m, 0));          /* and any number is accepted first */
    for (uint16_t i = 0; i < 40; i++) air(SQ_LEVEL, (uint16_t)(100 + i), us, 0);     /* the queue overflows quietly */
    int n = 0;
    while (radio_recv(&m, 0)) n++;
    CHECK(n == 16);
}

int main(void)
{
    test_settings();
    test_cli();
    test_hw();
    test_i2c();
    test_radio();
    if (fails) {
        printf("%d check(s) failed\n", fails);
        return 1;
    }
    printf("all chip-side tests passed\n");
    return 0;
}
