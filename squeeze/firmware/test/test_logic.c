/* Host tests for the pure modules: make -C test */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "grip.h"
#include "pattern.h"
#include "proto.h"
#include "shaper.h"
#include "stall.h"
#include "supply.h"
#include "turn.h"

static int fails;
#define CHECK(c)                                                       \
    do {                                                               \
        if (!(c)) {                                                    \
            printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);        \
            fails++;                                                   \
        }                                                              \
    } while (0)
#define NEAR(a, b, tol) CHECK(fabsf((float)(a) - (float)(b)) <= (tol))

static const float DT = 0.02f; /* 50 Hz */
static const float P0 = 101325.0f;

/* Run n samples at pressure p; return the last level. */
static float run(grip_t *g, float p, int n, bool masked)
{
    float l = 0;
    for (int i = 0; i < n; i++)
        l = grip_update(g, p, DT, masked);
    return l;
}

static void test_grip(void)
{
    grip_cfg_t c = grip_default_cfg();
    grip_t g;
    grip_init(&g, &c);

    CHECK(run(&g, P0, 100, false) == 0.0f);
    NEAR(g.baseline, P0, 0.1f);

    /* A small noise-level bump is not a squeeze. */
    CHECK(run(&g, P0 + 60, 5, false) == 0.0f);
    CHECK(!g.active);
    run(&g, P0, 200, false);

    /* A 2 kPa squeeze: active, level rises to 1 as it becomes full scale. */
    float l = run(&g, P0 + 2000, 10, false);
    CHECK(g.active);
    NEAR(l, 1.0f, 1e-4f);
    NEAR(g.range, 2000, 1);
    /* Half that, soon after: about half scale. */
    l = run(&g, P0 + 1000, 5, false);
    CHECK(l > 0.4f && l < 0.55f);
    /* Release ends it. */
    l = run(&g, P0, 2, false);
    CHECK(l == 0.0f && !g.active);

    /* Full scale relaxes toward min_range with a 30 s time constant, so a later soft squeeze
     * by a smaller hand gets bigger. */
    run(&g, P0, 50 * 300, false); /* 10 time constants */
    NEAR(g.range, c.min_range_pa, 5);
    l = run(&g, P0 + 800, 5, false);
    NEAR(l, 1.0f, 1e-3f);
    run(&g, P0, 50, false);

    /* Slow warming (+300 Pa over 60 s) never becomes a squeeze. */
    bool ever = false;
    for (int i = 0; i < 50 * 60; i++) {
        grip_update(&g, P0 + 300.0f * i / (50 * 60), DT, false);
        ever |= g.active;
    }
    CHECK(!ever);
    NEAR(g.baseline, P0 + 300, 30);

    /* A step that stays (e.g. clamped in a drawer) re-zeroes after max_squeeze_s. */
    float pb = g.baseline;
    run(&g, pb + 1500, (int)(c.max_squeeze_s / DT) + 5, false);
    CHECK(!g.active);
    NEAR(g.baseline, pb + 1500, 1);

    /* Masked: no output and the baseline is frozen even under big changes. */
    pb = g.baseline;
    CHECK(run(&g, pb + 3000, 100, true) == 0.0f);
    NEAR(g.baseline, pb, 0.01f);
    /* Unmasked with the hand still squeezing: that counts immediately. */
    CHECK(run(&g, pb + 3000, 1, false) > 0.0f);

    /* Picked up: a weak rise that stays (grip force, not a squeeze) is re-zeroed after 3 s. */
    grip_init(&g, &c);
    run(&g, P0, 50, false);
    run(&g, P0 + 3000, 10, false);        /* a firm squeeze first: full scale 3 kPa */
    run(&g, P0, 50, false);
    run(&g, P0 + 400, 50 * 2, false);      /* level ~0.11 */
    CHECK(g.active);
    run(&g, P0 + 400, 50 * 2, false);
    CHECK(!g.active);
    NEAR(g.baseline, P0 + 400, 1);

    /* Frozen (own plates moving, compensated): the baseline holds, a squeeze is still seen. */
    grip_init(&g, &c);
    run(&g, P0, 50, false);
    g.freeze = true;
    run(&g, P0 - 300, 50, false);          /* compensation overshoot below the baseline */
    NEAR(g.baseline, P0, 0.01f);
    CHECK(run(&g, P0 + 600, 3, false) > 0.0f);
    g.freeze = false;
}

static shaper_cfg_t shaper_cfg(void)
{
    return (shaper_cfg_t){ .rest_deg = 45, .full_deg = 135, .slew_dps = 600, .max_hold_s = 4, .hold_level = 0.4f,
                           .on_level = 0.03f, .cam_a_mm = 9, .cam_b_mm = 6 };
}

static void test_shaper(void)
{
    /* Cam inverse: endpoints, monotonic, and the forward lift matches. */
    NEAR(shaper_cam_inverse(0, 9, 6), 0, 1e-6f);
    NEAR(shaper_cam_inverse(1, 9, 6), 1, 1e-5f);
    float prev = -1;
    for (int i = 0; i <= 100; i++) {
        float x = i / 100.0f, f = shaper_cam_inverse(x, 9, 6);
        CHECK(f > prev);
        prev = f;
        float t = f * (float)M_PI_2;
        float h = sqrtf(36 * cosf(t) * cosf(t) + 81 * sinf(t) * sinf(t));
        NEAR((h - 6) / 3, x, 1e-4f);
    }
    NEAR(shaper_cam_inverse(0.3f, 0, 0), 0.3f, 1e-6f); /* off */

    shaper_cfg_t c = shaper_cfg();
    shaper_t s;
    shaper_init(&s, &c);
    CHECK(!shaper_busy(&s));

    /* Slew: one 20 ms tick moves at most 12 deg. */
    float a = shaper_update(&s, 1.0f, DT);
    NEAR(a, 57, 0.01f);
    CHECK(shaper_busy(&s));
    for (int i = 0; i < 20; i++)
        a = shaper_update(&s, 1.0f, DT);
    NEAR(a, 135, 0.01f);

    NEAR(shaper_lift_mm(&s), 3.0f, 0.01f);
    /* Hold limit: after 4 s it eases to 40 % over 1 s (a long hug is not dropped)... */
    for (int i = 0; i < (int)(5.5f / DT); i++)
        a = shaper_update(&s, 1.0f, DT);
    NEAR(shaper_lift_mm(&s), 0.4f * 3.0f, 0.05f);
    /* ...lets go at 12 s... */
    for (int i = 0; i < (int)(7.0f / DT); i++)
        a = shaper_update(&s, 1.0f, DT);
    NEAR(a, 45, 0.01f);
    NEAR(shaper_lift_mm(&s), 0.0f, 1e-4f);
    /* ...and works again after a release. */
    shaper_update(&s, 0.0f, DT);
    for (int i = 0; i < 20; i++)
        a = shaper_update(&s, 1.0f, DT);
    NEAR(a, 135, 0.01f);

    /* Below on_level is rest. */
    for (int i = 0; i < 20; i++)
        a = shaper_update(&s, 0.02f, DT);
    NEAR(a, 45, 0.01f);
    CHECK(!shaper_busy(&s));

    /* A gentler unit (child's) and a reversed servo both stay in range. */
    c.full_deg = 45 - 65;
    shaper_init(&s, &c);
    for (int i = 0; i < 30; i++)
        a = shaper_update(&s, 1.0f, DT);
    NEAR(a, -20, 0.01f);
    NEAR(shaper_lift_mm(&s), sqrtf(36 * cosf(1.1345f) * cosf(1.1345f) + 81 * sinf(1.1345f) * sinf(1.1345f)) - 6, 0.02f);
}

static void test_turn(void)
{
    turn_t t;
    turn_init(&t, 150);
    uint32_t now = 1000;
    turn_out_t o = turn_update(&t, false, false, false, now);
    CHECK(!o.send && !o.play && !o.mask);

    /* Local squeeze: TALK, ignoring the partner. */
    o = turn_update(&t, true, false, false, now += 20);
    CHECK(o.send && !o.play);
    o = turn_update(&t, true, true, false, now += 20);
    CHECK(o.send && !o.play);
    /* Let go: keeps sending (zeros) for the 150 ms tail, then IDLE. */
    o = turn_update(&t, false, false, false, now += 20);
    CHECK(o.send);
    o = turn_update(&t, false, false, false, now += 140);
    CHECK(o.send);
    o = turn_update(&t, false, false, false, now += 20);
    CHECK(!o.send && t.st == TURN_IDLE);

    /* Partner squeezes: LISTEN, mask the local pressure. */
    o = turn_update(&t, false, true, false, now += 20);
    CHECK(o.play && o.mask && !o.send);
    /* Local "squeeze" while listening is the plates pushing: stays LISTEN. */
    o = turn_update(&t, true, true, true, now += 20);
    CHECK(o.play && !o.send);
    /* Partner lets go but the plates are still returning: still LISTEN. */
    o = turn_update(&t, false, false, true, now += 200);
    CHECK(o.play);
    /* Plates at rest: tail, then IDLE. */
    o = turn_update(&t, false, false, false, now += 20);
    CHECK(o.play);
    o = turn_update(&t, false, false, false, now += 160);
    CHECK(t.st == TURN_IDLE && !o.mask);

    /* Tie: local wins. */
    o = turn_update(&t, true, true, false, now += 20);
    CHECK(o.send && !o.play);

    /* Clock wrap. */
    turn_init(&t, 150);
    now = 0xFFFFFFF0u;
    turn_update(&t, true, false, false, now);
    turn_update(&t, false, false, false, now += 10);
    o = turn_update(&t, false, false, false, now += 100);
    CHECK(o.send);
    o = turn_update(&t, false, false, false, now += 60);
    CHECK(!o.send);
}

static void test_proto(void)
{
    uint32_t id = sq_pair_id("our-secret");
    CHECK(id == sq_pair_id("our-secret"));
    CHECK(id != sq_pair_id("our-secreT"));
    CHECK(sq_pair_id("") == 2166136261u);
    CHECK(sq_pair_id("a") == 0xe40c292cu); /* FNV-1a reference value */

    uint8_t b[SQ_PKT_MAX];
    sq_msg_t m = { .type = SQ_LEVEL, .seq = 0xBEEF, .level = 200, .flags = SQ_FLAG_LOW_POWER }, r;
    CHECK(sq_pack(b, id, &m) == SQ_PKT_LEN);
    CHECK(sq_unpack(b, SQ_PKT_LEN, id, &r));
    CHECK(r.type == SQ_LEVEL && r.seq == 0xBEEF && r.level == 200 && r.flags == SQ_FLAG_LOW_POWER);

    CHECK(!sq_unpack(b, SQ_PKT_LEN, id + 1, &r)); /* another pair */
    CHECK(!sq_unpack(b, SQ_PKT_LEN - 1, id, &r)); /* short */
    CHECK(!sq_unpack(b, SQ_PKT_LEN + 4, id, &r)); /* a LEVEL frame never carries a payload */
    uint8_t x[SQ_PKT_LEN];
    memcpy(x, b, sizeof x);
    x[0] = 'X';
    CHECK(!sq_unpack(x, sizeof x, id, &r));
    memcpy(x, b, sizeof x);
    x[2] = 2;
    CHECK(!sq_unpack(x, sizeof x, id, &r)); /* future version */
    memcpy(x, b, sizeof x);
    x[3] = 0;
    CHECK(!sq_unpack(x, sizeof x, id, &r));
    x[3] = 6;
    CHECK(!sq_unpack(x, sizeof x, id, &r)); /* PATTERN without its payload */
    x[3] = 7;
    CHECK(!sq_unpack(x, sizeof x, id, &r)); /* unknown type */

    /* a PATTERN frame round trip */
    sq_msg_t pm = { .type = SQ_PATTERN, .seq = 7, .len = 6, .data = { 9, 1, 50, 0, 10, 200 } };
    size_t pn = sq_pack(b, id, &pm);
    CHECK(pn == SQ_PKT_LEN + 6);
    CHECK(sq_unpack(b, pn, id, &r) && r.type == SQ_PATTERN && r.len == 6 && r.data[0] == 9 && r.data[5] == 200);

    CHECK(sq_seq_accept(11, 10));
    CHECK(!sq_seq_accept(10, 10)); /* duplicate */
    CHECK(!sq_seq_accept(9, 10));  /* late */
    CHECK(sq_seq_accept(2, 0xFFFE)); /* wrap */
    CHECK(sq_seq_accept(5, 5000));   /* partner restarted */
}

/* feed the recogniser a squeeze plan: {start_ms, dur_ms} at 20 ms ticks, level 0.8 */
static int run_plan(pat_rec_t *r, const int (*plan)[2], int n, int until_ms, pattern_t *out, int *done_at)
{
    int got = 0;
    for (int t = 0; t <= until_ms; t += 20) {
        bool on = false;
        for (int i = 0; i < n; i++)
            on |= t >= plan[i][0] && t < plan[i][0] + plan[i][1];
        if (pat_rec_update(r, on, 0.8f, false, (uint32_t)t, out)) {
            got++;
            *done_at = t;
        }
    }
    return got;
}

static void test_pattern(void)
{
    pat_cfg_t cfg = { .end_gap_ms = 1200, .min_on_ms = 60, .max_ms = 15000 };
    pat_rec_t r;
    pattern_t p;
    int at = 0;

    /* short, short, long: one pattern, sent 1.2 s after the last squeeze ends */
    static const int ssl[][2] = { { 1000, 300 }, { 1600, 300 }, { 2200, 800 } };
    pat_rec_init(&r, &cfg);
    CHECK(run_plan(&r, ssl, 3, 6000, &p, &at) == 1);
    CHECK(p.n == 3 && at == 3000 + 1200);
    CHECK(p.s[0].on_ms == 300 && p.s[0].gap_ms == 300 && p.s[2].on_ms == 800 && p.s[2].gap_ms == 0);
    CHECK(p.s[1].level == 204);

    /* a pause shorter than end_gap keeps the pattern together; a longer one splits it */
    static const int two[][2] = { { 0, 200 }, { 1300, 200 }, { 4000, 200 } };
    pat_rec_init(&r, &cfg);
    CHECK(run_plan(&r, two, 3, 8000, &p, &at) == 2);
    CHECK(p.n == 1 && at == 4200 + 1200);

    /* a 40 ms twitch is not a squeeze, and on its own not a pattern */
    static const int tw[][2] = { { 0, 40 } };
    pat_rec_init(&r, &cfg);
    CHECK(run_plan(&r, tw, 1, 3000, &p, &at) == 0 && !r.recording);

    /* a rejected squeeze (a pickup) is dropped, the rest of the pattern stays */
    pat_rec_init(&r, &cfg);
    pattern_t q;
    bool done = false;
    for (int t = 0; t <= 5000 && !done; t += 20) {
        bool on = (t >= 0 && t < 300) || (t >= 600 && t < 2000);
        bool reject = t == 2000;   /* the second one ends as "not real" */
        done = pat_rec_update(&r, on, 0.5f, reject, (uint32_t)t, &q);
    }
    CHECK(done && q.n == 1 && q.s[0].on_ms == 300);

    /* encode / decode / render */
    uint8_t buf[SQ_MAX_DATA], id;
    size_t n = pat_encode(&q, 42, buf, sizeof buf);
    pattern_t d;
    CHECK(n == 6 && pat_decode(buf, n, &id, &d) && id == 42 && d.n == 1);
    pattern_t full = { .n = PAT_MAX };
    for (int i = 0; i < PAT_MAX; i++)
        full.s[i] = (pat_sq_t){ .on_ms = 250, .gap_ms = 40, .level = 128 };
    n = pat_encode(&full, 1, buf, sizeof buf);
    CHECK(n == 2 + 4 * PAT_MAX && n <= SQ_MAX_DATA);
    CHECK(pat_decode(buf, n, &id, &d) && d.n == PAT_MAX && d.s[3].on_ms == 250 && d.s[3].gap_ms == 40);
    CHECK(!pat_decode(buf, n - 1, &id, &d));
    uint8_t fr[2000];
    pattern_t two_sq = { .n = 2, .s = { { 200, 40, 255 }, { 100, 0, 100 } } };
    int nf = pat_render(&two_sq, 20, 120, fr, sizeof fr);
    CHECK(nf == 10 + 6 + 5 + 5);   /* 200 ms on, the 40 ms pause stretched to 120 ms, 100 ms on, tail */
    CHECK(fr[0] == 255 && fr[5] == 255 && fr[6] < 255 && fr[9] > 0 && fr[9] < 100 && fr[10] == 0 && fr[15] == 0 && fr[16] == 100 && fr[25] == 0);
    CHECK(pat_render(&two_sq, 20, 120, fr, 10) == -1);
}

static void test_supply(void)
{
    supply_t p;
    supply_init(&p, 5000);
    for (int i = 0; i < 20; i++)
        supply_update(&p, 4000, false);             /* a servo pushing: sag does not count */
    CHECK(!p.low && !p.no_servo);
    supply_update(&p, 4100, true);
    supply_update(&p, 4100, true);
    CHECK(!p.no_servo);                             /* two are not enough */
    supply_update(&p, 5000, true);
    supply_update(&p, 4100, true);
    CHECK(!p.no_servo);                             /* must be in a row */
    supply_update(&p, 4100, true);
    supply_update(&p, 4100, true);
    CHECK(p.no_servo && p.low);
    supply_update(&p, 4240, true);
    CHECK(p.no_servo);                              /* hysteresis */
    supply_update(&p, 4300, true);
    CHECK(!p.no_servo && p.low);
    supply_update(&p, 4540, true);
    CHECK(p.low);
    supply_update(&p, 4560, true);
    CHECK(!p.low);
    supply_init(&p, 5000);
    for (int i = 0; i < 3 * SUPPLY_MAX_BLIND; i++)
        supply_update(&p, 4000, false);             /* never at rest: loaded samples count in the end */
    CHECK(p.no_servo);
}

static void test_yield(void)
{
    shaper_cfg_t c = shaper_cfg();
    shaper_t s;
    shaper_init(&s, &c);
    for (int i = 0; i < 20; i++)
        shaper_update(&s, 1.0f, DT);
    s.yield = true;
    for (int i = 0; i < 10; i++)
        shaper_update(&s, 1.0f, DT);
    CHECK(!shaper_busy(&s));                        /* back on the stops within 0.2 s */
    s.yield = false;
    for (int i = 0; i < 10; i++)
        shaper_update(&s, 1.0f, DT);
    NEAR(shaper_lift_mm(&s), 3.0f, 0.05f);
}

/* n ticks at this current; true if the plates must stay back at the end */
static bool stall_run(stall_t *s, int n, float ma, bool moving, bool wanted)
{
    bool r = s->tripped;
    for (int i = 0; i < n; i++)
        r = stall_update(s, ma, moving, wanted, wanted && !s->tripped, DT);
    return r;
}

static void test_stall(void)
{
    stall_cfg_t c = stall_default_cfg(400);
    stall_t s;
    stall_init(&s, &c);
    CHECK(!stall_run(&s, 500, 300, false, true));   /* pushing a hand for 10 s: fine */
    CHECK(!stall_run(&s, 15, 900, true, true));     /* the start surge, 0.3 s of movement */
    CHECK(!stall_run(&s, 3, 900, false, true));     /* ...and arriving */
    CHECK(!stall_run(&s, 50, 150, false, true));
    CHECK(!stall_run(&s, 6, 600, false, true));     /* 0.12 s: not yet */
    CHECK(stall_run(&s, 3, 600, false, true));      /* 0.18 s: plates back */
    CHECK(stall_run(&s, 200, 0, false, true));      /* and they stay back while this squeeze lasts */
    CHECK(!stall_run(&s, 1, 0, false, false));
    CHECK(stall_run(&s, 21, 600, true, true));      /* stuck while the command keeps moving: 0.4 s */
    CHECK(stall_run(&s, 90, 0, false, false));      /* no good push in between: 2 s now */
    CHECK(!stall_run(&s, 20, 0, false, false));
    CHECK(!stall_run(&s, 30, 150, false, true));    /* a good push: back to 1 s */
    CHECK(stall_run(&s, 10, 600, false, true));
    CHECK(!stall_run(&s, 50, 0, false, false));
    for (int k = 0; k < 10; k++) {                  /* jammed for good: ever longer waits, up to 30 s */
        CHECK(stall_run(&s, 20, 600, false, true));
        CHECK(!stall_run(&s, 1500, 0, false, false));
    }
    CHECK(stall_run(&s, 20, 600, false, true) && stall_run(&s, 1480, 0, false, false));
    c = stall_default_cfg(0);
    stall_init(&s, &c);
    CHECK(!stall_run(&s, 500, 1600, false, true));  /* switched off */
}

static void test_manual(void)
{
    shaper_t s;
    shaper_init(&s, &(shaper_cfg_t){ .rest_deg = 45, .full_deg = 110, .slew_dps = 400, .max_hold_s = 20, .hold_level = 0.6f, .on_level = 0.05f });
    s.manual = true;
    s.manual_deg = 80;
    float a = shaper_update(&s, 0, DT);
    CHECK(a <= 45 + 400 * DT + 0.01f);   /* slowly */
    for (int i = 0; i < 100; i++) a = shaper_update(&s, 0, DT);
    NEAR(a, 80, 0.1f);
    s.manual_deg = 500;                   /* never past the stroke */
    for (int i = 0; i < 100; i++) a = shaper_update(&s, 0, DT);
    NEAR(a, 110, 0.1f);
    s.yield = true;                       /* a hard grip or a stall still wins */
    for (int i = 0; i < 100; i++) a = shaper_update(&s, 0, DT);
    NEAR(a, 45, 0.1f);
}

/* the paths the tests above do not reach */
static void test_corners(void)
{
    /* the longest pattern the recogniser can deliver fits the playback queue (main.c asserts FIFO_N >= PAT_FRAMES_MAX) */
    pattern_t p = { .n = PAT_MAX }, q;
    for (int i = 0; i < PAT_MAX; i++)
        p.s[i] = (pat_sq_t){ .on_ms = i == PAT_MAX - 1 ? PAT_LAST_MS : (PAT_MAX_MS - 15 * 70) / 15, .gap_ms = 70, .level = 255 };
    static uint8_t fr[PAT_FRAMES_MAX(20, 180)];
    int n = pat_render(&p, 20, 180, fr, sizeof fr);
    CHECK(n > 1250 && n <= (int)sizeof fr);
    CHECK(grip_default_cfg().max_squeeze_s * 1000 <= PAT_LAST_MS);

    /* random patterns survive the radio, and playback never overruns its buffer */
    srand(1);
    for (int k = 0; k < 20000; k++) {
        uint8_t b[SQ_MAX_DATA], id;
        size_t len = (size_t)(rand() % (SQ_MAX_DATA + 1));
        for (size_t i = 0; i < len; i++)
            b[i] = (uint8_t)rand();
        if (k & 1) { b[1] = (uint8_t)(1 + rand() % PAT_MAX); len = 2 + 4u * b[1]; }
        if (pat_decode(b, len, &id, &q)) {
            int got = pat_render(&q, 20, 180, fr, sizeof fr);
            CHECK(got == -1 || (got > 0 && got <= (int)sizeof fr && fr[got - 1] == 0));
        }
        sq_msg_t m;
        CHECK(!sq_unpack(b, len, 1, &m));
    }

    /* 16 squeezes end the pattern at once; the peak counts; a squeeze that is rejected on its own is no pattern */
    pat_rec_t r;
    pat_cfg_t cfg = { .end_gap_ms = 1200, .min_on_ms = 60, .max_ms = PAT_MAX_MS };
    pat_rec_init(&r, &cfg);
    int done = 0;
    uint32_t t = 0xFFFFF000u;                       /* across the clock's wrap */
    for (int i = 0; i < PAT_MAX; i++) {
        for (int k = 0; k < 10; k++) done += pat_rec_update(&r, true, k == 5 ? 0.9f : 0.3f, false, t += 20, &q);
        for (int k = 0; k < 10; k++) done += pat_rec_update(&r, false, 0, false, t += 20, &q);
    }
    CHECK(done == 1 && q.n == PAT_MAX && q.s[0].on_ms == 200 && q.s[0].gap_ms == 200 && q.s[15].gap_ms == 0 && q.s[7].level == 230);
    pat_rec_init(&r, &cfg);
    pat_rec_update(&r, true, 0.5f, false, 20, &q);
    CHECK(r.recording && !pat_rec_update(&r, true, 0.5f, true, 40, &q) && !r.recording);
    q.n = 3;
    uint8_t small[13];
    CHECK(pat_encode(&q, 1, small, sizeof small) == 0);
    q = (pattern_t){ .n = 1, .s = { { 5, 0, 0 } } };   /* too short and too weak still shows as one frame */
    CHECK(pat_render(&q, 20, 180, fr, sizeof fr) == 6 && fr[0] == 1 && fr[1] == 0);

    /* a shaky hand that picks the unit up: its wobble raises the threshold */
    grip_cfg_t c = grip_default_cfg();
    grip_t g;
    grip_init(&g, &c);
    run(&g, P0, 100, false);
    for (int i = 0; i < 200 && !g.rezeroed; i++) grip_update(&g, P0 + 300 + ((i / 3) & 1 ? 60 : -60), DT, false);
    CHECK(g.rezeroed && !g.active && sqrtf(g.noise_var) > 40);
    CHECK(run(&g, g.baseline + 160, 1, false) == 0 && !g.active);

    shaper_cfg_t sc = shaper_cfg();
    sc.cam_a_mm = sc.cam_b_mm = 0;                      /* no cam: no lift, straight line */
    shaper_t s;
    shaper_init(&s, &sc);
    for (int i = 0; i < 50; i++) shaper_update(&s, 0.5f, DT);
    NEAR(s.angle, 90, 0.01f);
    CHECK(shaper_lift_mm(&s) == 0);
}

int main(void)
{
    test_corners();
    test_manual();
    test_grip();
    test_shaper();
    test_supply();
    test_yield();
    test_stall();
    test_turn();
    test_proto();
    test_pattern();
    if (fails) {
        printf("%d check(s) failed\n", fails);
        return 1;
    }
    printf("all tests passed\n");
    return 0;
}
