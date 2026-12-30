/* squeeze: two hand-held units that pass squeezes back and forth.
 *
 * Doze (most of the time): light sleep. Every 100 ms a fast pressure sample (is my holder squeezing?);
 * every SLEEP_PERIOD_MS (DEEP_PERIOD_MS after RECENT_S) the radio listens for 30 ms (is my partner
 * calling?). A squeeze of 0.1 s or longer wakes it. Power comes from a USB source all the time (no battery).
 *
 * Session: 50 Hz loop. Squeeze -> level -> radio. Partner's level -> plates. Turn-taking (turn.c)
 * decides which way squeezes flow; duplex sensing lets a squeeze made during the partner's playback
 * through. A squeeze is sent once confirmed (not a pickup). Squeezes made while the partner wakes are kept and
 * replayed when it answers; the receiver plays at the real pace and skips silence to catch up.
 * 90 s with no squeeze on either side -> BYE -> doze.
 *
 * A frozen loop restarts the chip after 3 s, which releases the plates (watchdog_start in hw.h).
 *
 * Plugged into a computer at power-on: self-test first (bring-up, docs/design.md section 9).
 * See docs/design.md section 7 for the behaviour and the LED legend, docs/virtual-experiments.md for the
 * simulated bring-up and usability runs that shaped it.
 */
#include <math.h>
#include <string.h>

#include "bmp581.h"
#include "cli.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "grip.h"
#include "pattern.h"
#include "hw.h"
#include "ina232.h"
#include "radio.h"
#include "sdkconfig.h"
#include "settings.h"
#include "shaper.h"
#include "stall.h"
#include "supply.h"
#include "turn.h"

static const char *TAG = "squeeze";

#define TICK_MS          20
#define DT               (TICK_MS / 1000.0f)
#define DOZE_SAMPLE_MS   100    /* asleep: pressure sample period */
#define DOZE_CONV_MS     5      /* BMP581 ~2 ms forced x1 conversion, slept through */
#define LISTEN_MS        30     /* asleep: how long to listen for WAKE (sent every 20 ms) each listen period */
#define WAKE_PA_MIN      100.0f /* asleep: smallest rise that wakes (a 6-year-old's gentle squeeze is ~150+) */
#define DOZE_NOISE_PA    15.0f  /* asleep: the noise assumed at first (rms) */
#define SENSOR_BAD_TICKS 10     /* this many failed or frozen readings in a row (0.2 s): restart the sensor, then once a second */
#define INA_BAD_TICKS    3      /* this many failed readings of the current monitor: ask again only once a second */
#define DT_MAX           0.25f  /* a late turn of the loop counts as this long at most */
#define INIT_TRIES       3      /* at power-on: a chip caught in mid-transfer by a restart holds the wires until the 2nd try */
#define LOOSENED_PA      60.0f  /* after a push, this far below the resting pressure: the hand loosened meanwhile */
#define HOME_MS          400    /* power-on: time for the servo to bring the plates in (0.15 s for the whole stroke, unloaded) */
#define ECHO_MS          300    /* a "squeeze" that starts and ends this close to our own push is that push */
#define WAKE_SIGMAS      8.0f   /* ...or 8 x the measured sensor noise, whichever is larger */
#define CALL_MS          (CONFIG_SQZ_DEEP_PERIOD_MS + 1500)   /* longer than the partner's slowest listen period */
#define FIFO_N           1536   /* replay outbox / playback queue: 30 s at 50 Hz. The longest pattern must fit */
#define CONFIRM_LEVEL    0.5f   /* a squeeze this strong (0.5 s average) is sent at once; weaker ones when released */
#define STRONG_LEVEL     0.6f   /* ...or this strong for STRONG_TICKS in a row (a pickup + tremor is not) */
#define STRONG_TICKS     2
#define GENTLE_MAX_S     1.5f   /* a gentle squeeze counts if released within this; longer = picked up */
#if CONFIG_SQZ_MODE_PATTERN
#define PATTERN_MODE     1      /* send whole patterns once finished (pattern.h), not the live level */
#else
#define PATTERN_MODE     0
#endif
#ifndef CONFIG_SQZ_PATTERN_END_MS
#define CONFIG_SQZ_PATTERN_END_MS 1200
#endif
#define PATTERN_MIN_GAP_MS 180 /* pattern playback: a pause lasts at least this (plates fully back) */
#define PATTERN_REPEAT_MS 1000  /* the same id within this time is a repeat; later, a restarted partner counting from 1 again */
#define PATTERN_REPEATS  3      /* a pattern frame is sent this many times (no ACK); repeats are dropped by id */
#define SENT_FLASH_MS    400    /* pattern mode: own colour blinks twice when a pattern is sent */
#define MIN_SENT_LEVEL   0.25f  /* a squeeze is sent at least this strong */
#define GENTLE_MIN_S     0.12f  /* ...and if it lasted this long (shorter: a tremor blip) */
#define HOST_WAIT_MS     1500   /* at power-on: a computer needs up to this long to start talking */
#define PARTNER_LOST_MS  3000   /* no heartbeat for this long = partner asleep / out of range */
#define REMOTE_STALE_MS  250    /* no LEVEL frame for this long = partner let go (link loss safety) */
#define INVITE_MS        60000  /* woken by the partner: glow its colour for up to a minute */
#define UNREACHED_MS     1200   /* a call nobody answered: blink own colour */
#define CATCHUP_FRAMES   4      /* replay: frames sent per tick while catching up */
#define KEEP_GAP_TICKS   30     /* replay: pauses longer than 0.6 s are shortened to 0.6 s */
#define MIN_GAP_TICKS    6      /* playback: a pause between two squeezes lasts at least 120 ms, so the
                                 * plates open far enough to be felt as two (fast children's patterns) */
#define SUPPLY_SETTLE_MS 400    /* after the servo rests, before a sample of the 5 V counts (supply.h) */
#define PUSH_MIN_MV      4300   /* self-test: the 5 V may not drop below this while the plates move */
#define SAGS_NO_SERVO    3      /* after this many supply-sag restarts: plates off, light only, until unplugged */
#define HB_HOLD_MS       2000   /* a heartbeat waits at most this long for the plates to stop moving */
#define SERVO_MIN_MA     20     /* self-test: a servo that moves draws more than this */
#define RUN_DEG          5.0f   /* a step this large (250 deg/s): the servo may draw its running current. Near full squeeze a level wobble is 3 deg */
#define YIELD_TICKS      5      /* the holder squeezes harder than yield_pa for 100 ms: plates give way */

_Static_assert(FIFO_N >= PAT_FRAMES_MAX(TICK_MS, PATTERN_MIN_GAP_MS), "a long pattern would be lost");

#if CONFIG_SQZ_ROLE_PARENT
#define IS_PARENT     true
#define COLOR_SELF    CONFIG_SQZ_COLOR_PARENT
#define COLOR_PARTNER CONFIG_SQZ_COLOR_CHILD
#else
#define IS_PARENT     false
#define COLOR_SELF    CONFIG_SQZ_COLOR_CHILD
#define COLOR_PARTNER CONFIG_SQZ_COLOR_PARENT
#endif
#define COLOR_LOW      0xFF0000

typedef enum { WOKE_POWER_ON, WOKE_BY_SQUEEZE, WOKE_BY_PARTNER } woke_t;

static bool ina_ok;       /* the servo current monitor answers */
static float rest_pa;     /* resting pressure, tracked while dozing */
static bool have_rest;
static float noise_var = DOZE_NOISE_PA * DOZE_NOISE_PA;   /* doze samples: variance around rest_pa (Pa^2) */

/* Restarts because the 5 V sagged (weak source, long thin cable; servo and radio peaks together). Kept through the
 * restart, so the unit gets gentler instead of restarting at every squeeze. Unplugging clears it. */
RTC_NOINIT_ATTR static uint32_t sag_store;
#define SAG_MAGIC 0x5A610000u
static int sags(void) { return (sag_store & 0xFFFF0000u) == SAG_MAGIC ? (int)(sag_store & 0xFFFFu) : 0; }
static void sags_set(int n) { sag_store = SAG_MAGIC | (uint32_t)n; }

/* Since it was plugged in. Kept through restarts, like sag_store. */
RTC_NOINIT_ATTR static struct { uint32_t magic, restarts, crashes; bool no_selftest, homing; } since;
#define SINCE_MAGIC 0x5A62u

static uint32_t now_ms(void) { return (uint32_t)(esp_timer_get_time() / 1000); }

/* Is this deadline still ahead? A past one is moved along with the clock: left alone, it would look like the future
 * again 25 days later (32-bit milliseconds). */
static bool running(uint32_t *until, uint32_t now)
{
    if ((int32_t)(*until - now) > 0)
        return true;
    *until = now;
    return false;
}

static void light_sleep_ms(uint32_t ms)
{
    esp_sleep_enable_timer_wakeup((uint64_t)ms * 1000ULL);
    esp_light_sleep_start();
}

/* Asleep. Returns why it woke. */
static woke_t doze(bool sensor_ok)
{
    radio_pause();
    servo_off();
    led_rgb(0, 0);
    if (sensor_ok)
        bmp581_sleep();
    if (ina_ok)
        ina232_sleep();
    uint32_t start = now_ms(), next_listen = start + CONFIG_SQZ_SLEEP_PERIOD_MS;
    for (;;) {
        watchdog_feed();
        light_sleep_ms(DOZE_SAMPLE_MS - DOZE_CONV_MS);
        if (sensor_ok && bmp581_start_fast() == ESP_OK) {
            light_sleep_ms(DOZE_CONV_MS);
            float pa;
            if (bmp581_read(&pa) == ESP_OK) {
                float wake_pa = fmaxf(WAKE_PA_MIN, WAKE_SIGMAS * sqrtf(noise_var));
                if (have_rest && pa - rest_pa > wake_pa)
                    return WOKE_BY_SQUEEZE;
                /* follow drift (~2 s time constant) and learn the noise, but not during a rise in progress:
                 * a slow squeeze must not drag the reference up with it */
                if (!have_rest) {
                    rest_pa = pa;
                } else if (pa - rest_pa < wake_pa / 3) {
                    float e = pa - rest_pa, lim = -wake_pa / 3;
                    /* a big drop is a hand letting go, not noise: follow it fast. Learned as noise, it would make
                     * the unit ignore even firm squeezes for the next 10 s and more. */
                    rest_pa += e * (e < lim ? 0.5f : 0.05f);
                    e = fmaxf(e, lim);
                    noise_var += (e * e - noise_var) * 0.01f;    /* ~10 s */
                }
                have_rest = true;
            }
        }
        uint32_t now = now_ms();
        if ((int32_t)(now - next_listen) >= 0) {
            /* fast for a while after a session (another round is likely), then slower to save power */
            next_listen = now + (now - start < CONFIG_SQZ_RECENT_S * 1000u ? CONFIG_SQZ_SLEEP_PERIOD_MS
                                                                            : CONFIG_SQZ_DEEP_PERIOD_MS);
            radio_resume();
            uint32_t until = now_ms() + LISTEN_MS;
            sq_msg_t m;
            for (int32_t left; (left = (int32_t)(until - now_ms())) > 0;)
                if (radio_recv(&m, left) && m.type == SQ_WAKE)
                    return WOKE_BY_PARTNER;
            radio_pause();
        }
    }
}

static float breathe(uint32_t t, uint32_t period_ms)
{
    float ph = (float)(t % period_ms) / (float)period_ms;
    return 0.5f - 0.5f * cosf(2.0f * (float)M_PI * ph);
}

/* ---------------- level FIFOs: replay outbox (sender) and playback queue (receiver) ---------------- */
typedef struct { uint8_t v[FIFO_N]; uint16_t head, n; } fifo_t;
static void fifo_push(fifo_t *f, uint8_t x)
{
    if (f->n == FIFO_N) { f->head = (f->head + 1) % FIFO_N; f->n--; }   /* full: drop the oldest */
    f->v[(f->head + f->n) % FIFO_N] = x;
    f->n++;
}
static uint8_t fifo_pop(fifo_t *f) { uint8_t x = f->v[f->head]; f->head = (f->head + 1) % FIFO_N; f->n--; return x; }
static uint8_t fifo_peek(const fifo_t *f, int i) { return f->v[(f->head + i) % FIFO_N]; }

static void session(woke_t woke, bool *sensor_found)
{
    bool sensor_ok = *sensor_found;
    radio_resume();
    if (woke == WOKE_POWER_ON)   /* our frame numbers start again: the partner must hear a WAKE first, or it takes them for old ones. */
        for (int i = 0; i < 3; i++)   /* Now, not later: together with the first servo push it can pull a weak supply down */
            radio_send(SQ_WAKE, 0, 0);
    if (sensor_ok)
        bmp581_start_stream();
    if (!ina_ok)
        ina_ok = ina232_init() == ESP_OK;
    if (ina_ok)
        ina_ok = ina232_start() == ESP_OK;

    grip_cfg_t gc = grip_default_cfg();
    grip_t grip;
    grip_init(&grip, &gc);
    if (woke == WOKE_BY_SQUEEZE && have_rest) {
        /* The holder is squeezing right now: start from the resting pressure measured while dozing
         * (at most ~100 ms old), not from this squeezed one. */
        grip.init = true;
        grip.baseline = rest_pa;
    }

    shaper_cfg_t sc = {
        .rest_deg = setting(SET_REST),
        .full_deg = setting(SET_REST) + setting(SET_SWELL),
        .slew_dps = 600.0f / (1 + sags()), /* MG90S: ~0.1 s per 60 deg; gentler if its start pulled the supply down */
        .max_hold_s = 4,
        .hold_level = 0.4f,
        .on_level = 0.03f,
        .cam_a_mm = 9, /* hardware/mech/squeeze_unit.py CAM_A / CAM_B */
        .cam_b_mm = 6,
    };
    shaper_t shaper;
    shaper_init(&shaper, &sc);
    stall_cfg_t stc = stall_default_cfg(setting(SET_STALL));
    stall_t stall;
    stall_init(&stall, &stc);
    float servo_ma = 0.0f, push_ma = 0.0f;   /* now, and the highest of this push */
    bool hand_yield = false;
    int ina_bad = 0;
    turn_t turn;
    turn_init(&turn, 150);
    static fifo_t outq, playq, staged;
    outq.n = playq.n = staged.n = 0;
    bool confirmed = false;          /* the current squeeze is real (strong enough, or released in time) */
    bool turn_sent = false;
    int zero_run = 0;                /* playback: consecutive silent ticks played */
    bool had_level = false;          /* something real was sent this turn: its tail follows */
    float k_own = 400.0f;            /* Pa per mm of own-plate lift in this hand (learned while playing) */
    float k_before = k_own, echo_sum = 0.0f, lift_was = 0.0f;
    uint32_t out_at = 0, pushed_at = 0;
    int echo_n = 0;
    bool was_out = false, echo = false;
    /* pattern mode: the recogniser, the finished pattern waiting to go, and repeats of the partner's */
    static pat_rec_t prec;
    pat_rec_init(&prec, &(pat_cfg_t){ .end_gap_ms = CONFIG_SQZ_PATTERN_END_MS, .min_on_ms = 60, .max_ms = PAT_MAX_MS });
    static pattern_t pending;
    bool have_pending = false;
    int pat_repeats = 0;
    static uint8_t pat_id;           /* static: a fresh session never reuses the last id */
    int rx_pat_id = -1;
    uint32_t rx_pat_at = 0;
    int pat_frames = 0;              /* frames of a received pattern still in the playback queue */
    uint32_t sent_until = now_ms();

    uint32_t t0 = now_ms();
    uint32_t last_activity = t0, last_hb = 0, last_5v = 0, partner_seen = 0, last_frame = 0;
    uint32_t call_start = t0, invite_until = t0, unreached_until = t0, trace = 0;
    bool partner_awake = false, partner_low = false, calling = woke == WOKE_POWER_ON, mask = false;
    uint8_t remote_level = 0;
    supply_t supply;
    supply_init(&supply, power_5v_mv());
    uint32_t last_push = t0 - SUPPLY_SETTLE_MS;
    int yield_ticks = 0;
    bool plates_moving = false, plates_running = false;
    bool stay = setting(SET_STAY) || power_computer(); /* dozing would drop the USB console */
    float pa = rest_pa, raw_pa = 0.0f;
    int sensor_bad = 0, sensor_try = 0;

    if (woke == WOKE_BY_PARTNER) {
        radio_send(SQ_AWAKE, 0, 0);
        partner_awake = true;
        partner_seen = t0;
        invite_until = t0 + INVITE_MS;
    }
    ESP_LOGI(TAG, "awake (%s), supply %d mV", woke == WOKE_POWER_ON ? "power on" :
             woke == WOKE_BY_SQUEEZE ? "squeezed" : "partner called", supply.mv);

    static cli_req_t req;
    req = (cli_req_t){ .squeeze_until = t0 };
    uint32_t late = 0, longest = 0;          /* turns of this loop, for the status */
    float last_push_ma = 0.0f;
    TickType_t wake_tick = xTaskGetTickCount();
    uint32_t last_turn = now_ms();
    for (;;) {
        watchdog_feed();
        uint32_t now = now_ms();
        /* a late turn (stuck I2C wires block it for 50 ms and more) must not slow down the plates and their time limits */
        float dt = now - last_turn > TICK_MS * 3 / 2 ? fminf((now - last_turn) / 1000.0f, DT_MAX) : DT;
        if (now - last_turn > TICK_MS * 3 / 2)
            late++;
        if (now - last_turn > longest)
            longest = now - last_turn;
        last_turn = now;

        /* --- the command line --- */
        req.plates_out = shaper_busy(&shaper);
        cli_poll(&req, now);
        if (req.restart) {
            since.no_selftest = !req.selftest;
            servo_off();
            esp_restart();
        }
        while (req.freeze)
            vTaskDelay(1);   /* until the watchdog restarts the chip: nothing feeds it here */
        /* changed settings count at once */
        shaper.cfg.rest_deg = setting(SET_REST);
        shaper.cfg.full_deg = setting(SET_REST) + setting(SET_SWELL);
        stall.cfg.limit_ma = setting(SET_STALL);

        if (now - last_5v >= 1000) {
            last_5v = now;
            supply_update(&supply, power_5v_mv(), now - last_push >= SUPPLY_SETTLE_MS);
            stay = setting(SET_STAY) || power_computer();
            if (!sensor_ok && bmp581_init() == ESP_OK && bmp581_start_stream() == ESP_OK) {   /* missed at power-on: keep looking */
                ESP_LOGW(TAG, "pressure sensor found");
                *sensor_found = sensor_ok = true;
            }
        }
        bool low = supply.low || sags() >= SAGS_NO_SERVO;
        uint8_t flags = low ? SQ_FLAG_LOW_POWER : 0;

        /* --- this holder --- */
        if (sensor_ok) {
            float p;
            /* real readings always flicker; the same value again and again, or more than 125 kPa (its range), means
             * the sensor stopped or restarted (a jolt, a bad joint). Let go, and start it again. */
            /* dead: read again only after a restart that worked. Every try on stuck wires costs 50 ms */
            bool ask = sensor_bad < SENSOR_BAD_TICKS || sensor_try > 0;
            if (sensor_try > 0)
                sensor_try--;
            if (ask && bmp581_read(&p) == ESP_OK && p != raw_pa && p < 125000.0f) {
                raw_pa = pa = p;
                sensor_bad = 0;
            } else if (++sensor_bad >= SENSOR_BAD_TICKS) {
                pa = grip.baseline;
                if (sensor_bad % 50 == SENSOR_BAD_TICKS && bmp581_init() == ESP_OK && bmp581_start_stream() == ESP_OK)   /* once a second */
                    sensor_try = SENSOR_BAD_TICKS;
            }
        }
        bool faked = running(&req.squeeze_until, now) && sensor_ok && sensor_bad == 0;
        float felt = pa + (faked ? req.squeeze_pa : 0.0f);
        float level = 0.0f;
        bool was_active = grip.active;
        static int strong_ticks;
#if CONFIG_SQZ_DUPLEX
        /* Own plates pushing into the hand raise the pressure too: subtract the learned share plus a margin, and
         * keep the baseline still. What is left over is the holder squeezing (also during the partner's turn). */
        float lift = shaper_lift_mm(&shaper);
        bool own = shaper_busy(&shaper);
        grip.freeze = own;
        float comp = own ? k_own * lift * 1.1f + 60.0f : 0.0f;
        if (sensor_ok)
            level = grip_update(&grip, felt - comp, dt, false);
        bool out = lift > 0.3f;
        if (out && !was_out) {
            k_before = k_own;
            out_at = now;
            echo = false;
            echo_n = 0;
            echo_sum = 0.0f;
        }
        /* A hand that loosens during a push hides what the plates add. Learned, the next pushes would echo back as squeezes. */
        if (!out && was_out && sensor_bad == 0 && felt < grip.baseline - LOOSENED_PA)
            k_own = fmaxf(k_own, k_before);
        /* A squeeze that starts and ends with our own push is that push, felt in a hand that holds tighter now. */
        if (out && grip.active && !was_active)
            echo = now - out_at < ECHO_MS;
        if (out && grip.active && echo && lift > 1.0f && sensor_bad == 0 && !faked) {
            echo_sum += (pa - grip.baseline) / lift;
            echo_n++;
        }
        if (out && lift >= lift_was)
            pushed_at = now;                      /* the plates are not on their way back */
        if (was_active && !grip.active && echo) {
            if (now - pushed_at < ECHO_MS && echo_n > 0)
                k_own = fminf(fmaxf(k_own, echo_sum / (float)echo_n), 1500.0f);
            echo = false;
        }
        was_out = out;
        lift_was = lift;
        /* a dead sensor would teach it 0: the next push would echo back */
        if (own && lift > 1.0f && !grip.active && sensor_bad == 0 && !faked && pa > grip.baseline) {
            float ko = (pa - grip.baseline) / lift;
            /* the holder can only add pressure: learn down fast, up slowly (a squeeze during playback is not
             * taken for the plates) */
            ko = fminf(fmaxf(ko, 0.0f), 1500.0f);
            k_own += (ko - k_own) * (ko < k_own ? 0.1f : 0.005f);
        }
        /* A hand much stronger than the servo would strip its gears while the cam is mid-stroke: give way.
         * Absolute pressure, not the auto-ranged level (a child's best squeeze must not trigger it). */
        bool hard = own && setting(SET_YIELD) > 0 && felt - comp - grip.baseline > setting(SET_YIELD);
        yield_ticks = hard ? yield_ticks + 1 : 0;
        if (yield_ticks >= YIELD_TICKS)
            hand_yield = true;
        else if (!grip.active)
            hand_yield = false;   /* only when the hand lets go, or the plates would push out again */
        (void)mask;
#else
        (void)yield_ticks;
        if (sensor_ok)
            level = grip_update(&grip, felt, dt, mask);
#endif
        if (grip.active)
            invite_until = now;
        strong_ticks = (grip.active && level >= STRONG_LEVEL) ? strong_ticks + 1 : 0;   /* 40 ms that strong: not tremor */
        /* a weak rise that turned out to be a grip (picked up) is dropped; a real one is confirmed */
        if (grip.rezeroed) {
            staged.n = 0;
            confirmed = false;
        } else if (grip.active && !confirmed && (strong_ticks >= STRONG_TICKS || grip.level_avg >= CONFIRM_LEVEL)) {
            confirmed = true;
        } else if (was_active && !grip.active && !confirmed && (staged.n || PATTERN_MODE) &&
                   grip.active_s >= GENTLE_MIN_S && grip.active_s <= GENTLE_MAX_S) {
            confirmed = true;   /* a gentle squeeze, released quickly: send it now, whoever has the turn */
            if (!PATTERN_MODE) {
                while (staged.n)
                    fifo_push(&outq, fifo_pop(&staged));
                fifo_push(&outq, 0);
                turn_sent = true;
            }
        } else if (was_active && !grip.active && !confirmed) {
            staged.n = 0;       /* a weak, long rise and fall: picked up and put down */
        }
        bool real = confirmed;   /* at the release tick: was the squeeze that just ended a real one? */
        if (real)
            last_activity = now;     /* only real squeezes: carried in a shaky hand, it still goes to sleep */
        if (!grip.active && !was_active)
            confirmed = false;
#if PATTERN_MODE
        /* recognise the whole pattern; a pickup or an unconfirmed weak grip is not part of it */
        {
            pattern_t done;
            bool reject = grip.rezeroed || (was_active && !grip.active && !real);
            if (pat_rec_update(&prec, grip.active, fmaxf(level, MIN_SENT_LEVEL), reject, now, &done)) {
                pending = done;
                have_pending = true;
                pat_repeats = PATTERN_REPEATS;
                pat_id++;
                ESP_LOGI(TAG, "pattern of %d squeezes recognised", done.n);
            }
        }
#endif

        /* --- the partner --- */
        sq_msg_t m;
        while (radio_recv(&m, 0)) {
            partner_awake = true;
            partner_seen = now;
            partner_low = m.flags & SQ_FLAG_LOW_POWER;
            switch (m.type) {
            case SQ_LEVEL:
                fifo_push(&playq, m.level);
                last_frame = now;
                if (m.level)
                    last_activity = now;
                break;
            case SQ_PATTERN: {
                uint8_t id;
                pattern_t rp;
                static uint8_t frames[FIFO_N];
                if (!pat_decode(m.data, m.len, &id, &rp) ||
                    (id == rx_pat_id && now - rx_pat_at < PATTERN_REPEAT_MS))
                    break;   /* a repeat of one already queued */
                int nf = pat_render(&rp, TICK_MS, PATTERN_MIN_GAP_MS, frames,
                                    FIFO_N - playq.n);
                if (nf < 0)
                    break;
                rx_pat_id = id;
                rx_pat_at = now;
                for (int k = 0; k < nf; k++)
                    fifo_push(&playq, frames[k]);
                pat_frames = playq.n;   /* play all of it at the real pace: no catching up */
                last_frame = now;
                last_activity = now;
                break;
            }
            case SQ_WAKE:
                radio_send(SQ_AWAKE, 0, flags);
                break;
            case SQ_BYE:
                partner_awake = false;
                break;
            default: /* AWAKE, HEARTBEAT */
                break;
            }
        }
        if (req.push_ms) {   /* `push`: plays like a pattern that has just arrived */
            for (int k = 0; k <= req.push_ms / TICK_MS && playq.n < FIFO_N - 1; k++)
                fifo_push(&playq, (uint8_t)(req.push_pct * 255 / 100));
            fifo_push(&playq, 0);
            pat_frames = playq.n;
            last_frame = last_activity = now;
            req.push_ms = 0;
        }
        if (now - partner_seen > PARTNER_LOST_MS)
            partner_awake = false;
        if (partner_awake)
            calling = false;
        /* While this holder has the turn, the partner's frames wait (played when it ends: nothing is lost). */
        bool hold_playback = turn.st == TURN_TALK;
        /* playback at the real pace. After a replay, catch up by shortening only the long pauses: gaps up to
         * KEEP_GAP_TICKS stay intact, because the rhythm is the game. */
        {
            int run = 0;
            while (run < playq.n && fifo_peek(&playq, run) == 0)
                run++;
            while (pat_frames == 0 && run > KEEP_GAP_TICKS && playq.n > run) {
                fifo_pop(&playq);
                run--;
            }
        }
        if (hold_playback)
            remote_level = 0;
        else if (playq.n && fifo_peek(&playq, 0) && zero_run > 0 && zero_run < MIN_GAP_TICKS && had_level)
            remote_level = 0;   /* stretch a short pause; the queue catches up in the next long one */
        else if (playq.n) {
            remote_level = fifo_pop(&playq);
            if (pat_frames > 0) {
                pat_frames--;
                last_frame = now;   /* a pattern's pauses are part of it, not a lost link */
            }
        }
        else if (now - last_frame > REMOTE_STALE_MS)
            remote_level = 0;
        if (remote_level) {
            zero_run = 0;
            had_level = true;
        } else if (zero_run < 1000) {
            zero_run++;
        }
        bool remote_active = !hold_playback && remote_level > 0 && (playq.n > 0 || now - last_frame < REMOTE_STALE_MS);

        /* --- turn-taking --- */
        turn_out_t o = turn_update(&turn, grip.active, remote_active, shaper_busy(&shaper), now);
        /* send: our turn, or a squeeze that started during the partner's (duplex). Unconfirmed frames wait. */
        if (!PATTERN_MODE && (o.send || (o.play && grip.active))) {
            /* every squeeze arrives strong enough to feel (a gentle one, or one squeezed against the plates) */
            uint8_t v = (uint8_t)lroundf((grip.active ? fmaxf(level, MIN_SENT_LEVEL) : 0.0f) * 255.0f);
            if (confirmed) {
                while (staged.n)
                    fifo_push(&outq, fifo_pop(&staged));
                fifo_push(&outq, v);
                turn_sent = true;
            } else if (grip.active) {
                fifo_push(&staged, v);
            } else if (turn_sent) {
                fifo_push(&outq, v);   /* the tail after a real squeeze (not after a discarded grip) */
            }
        }
        if (turn.st == TURN_IDLE)
            turn_sent = false;
        if (partner_awake)   /* live, or catching up on what was squeezed while the partner woke */
            for (int k = 0; k < CATCHUP_FRAMES && outq.n; k++)
                radio_send(SQ_LEVEL, fifo_pop(&outq), flags);
#if PATTERN_MODE
        if (partner_awake && have_pending) {   /* the finished pattern, a few times (repeats are dropped) */
            uint8_t buf[SQ_MAX_DATA];
            size_t n = pat_encode(&pending, pat_id, buf, sizeof buf);
            if (n)
                radio_send_data(SQ_PATTERN, flags, buf, (uint8_t)n);
            if (--pat_repeats <= 0 || !n) {
                have_pending = false;
                sent_until = now + SENT_FLASH_MS;
            }
        }
        /* start waking the partner at the first real squeeze, so it is awake when the pattern is finished */
        bool waiting = have_pending || (prec.recording && (prec.p.n || confirmed));
#else
        bool waiting = false;
        (void)pending; (void)have_pending; (void)pat_repeats; (void)pat_id; (void)real;
#endif
        if ((outq.n || waiting) && !partner_awake && !calling) {   /* a confirmed squeeze waits: wake the partner */
            calling = true; /* partner asleep: wake it (the squeeze waits in the outbox) */
            call_start = now;
        }
        if (calling) {
            radio_send(SQ_WAKE, 0, flags);
            if (now - call_start > CALL_MS) {
                calling = false;
                if (!partner_awake) {
                    unreached_until = now + UNREACHED_MS;   /* tell the holder: nobody answered */
                    outq.n = 0;
                    have_pending = false;
                }
            }
        }
        /* --- plates --- */
        float target = (o.play && remote_active) ? remote_level / 255.0f : 0.0f; /* stale = let go */
        if (supply.no_servo || sags() >= SAGS_NO_SERVO)
            target = 0.0f;
        shaper.manual = req.servo && running(&req.servo_until, now) && !supply.no_servo && sags() < SAGS_NO_SERVO;
        shaper.manual_deg = req.servo_deg;
        if (!shaper.manual)
            req.servo = false;
        /* the servo's current: close to stalling = give way, also when the pressure sensor or the skin fails */
        if (ina_ok && ina232_read(&servo_ma) == ESP_OK) {
            ina_bad = 0;
        } else {
            servo_ma = 0.0f;
            if (++ina_bad >= INA_BAD_TICKS)
                ina_ok = false;
            if (ina_bad % 50 == 0)   /* once a second: it may come back */
                ina_ok = ina232_init() == ESP_OK && ina232_start() == ESP_OK;
        }
        push_ma = fmaxf(push_ma, servo_ma);
        bool was_stalled = stall.tripped;
        bool stalled = stall_update(&stall, servo_ma, plates_running, target > sc.on_level || shaper.manual, shaper_busy(&shaper), dt);
        if (stalled && !was_stalled)
            ESP_LOGW(TAG, "servo near stall (%.0f mA): plates back", servo_ma);
        shaper.yield = hand_yield || stalled;
        bool was_busy = shaper_busy(&shaper);
        float was = shaper.angle, angle = shaper_update(&shaper, target, dt);
        plates_moving = angle != was;
        /* not while the plates move, or start to in this turn: the radio's and the servo's peak currents together can restart a weak unit */
        if (now - last_hb >= (plates_moving ? HB_HOLD_MS : 1000)) {
            last_hb = now;
            radio_send(SQ_HEARTBEAT, 0, flags);
        }
        plates_running = fabsf(angle - was) > RUN_DEG;
        servo_set(angle, !shaper_busy(&shaper), now);
        if (shaper_busy(&shaper)) {
            last_push = now;
        } else if (was_busy) {
            if (ina_ok)
                ESP_LOGI(TAG, "push over: servo current up to %.0f mA", push_ma);
            last_push_ma = push_ma;
            push_ma = 0.0f;
        }
        /* Our own plates moving raise our own pressure: not the holder squeezing (when not compensating). */
        mask = o.mask || shaper_busy(&shaper);

        bool flash_sent = running(&sent_until, now), unreached = running(&unreached_until, now);
        bool invited = running(&invite_until, now);

        /* --- LED (legend: docs/design.md section 7) --- */
        if (req.led && running(&req.led_until, now))
            led_rgb(req.led_rgb, 1.0f);
        else if (o.play && remote_active)
            led_rgb(COLOR_PARTNER, 0.25f + 0.75f * remote_level / 255.0f);
        else if (o.send && grip.active)
            led_rgb(COLOR_SELF, 0.20f + 0.60f * level);
        else if (flash_sent)
            led_rgb(COLOR_SELF, (((sent_until - now) / 100) & 1) ? 0.7f : 0.0f);   /* pattern sent: 2 blinks */
        else if (PATTERN_MODE && prec.recording)
            led_rgb(COLOR_SELF, 0.10f);   /* still listening to the pattern: it goes when you pause */
        else if (unreached)
            led_rgb(COLOR_SELF, ((now / 150) & 1) ? 0.6f : 0.0f);
        else if (calling)
            led_rgb(COLOR_SELF, 0.15f + 0.45f * breathe(now, 500));
        else if (invited)
            led_rgb(COLOR_PARTNER, 0.15f + 0.55f * breathe(now, 2500));
        else if (low && (now % 2000) < 150)
            led_rgb(COLOR_LOW, 0.5f);
        else if (partner_awake && partner_low && (now % 4000) < 150)
            led_rgb(COLOR_LOW, 0.3f);                       /* the other unit has a weak supply */
        else if (partner_awake)
            led_rgb(COLOR_PARTNER, 0.12f);
        else
            led_rgb(0, 0);

        if (setting(SET_TRACE) && now - trace >= 200) {
            trace = now;
            ESP_LOGI(TAG, "p=%.0f base=%.0f range=%.0f lvl=%.2f | turn=%d remote=%u q=%u ang=%.0f servo=%.0f mA | %s supply=%d",
                     pa, grip.baseline, grip.range, level, turn.st, remote_level, playq.n, angle, servo_ma,
                     partner_awake ? "partner" : "alone", supply.mv);
        }
        if (req.status) {
            req.status = false;
            int rssi;
            uint32_t frames;
            radio_info(&rssi, &frames);
            cli_print("%s unit, up %lu s; %lu restarts since plugged in, %lu of them crashes or freezes\n",
                      IS_PARENT ? "parent's" : "child's", (unsigned long)(now / 1000), (unsigned long)since.restarts, (unsigned long)since.crashes);
            cli_print("5 V input  %d mV%s\n", supply.mv, sags() >= SAGS_NO_SERVO || supply.no_servo ? ": too weak, plates off" : low ? ": weak" : "");
            if (!sensor_ok || sensor_bad >= SENSOR_BAD_TICKS)
                cli_print("pressure   the sensor does not answer\n");
            else
                cli_print("pressure   %.0f Pa, resting %.0f, squeeze %.0f %%\n", pa, grip.baseline, level * 100);
            if (ina_ok)
                cli_print("servo      %.0f deg, %.0f mA; last push up to %.0f mA%s\n", angle, servo_ma, last_push_ma, stalled ? "; STALLED, plates back" : "");
            else
                cli_print("servo      %.0f deg; the current monitor does not answer\n", angle);
            if (partner_awake)
                cli_print("partner    awake, signal %d dBm, %lu messages%s\n", rssi, (unsigned long)frames, partner_low ? ", weak supply" : "");
            else
                cli_print("partner    not heard, %lu messages so far\n", (unsigned long)frames);
            cli_print("loop       %lu late turns, longest %lu ms; free memory %lu, stack %lu\n> ", (unsigned long)late, (unsigned long)longest,
                      (unsigned long)esp_get_minimum_free_heap_size(), (unsigned long)uxTaskGetStackHighWaterMark(NULL));
        }

        /* --- doze --- */
        bool idle = now - last_activity > (uint32_t)setting(SET_IDLE) * 1000u;
        if (!stay && idle && turn.st == TURN_IDLE && !shaper_busy(&shaper)) {
            ESP_LOGI(TAG, "idle: dozing");
            for (int i = 0; i < 3; i++) {
                radio_send(SQ_BYE, 0, flags);
                vTaskDelay(pdMS_TO_TICKS(5));
            }
            led_rgb(0, 0);
            if (grip.init) {
                rest_pa = grip.baseline;
                have_rest = true;
                /* a shaky hand must not wake it again at once: start from the tremor learned while awake */
                noise_var = fminf(fmaxf(grip.noise_var, DOZE_NOISE_PA * DOZE_NOISE_PA), 80.0f * 80.0f);
            }
            return;
        }
        if (xTaskGetTickCount() - wake_tick > TICK_MS)
            wake_tick = xTaskGetTickCount();   /* overran: go on from here. FreeRTOS would run all missed turns at once */
        vTaskDelayUntil(&wake_tick, pdMS_TO_TICKS(TICK_MS));
    }
}

/* Plugged into a computer at power-on: a bench self-test, logged on the USB console (docs/design.md section 9). */
static void selftest(bool sensor_ok)
{
    static const char *T = "selftest";
    int fails = 0;
    ESP_LOGI(T, "computer attached at power-on: self-test");
    int v5 = power_5v_mv();
    bool ok = v5 > SUPPLY_LOW_MV && v5 < 5500;
    fails += !ok;
    ESP_LOGI(T, "5 V input %d mV: %s", v5, ok ? "PASS" : "FAIL (expected 4.5-5.5 V: try another cable or port)");
    if (sensor_ok) {
        float pa = 0;
        ok = bmp581_one_shot(&pa) == ESP_OK && pa > 70000 && pa < 110000;
        fails += !ok;
        ESP_LOGI(T, "pressure sensor: %.0f Pa: %s", pa, ok ? "PASS" : "FAIL (expected 70-110 kPa)");
    } else {
        fails++;
        ESP_LOGE(T, "pressure sensor: FAIL (no BMP581 at 0x46: check U4 soldering)");
    }
    static const uint32_t col[3] = { 0xFF0000, 0x00FF00, 0x0000FF };
    static const char *cn[3] = { "red", "green", "blue" };
    for (int i = 0; i < 3; i++) {
        ESP_LOGI(T, "LED %s for 0.4 s: look", cn[i]);
        watchdog_feed();
        led_rgb(col[i], 1.0f);
        vTaskDelay(pdMS_TO_TICKS(400));
    }
    led_rgb(0, 0);
    if (v5 < SUPPLY_NO_SERVO_MV) {
        ESP_LOGE(T, "SELF-TEST FAILED: the 5 V input is too low for the servo test");
        return;
    }
    ESP_LOGI(T, "servo: slowly out and back, then two quick pushes (watch the plates move 3 mm and back; no buzzing at the ends)");
    int v_min = v5;
    float ma = 0.0f, ma_slow = 0.0f, ma_quick = 0.0f, ma_rest = 0.0f;
    bool meter = ina_ok && ina232_start() == ESP_OK, trip = false;
    stall_cfg_t stc = stall_default_cfg(setting(SET_STALL));
    stall_t stall;
    stall_init(&stall, &stc);
    for (int i = 0; i <= 40; i++) {
        watchdog_feed();
        float f = i <= 20 ? i / 20.0f : (40 - i) / 20.0f;
        servo_set(setting(SET_REST) + setting(SET_SWELL) * f, false, now_ms());
        vTaskDelay(pdMS_TO_TICKS(30));
        if (meter && ina232_read(&ma) == ESP_OK)
            ma_slow = fmaxf(ma_slow, ma);
    }
    for (int i = 0; i < 60; i++) {   /* two sudden pushes, 0.3 s out and 0.3 s back: the servo's highest current */
        watchdog_feed();
        servo_set(setting(SET_REST) + ((i / 15) & 1 ? 0 : setting(SET_SWELL)), false, now_ms());
        for (int k = 0; k < 4; k++) {
            vTaskDelay(pdMS_TO_TICKS(5));
            int v = power_5v_mv();
            if (v < v_min)
                v_min = v;
        }
        if (meter && ina232_read(&ma) == ESP_OK) {
            ma_quick = fmaxf(ma_quick, ma);
            trip |= stall_update(&stall, ma, i % 15 == 0, true, true, DT);
        }
    }
    for (int i = 0; i < 40; i++) {   /* hold rest, then its 5 V switches off */
        watchdog_feed();
        servo_set(setting(SET_REST), true, now_ms());
        vTaskDelay(pdMS_TO_TICKS(20));
        if (i == 19 && meter && ina232_read(&ma) == ESP_OK)
            ma_rest = ma;
    }
    ok = v_min > PUSH_MIN_MV;
    fails += !ok;
    ESP_LOGI(T, "5 V input while the plates moved: %d mV at least: %s", v_min,
             ok ? "PASS" : "FAIL (expected more than 4.3 V: use a thicker or shorter cable, or a 2 A port)");
    if (!meter) {
        fails++;
        ESP_LOGE(T, "servo current: FAIL (no INA232 at 0x40: check U6 soldering)");
    } else {
        ok = ma_quick > SERVO_MIN_MA && !trip;
        fails += !ok;
        ESP_LOGI(T, "servo current: at rest %.0f mA, slowly %.0f mA, quick pushes %.0f mA at most: %s", ma_rest, ma_slow, ma_quick,
                 ok ? "PASS" : trip ? "FAIL (near stall without a hand: the mechanism rubs, or stall_ma is too low)"
                                    : "FAIL (is the servo connected?)");
        ESP_LOGI(T, "the plates go back above %d mA (setting stall_ma)", setting(SET_STALL));
    }
    ESP_LOGI(T, "%s (%d failure%s). Next: the partner link, see docs/design.md section 9",
             fails ? "SELF-TEST FAILED" : "SELF-TEST PASSED", fails, fails == 1 ? "" : "s");
}

/* Without power nothing turns the servo back: at a full squeeze the cam stands at its dead point. So a unit that lost power
 * or restarted in mid-push brings the plates in first. If just that pulled a weak supply down, not again at once. */
static void plates_home(esp_reset_reason_t why)
{
    bool failed = since.homing && why == ESP_RST_BROWNOUT;
    since.homing = false;
    if (failed || power_5v_mv() < SUPPLY_NO_SERVO_MV)
        return;
    since.homing = true;
    servo_set(setting(SET_REST), false, now_ms());
    vTaskDelay(pdMS_TO_TICKS(HOME_MS));
    servo_off();
    since.homing = false;
}

void app_main(void)
{
    settings_load();
#if CONFIG_SQZ_ROLE_PARENT
    ESP_LOGI(TAG, "this is the PARENT's unit, %d deg of squeeze", setting(SET_SWELL));
#else
    ESP_LOGI(TAG, "this is the CHILD's unit, %d deg of squeeze", setting(SET_SWELL));
#endif
    esp_reset_reason_t why = esp_reset_reason();
    if (why == ESP_RST_BROWNOUT) {
        sags_set(sags() < SAGS_NO_SERVO ? sags() + 1 : SAGS_NO_SERVO);
        ESP_LOGE(TAG, "restarted: the 5 V input sagged (%d in a row): %s", sags(),
                 sags() < SAGS_NO_SERVO ? "gentler squeezes" : "no squeezes until unplugged");
    } else if (why == ESP_RST_POWERON) {
        sags_set(0);
    }
    bool froze = why == ESP_RST_TASK_WDT || why == ESP_RST_INT_WDT || why == ESP_RST_WDT || why == ESP_RST_PANIC;
    if (why == ESP_RST_POWERON || since.magic != SINCE_MAGIC)
        memset(&since, 0, sizeof since);
    else
        since.restarts++;
    since.magic = SINCE_MAGIC;
    bool no_selftest = since.no_selftest;
    since.no_selftest = false;
    if (froze) {
        since.crashes++;
        ESP_LOGE(TAG, "restarted: the software froze or crashed (reason %d). Type crash for details", (int)why);
    }
    watchdog_start();
    power_init();
    bool sensor_ok = false;
    for (int i = 0; i < INIT_TRIES && !sensor_ok; i++)
        sensor_ok = bmp581_init() == ESP_OK;
    if (!sensor_ok)
        ESP_LOGE(TAG, "pressure sensor missing: this unit can receive but not send");
    ina_ok = ina232_init() == ESP_OK;
    if (!ina_ok)
        ESP_LOGE(TAG, "servo current monitor missing: only the pressure sensor protects the servo");
    servo_init();
    led_init();
    plates_home(why);   /* before the radio starts: together they can pull a weak supply down */

    woke_t woke = WOKE_POWER_ON;
    if (why != ESP_RST_BROWNOUT && !froze && !no_selftest) {   /* a weak supply: do not load it again. A freeze: straight back to the game */
        bool host = power_computer();
        for (int t = HOME_MS; !host && t < HOST_WAIT_MS; t += 50) {   /* bringing the plates in took the first part of the wait */
            vTaskDelay(pdMS_TO_TICKS(50));
            host = power_computer();
        }
        if (host)
            selftest(sensor_ok);
    }
    watchdog_feed();
    radio_start();
    for (;;) {
        session(woke, &sensor_ok);
        if (!sensor_ok)
            sensor_ok = bmp581_init() == ESP_OK;   /* missed once at power-on: do not stay deaf until the next one */
        woke = doze(sensor_ok);
    }
}
