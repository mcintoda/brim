#include "settings.h"

#include <stdint.h>
#include <string.h>

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

/* Kconfig leaves out a switch that is off */
#ifndef CONFIG_SQZ_SERVO_REVERSE
#define CONFIG_SQZ_SERVO_REVERSE 0
#endif
#ifndef CONFIG_SQZ_STAY_AWAKE
#define CONFIG_SQZ_STAY_AWAKE 0
#endif
#ifndef CONFIG_SQZ_TRACE
#define CONFIG_SQZ_TRACE 0
#endif

static const char *TAG = "settings";
#define SPACE "squeeze"

/* stall_ma and yield_pa cannot be switched off from here */
const setting_info_t SETTINGS[SET_COUNT] = {
    [SET_SWELL] =     { "swell_deg",  CONFIG_SQZ_SWELL_DEG,       10,   90, "cam travel of a full squeeze" },
    [SET_REST] =      { "rest_deg",   CONFIG_SQZ_SERVO_REST_DEG,   0,   90, "servo angle with the plates in" },
    [SET_SERVO_MIN] = { "servo_min",  CONFIG_SQZ_SERVO_MIN_US,   400, 1200, "servo pulse at 0 deg, us" },
    [SET_SERVO_MAX] = { "servo_max",  CONFIG_SQZ_SERVO_MAX_US,  1800, 2600, "servo pulse at 180 deg, us" },
    [SET_REVERSE] =   { "reverse",    CONFIG_SQZ_SERVO_REVERSE,    0,    1, "servo turns the other way" },
    [SET_STALL] =     { "stall_ma",   CONFIG_SQZ_STALL_MA,       100,  800, "plates go back above this servo current" },
    [SET_YIELD] =     { "yield_pa",   CONFIG_SQZ_YIELD_PA,       300, 3000, "plates give way to a harder grip" },
    [SET_IDLE] =      { "idle_s",     CONFIG_SQZ_SESSION_IDLE_S,  10, 3600, "sleep after this long without a squeeze" },
    [SET_STAY] =      { "stay_awake", CONFIG_SQZ_STAY_AWAKE,       0,    1, "never sleep (most power banks need it)" },
    [SET_TRACE] =     { "trace",      CONFIG_SQZ_TRACE,            0,    1, "live readings, 5 a second" },
};

static int s_now[SET_COUNT], s_saved[SET_COUNT];
static bool s_ready;

static bool fits(setting_t id, long v) { return v == SETTINGS[id].def || (v >= SETTINGS[id].min && v <= SETTINGS[id].max); }

void settings_load(void)
{
    for (int i = 0; i < SET_COUNT; i++)
        s_now[i] = s_saved[i] = SETTINGS[i].def;
    s_ready = true;
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }
    nvs_handle_t h;
    if (nvs_open(SPACE, NVS_READONLY, &h) != ESP_OK)
        return;   /* nothing saved yet */
    for (int i = 0; i < SET_COUNT; i++) {
        int32_t v;
        if (nvs_get_i32(h, SETTINGS[i].name, &v) != ESP_OK)
            continue;
        if (!fits(i, v)) {
            ESP_LOGW(TAG, "saved %s = %ld is outside its limits: not used", SETTINGS[i].name, (long)v);
            continue;
        }
        s_now[i] = s_saved[i] = (int)v;
        ESP_LOGI(TAG, "%s = %ld (saved; the default is %d)", SETTINGS[i].name, (long)v, SETTINGS[i].def);
    }
    nvs_close(h);
}

int setting(setting_t id) { return s_ready ? s_now[id] : SETTINGS[id].def; }

int setting_find(const char *name)
{
    for (int i = 0; i < SET_COUNT; i++)
        if (!strcmp(name, SETTINGS[i].name))
            return i;
    return -1;
}

bool setting_change(setting_t id, long value)
{
    if (!fits(id, value))
        return false;
    s_now[id] = (int)value;
    return true;
}

void settings_default(void)
{
    for (int i = 0; i < SET_COUNT; i++)
        s_now[i] = SETTINGS[i].def;
}

bool settings_unsaved(void) { return memcmp(s_now, s_saved, sizeof s_now) != 0; }

bool settings_save(void)
{
    nvs_handle_t h;
    if (nvs_open(SPACE, NVS_READWRITE, &h) != ESP_OK)
        return false;
    bool ok = true;
    for (int i = 0; i < SET_COUNT; i++) {   /* a default is not stored: it may change with new firmware */
        esp_err_t e = s_now[i] == SETTINGS[i].def ? nvs_erase_key(h, SETTINGS[i].name) : nvs_set_i32(h, SETTINGS[i].name, s_now[i]);
        ok &= e == ESP_OK || (e == ESP_ERR_NVS_NOT_FOUND && s_now[i] == SETTINGS[i].def);
    }
    ok &= nvs_commit(h) == ESP_OK;
    nvs_close(h);
    if (ok)
        memcpy(s_saved, s_now, sizeof s_now);
    return ok;
}
