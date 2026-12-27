/* Settings that can be changed over USB (cli.c) and kept in flash. Defaults come from Kconfig. A saved value stays in use after
 * flashing new firmware; `defaults` + `save` forgets it. */
#pragma once
#include <stdbool.h>

typedef enum { SET_SWELL, SET_REST, SET_SERVO_MIN, SET_SERVO_MAX, SET_REVERSE, SET_STALL, SET_YIELD, SET_IDLE, SET_STAY,
               SET_TRACE, SET_COUNT } setting_t;

typedef struct {
    const char *name;   /* also the key in flash: 15 characters at most */
    int def, min, max;
    const char *help;
} setting_info_t;

extern const setting_info_t SETTINGS[SET_COUNT];

void settings_load(void);                         /* once, at start: also starts the flash storage Wi-Fi uses */
int setting(setting_t id);
int setting_find(const char *name);               /* -1 if there is none */
bool setting_change(setting_t id, long value);    /* false: outside its limits, nothing changed. Not saved yet */
void settings_default(void);                      /* all back to the defaults. Not saved yet */
bool settings_save(void);
bool settings_unsaved(void);
