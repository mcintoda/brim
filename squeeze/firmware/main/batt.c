#include "batt.h"

void batt_init(batt_t *b, int mv)
{
    *b = (batt_t){ .mv = mv, .low = mv < BATT_LOW_MV, .no_servo = mv < BATT_NO_SERVO_MV };
}

static int count(int n, bool below) { return below ? (n < BATT_N ? n + 1 : n) : 0; }

void batt_update(batt_t *b, int mv, bool settled)
{
    if (!settled && ++b->blind_n < BATT_MAX_BLIND)
        return;
    b->blind_n = 0;
    b->mv = mv;
    b->low_n = count(b->low_n, mv < BATT_LOW_MV);
    b->weak_n = count(b->weak_n, mv < BATT_NO_SERVO_MV);
    b->empty_n = count(b->empty_n, mv < BATT_EMPTY_MV);
    if (b->low_n >= BATT_N)
        b->low = true;
    else if (mv > BATT_LOW_MV + 50)
        b->low = false;
    if (b->weak_n >= BATT_N)
        b->no_servo = true;
    else if (mv > BATT_NO_SERVO_MV + 50)
        b->no_servo = false;
    b->empty = b->empty_n >= BATT_N;
}
