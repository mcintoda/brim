/* stall: servo current -> "the servo is close to stalling, back off".
 *
 *  - A servo that cannot reach its angle draws far more current than one that holds or pushes. Above limit_ma for
 *    steady_s with the command standing still = near stall.
 *  - Starting and running fast draw that much too, so while the command moves (and settle_s after) it takes moving_s.
 *  - Once tripped it stays so until the partner's squeeze ends, and at least retry_s: no pushing again and again
 *    against the same hand. Each further trip without a good push in between doubles the wait (a jammed mechanism).
 *
 * Works without the pressure sensor. Pure C, host-tested.
 */
#pragma once
#include <stdbool.h>

typedef struct {
    float limit_ma;   /* 0 = never trips */
    float steady_s, settle_s, moving_s;
    float retry_s, retry_max_s;
    float good_s;     /* plates out this long without a trip = a good push */
} stall_cfg_t;

typedef struct {
    stall_cfg_t cfg;
    float over_s;     /* above the limit for this long */
    float still_over_s; /* ...of it with the command standing still */
    float since_move_s, since_trip_s, wait_s, out_s;
    bool tripped;
} stall_t;

stall_cfg_t stall_default_cfg(float limit_ma);
void stall_init(stall_t *s, const stall_cfg_t *cfg);

/* ma: servo current. moving: the commanded angle runs (not just wobbles). wanted: the partner is squeezing. out: plates off their stops.
 * Returns true while the plates must stay back. */
bool stall_update(stall_t *s, float ma, bool moving, bool wanted, bool out, float dt_s);
