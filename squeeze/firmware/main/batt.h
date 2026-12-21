/* batt: decisions from the battery voltage that a servo push cannot trick.
 *
 * A stalled servo pulls ~1 A from the cell and drops it by 0.2-0.3 V for a moment. Samples taken under that load do not
 * count (the caller says when the voltage has settled), and every decision needs several samples in a row.
 * If the servo never rests, loaded samples count after BATT_MAX_BLIND of them.
 *
 * Pure C, host-tested.
 */
#pragma once
#include <stdbool.h>

#define BATT_LOW_MV      3500   /* red blink, LOW_BATT flag */
#define BATT_NO_SERVO_MV 3400   /* plates off, LED only (back on above +50 mV) */
#define BATT_EMPTY_MV    3300   /* deep sleep 60 s at a time, no radio, until charged */
#define BATT_N           3      /* samples in a row (1 s apart) before a decision */
#define BATT_MAX_BLIND   30

typedef struct {
    int mv;          /* last trusted sample */
    int low_n, weak_n, empty_n, blind_n;
    bool low, no_servo, empty;
} batt_t;

void batt_init(batt_t *b, int mv);
/* One sample. settled = the servo has been off or at rest long enough for the voltage to recover. */
void batt_update(batt_t *b, int mv, bool settled);
