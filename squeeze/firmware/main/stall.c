#include "stall.h"

stall_cfg_t stall_default_cfg(float limit_ma)
{
    return (stall_cfg_t){ .limit_ma = limit_ma, .steady_s = 0.15f, .settle_s = 0.10f, .moving_s = 0.40f,
                          .retry_s = 1.0f, .retry_max_s = 30.0f, .good_s = 0.5f };
}

void stall_init(stall_t *s, const stall_cfg_t *cfg)
{
    *s = (stall_t){ .cfg = *cfg, .wait_s = cfg->retry_s };
}

bool stall_update(stall_t *s, float ma, bool moving, bool wanted, bool out, float dt_s)
{
    const stall_cfg_t *c = &s->cfg;
    const float eps = dt_s * 0.5f;   /* 7 x 0.02 s counts as 0.14 s whatever the rounding */

    if (s->tripped) {
        s->since_trip_s += dt_s;
        if (!wanted && s->since_trip_s >= s->wait_s - eps) {
            s->tripped = false;
            s->wait_s = s->wait_s * 2 < c->retry_max_s ? s->wait_s * 2 : c->retry_max_s;
        }
        return s->tripped;
    }
    s->since_move_s = moving ? 0.0f : s->since_move_s + dt_s;
    bool over = c->limit_ma > 0 && ma > c->limit_ma;
    if (!over) {
        s->over_s = s->still_over_s = 0.0f;
        s->out_s = out ? s->out_s + dt_s : 0.0f;
        if (s->out_s >= c->good_s)
            s->wait_s = c->retry_s;
        return false;
    }
    s->out_s = 0.0f;
    s->over_s += dt_s;
    if (s->since_move_s > c->settle_s - eps)
        s->still_over_s += dt_s;
    if (s->still_over_s >= c->steady_s - eps || s->over_s >= c->moving_s - eps) {
        s->tripped = true;
        s->since_trip_s = s->over_s = s->still_over_s = 0.0f;
    }
    return s->tripped;
}
