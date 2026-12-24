#include "supply.h"

void supply_init(supply_t *s, int mv)
{
    *s = (supply_t){ .mv = mv, .low = mv < SUPPLY_LOW_MV, .no_servo = mv < SUPPLY_NO_SERVO_MV };
}

static int count(int n, bool below) { return below ? (n < SUPPLY_N ? n + 1 : n) : 0; }

void supply_update(supply_t *s, int mv, bool settled)
{
    if (!settled && ++s->blind_n < SUPPLY_MAX_BLIND)
        return;
    s->blind_n = 0;
    s->mv = mv;
    s->low_n = count(s->low_n, mv < SUPPLY_LOW_MV);
    s->weak_n = count(s->weak_n, mv < SUPPLY_NO_SERVO_MV);
    if (s->low_n >= SUPPLY_N)
        s->low = true;
    else if (mv > SUPPLY_LOW_MV + 50)
        s->low = false;
    if (s->weak_n >= SUPPLY_N)
        s->no_servo = true;
    else if (mv > SUPPLY_NO_SERVO_MV + 50)
        s->no_servo = false;
}
