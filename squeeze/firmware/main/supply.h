/* supply: decisions from the 5 V input that a servo push cannot trick.
 *
 * A stalled servo pulls ~1 A through the USB cable and drops the input by 0.2-0.5 V for a moment. Samples taken under that
 * load do not count (the caller says when the voltage has settled), and every decision needs several samples in a row.
 * If the servo never rests, loaded samples count after SUPPLY_MAX_BLIND of them.
 *
 * Pure C, host-tested.
 */
#pragma once
#include <stdbool.h>

#define SUPPLY_LOW_MV      4500   /* at rest a good source and cable give 4.75-5.25 V. Red blink, LOW_POWER flag */
#define SUPPLY_NO_SERVO_MV 4200   /* plates off, light only (back on above +50 mV) */
#define SUPPLY_N           3      /* samples in a row (1 s apart) before a decision */
#define SUPPLY_MAX_BLIND   30

typedef struct {
    int mv;          /* last trusted sample */
    int low_n, weak_n, blind_n;
    bool low, no_servo;
} supply_t;

void supply_init(supply_t *s, int mv);
/* One sample. settled = the servo has been off or at rest long enough for the voltage to recover. */
void supply_update(supply_t *s, int mv, bool settled);
