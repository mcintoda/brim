/* Servo, LED and power: the small hardware pieces. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

void servo_init(void);
/* Sets the angle; switches its 5 V on when the plates must move and
 * down again 500 ms after they are back at rest (an idle MG90S still draws ~5 mA). */
void servo_set(float deg, bool at_rest, uint32_t now_ms);
void servo_off(void);

void led_init(void);
void led_rgb(uint32_t rgb, float brightness); /* rgb = 0xRRGGBB, brightness 0..1 */

void power_init(void);
int power_5v_mv(void);        /* the 5 V input, behind the cable and the fuse */
/* A frozen main loop restarts the chip: its pins let go, so the servo's 5 V goes off (SERVO_EN pull-down); the
 * restart then brings the plates in (plates_home). The calling task must feed it at least every CONFIG_ESP_TASK_WDT_TIMEOUT_S. */
void watchdog_start(void);
void watchdog_feed(void);

/* What the last crash left in flash (ESP-IDF core dump). `idf.py coredump-info` on the computer shows all of it. */
void crash_show(void);
void crash_clear(void);

/* The USB console. */
int usb_getc(void);                       /* one character, or -1: never waits */
void usb_write(const char *s, int n);

bool power_computer(void);    /* plugged into a computer (flashing / monitoring), not just a supply: stay awake */
