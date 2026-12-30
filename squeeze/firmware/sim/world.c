/* squeeze virtual test bench: two copies of the real firmware in a simulated world.
 *
 *   ./sim scenario.txt out_prefix      -> out_prefix.events.csv, out_prefix.log, summary on stdout
 *
 * Lockstep scheduler: each unit runs in its own thread, but only one runs at a time, and only between
 * blocking calls (vTaskDelay, queue waits, deep sleep), so the simulation is deterministic for a seed.
 * Models (all documented in sim/README.md): BMP581 registers, servo + oval cam + plates, hand and air,
 * ESP-NOW radio, supply current, and the people holding the units.
 */
#include <math.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "world.h"

void uA_sim_unit_run(const world_api_t *w, int unit);
void uB_sim_unit_run(const world_api_t *w, int unit);

#define NU 2
#define TICK_US 5000            /* physics / people step */
#define P0 101325.0
#define CABLE_R 0.25           /* ohm: 1 m USB cable, the tail, its connectors, fuse and the source itself */
#define SERVO_STALL_N 26.0

/* ---------------- pins (firmware/main/board.h) ---------------- */
#define PIN_LED_R 3
#define PIN_LED_G 4
#define PIN_LED_B 5
#define PIN_PWM 10
#define PIN_SERVO_EN 20

/* ---------------- scenario ---------------- */
typedef struct { double t, dur, force; } squeeze_t;
enum { AG_NONE, AG_PARENT, AG_CHILD };

typedef struct {
    /* config */
    double start_s, held_from, held_to;
    int host, sensor, agent;
    double agent_force, agent_start, grip_n, tremor_n, tremor_state;
    int agent_rounds;
    squeeze_t sq[256];
    int nsq;
    /* scheduler */
    pthread_cond_t cv;
    int64_t wake;
    int waiting, radio_wait, granted;
    /* hardware */
    int servo_en, asleep, lightsleep;
    double pulse_us, led[3];
    int radio_on, channel;
    struct { int64_t t; int n; uint8_t b[128]; } rx[64];
    int nrx;
    uint8_t osr, odr;
    int64_t conv_end;       /* forced: conversion done; normal: next sample */
    double last_p, i_ma, v_adc, leak_tau, leak;
    int overload;
    int ina_on, ina, jam;   /* current monitor: running, fitted; mechanism jammed */
    double ina_ma;          /* its average over 18 ms */
    /* physics */
    double angle, t_air, felt_n, sq_force;
    int felt_on;
    int64_t felt_change;
    double felt_peak;
    /* power */
    double mah;             /* drawn from the 5 V source */
    double volts, ohm;      /* the source's open-circuit voltage; source + cable + fuse resistance */
    double uptime_s;
    int brownout, frozen, bus; int64_t tx_at; double gap_max; long gaps, gaps_late;
    int64_t last_power_t;
    int boots, sleeps, wakes_squeeze;
    /* people */
    int64_t felt_starts[64], felt_ends[64];
    int nfelt;
    int64_t last_felt_end;
    int rounds_done, replying;
    char last_led[24];
} unit_t;

static unit_t U[NU];
static pthread_mutex_t M = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t main_cv = PTHREAD_COND_INITIALIZER;
static int64_t now;
static int running = -1, registered;
static double T_end = 60, loss = 0.0, out_from = -1, out_to = -1;
static unsigned seed = 1;
static FILE *ev, *lg;

static double rnd(void) { seed = seed * 1103515245u + 12345u; return ((seed >> 8) & 0xffffff) / (double)0x1000000; }
static double gauss(void) { double u = rnd() + 1e-12, v = rnd(); return sqrt(-2 * log(u)) * cos(2 * M_PI * v); }
static const char *NAME[NU] = { "A", "B" };

static void event(int u, const char *kind, const char *fmt, ...)
{
    char buf[256] = "";
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(buf, sizeof buf, fmt, ap);
    va_end(ap);
    fprintf(ev, "%.3f,%s,%s,%s\n", now / 1e6, u >= 0 ? NAME[u] : "-", kind, buf);
}

/* ---------------- supply ---------------- */
static double lift_mm(double deg)
{
    double t = fmin(fmax(deg - 45.0, 0), 90) * M_PI / 180;
    return sqrt(36 * cos(t) * cos(t) + 81 * sin(t) * sin(t)) - 6;
}

static double servo_ma(unit_t *u, double ang_speed)
{
    double i = 8.0;                                      /* idle with pulses */
    if (u->overload) i += 500.0;                         /* stalled against a strong hand */
    else if (fabs(ang_speed) > 5) i += 180.0;            /* moving */
    if (u->held_from <= now / 1e6 && now / 1e6 < u->held_to) i += 40.0 * lift_mm(u->angle);   /* pushing a hand */
    return i;
}

static double current_ma(unit_t *u, double ang_speed)
{
    /* everything is linear from 5 V: the 3.3 V current is drawn from the 5 V source one to one */
    if (u->lightsleep)
        return 0.13 + 0.10;                              /* ESP32-C3 light sleep, RF off + LDO 0.06, divider 0.03, switch and sensor 0.01 */
    double i = 20.0 + 0.1;                               /* CPU */
    if (u->radio_on) i += 65.0;                          /* ESP-NOW receive, PS off */
    if (u->odr & 3) i += 0.26;                           /* BMP581 converting (peak current) */
    i += 6.0 * u->led[0] + 5.0 * u->led[1] + 5.0 * u->led[2];
    if (u->servo_en) {
        i += servo_ma(u, ang_speed);
    }
    return i + (u->ina_on ? 0.33 : 0.0005);
}

static void account(unit_t *u, double ang_speed)
{
    double dt_h = (now - u->last_power_t) / 3.6e9;
    if (dt_h > 0)
        u->mah += current_ma(u, ang_speed) * dt_h;
    u->last_power_t = now;
}

/* ---------------- physics and people ---------------- */
static int held(unit_t *u) { double t = now / 1e6; return t >= u->held_from && t < u->held_to; }

static double squeeze_force(unit_t *u)
{
    double t = now / 1e6, f = 0;
    for (int i = 0; i < u->nsq; i++) {
        squeeze_t *s = &u->sq[i];
        if (t < s->t || t > s->t + s->dur + 0.06)
            continue;
        double a = fmin(1, (t - s->t) / 0.06), b = fmin(1, (s->t + s->dur + 0.06 - t) / 0.06);
        f = fmax(f, s->force * fmin(a, b));
    }
    if (!held(u))
        return 0;
    /* holding force (picking up = a step) + hand tremor (smoothed noise) + squeezes */
    return u->grip_n + u->tremor_n * u->tremor_state + f;
}

static double gauge(unit_t *u)
{
    return 340.0 * (u->t_air - 22.0)                     /* +1 degC -> +0.34 kPa (sealed volume) */
         + 72.0 * u->sq_force                            /* the holder: 25 N firm adult ~2 kPa (CAD) */
         + (held(u) ? 225.0 : 18.0) * lift_mm(u->angle); /* own plates pushing into a hand / into air */
}

static double pressure(unit_t *u)
{
    return P0 + gauge(u) - u->leak + 2.0 * gauss();                            /* sensor 0.4-0.8 Pa, plus moving air */
}

static void add_squeeze(unit_t *u, double t, double dur, double force)
{
    if (u->nsq < 256) u->sq[u->nsq++] = (squeeze_t){ t, dur, force };
    event(u - U, "squeeze_planned", "%.3f,%.3f,%.1f", t, dur, force);
}

static void people(int k)
{
    unit_t *u = &U[k];
    double t = now / 1e6;
    if (u->agent == AG_PARENT) {
        /* sends a new pattern when it is its turn: at start, then 2 s after the child's reply ended (or 12 s) */
        static const double pat[][8] = { { 0.3, 0.4, 0.3, 0, 0, 0, 0, 0 },          /* 2 squeezes (dur, gap, dur) */
                                         { 0.25, 0.35, 0.25, 0.35, 0.6, 0, 0, 0 },  /* short short long */
                                         { 0.6, 0.5, 0.2, 0.3, 0.2, 0.3, 0.2, 0 } };/* long + 3 quick */
        static double next_t = -1;
        if (next_t < 0) next_t = u->agent_start;
        if (u->rounds_done < u->agent_rounds && t >= next_t) {
            const double *p = pat[u->rounds_done % 3];
            double s = t;
            for (int i = 0; i < 8 && p[i] > 0; i += 2) {
                add_squeeze(u, s, p[i], u->agent_force);
                s += p[i] + (i + 1 < 8 ? p[i + 1] : 0);
            }
            event(k, "pattern_sent", "%d", u->rounds_done);
            u->rounds_done++;
            next_t = s + 12.0;                            /* give up waiting for a reply after 12 s */
        }
        /* the child's reply ended (no felt squeeze for 1.5 s): next pattern 2 s later */
        if (u->nfelt && u->last_felt_end && t - u->last_felt_end / 1e6 > 1.5 && !u->felt_on) {
            next_t = fmin(next_t, t + 2.0);
            u->nfelt = 0;
        }
    } else if (u->agent == AG_CHILD) {
        /* copies what it felt: same count, durations and gaps +-20 %, after 0.6-1.2 s */
        if (u->nfelt && !u->felt_on && t - u->last_felt_end / 1e6 > 1.2) {
            double s = t + 0.6 * (1 + rnd());
            for (int i = 0; i < u->nfelt; i++) {
                double dur = (u->felt_ends[i] - u->felt_starts[i]) / 1e6 * (0.8 + 0.4 * rnd());
                add_squeeze(u, s, fmax(0.15, dur), u->agent_force);
                if (i + 1 < u->nfelt)
                    s += dur + (u->felt_starts[i + 1] - u->felt_ends[i]) / 1e6 * (0.8 + 0.4 * rnd());
            }
            event(k, "reply_planned", "%d", u->nfelt);
            u->nfelt = 0;
        }
    }
}

/* "A at 12.5 sensor 0": a chip that drops off the bus, a computer that comes and goes, a supply that drops */
static struct { double t, v; int k; char what[16]; } chg[256];
static int nchg;
static struct { double t; int k, done; char s[120]; } typed[128];     /* "A type 12.5 servo 60": a line typed at that time */
static int ntyped;
static double junk_until = 1e9;
static double junk;                    /* bad radio frames per second, heard by both units */
static uint8_t last_frame[128];
static int last_n;
static double loss_until = 1e9;

static void changes(void)
{
    for (int i = 0; i < nchg; i++) {
        if (chg[i].t < 0 || now / 1e6 < chg[i].t) continue;
        unit_t *u = &U[chg[i].k];
        int v = (int)chg[i].v;
        account(u, 0);
        if (!strcmp(chg[i].what, "sensor")) { u->sensor = v; if (v) { u->osr = 0; u->odr = 0x70; u->last_p = 0; } }   /* back after a power glitch: reset */
        else if (!strcmp(chg[i].what, "ina")) { u->ina = v; if (v) u->ina_on = 1; }   /* the current monitor; back = reset, running */
        else if (!strcmp(chg[i].what, "jam")) u->jam = v;
        else if (!strcmp(chg[i].what, "bus")) u->bus = v;
        else if (!strcmp(chg[i].what, "freeze")) u->frozen = v;   /* the program stops; PWM and pins carry on */
        else if (!strcmp(chg[i].what, "host")) u->host = v;
        else if (!strcmp(chg[i].what, "supply")) u->volts = chg[i].v;
        else if (!strcmp(chg[i].what, "grip")) u->grip_n = chg[i].v;   /* holds it tighter or looser */
        else { fprintf(stderr, "unknown change %s\n", chg[i].what); exit(1); }
        event(chg[i].k, "change", "%s %d", chg[i].what, v);
        chg[i].t = -1;
    }
    if (now / 1e6 > loss_until) loss = 0;
    if (junk > 0 && now / 1e6 < junk_until && rnd() < junk * TICK_US / 1e6) {
        uint8_t b[120];
        int n;
        if (last_n && rnd() < 0.7) {                      /* a damaged copy of a real frame (passes as the partner's) */
            n = last_n;
            memcpy(b, last_frame, n);
            for (int f = 1 + (int)(rnd() * 3); f > 0; f--) {
                int i = 3 + (int)(rnd() * (n - 3));
                if (i < 4 || i > 7) b[i] = (uint8_t)(rnd() * 256);
            }
            if (rnd() < 0.3) { b[3] = 6; n = 12 + (int)(rnd() * 76); for (int i = 12; i < n; i++) b[i] = (uint8_t)(rnd() * 256); if (n > 14 && rnd() < 0.8) { b[13] = (uint8_t)((n - 14) / 4); n = 14 + 4 * b[13]; if (n < 14) n = 14; } }
        } else {
            n = (int)(rnd() * 120);
            for (int i = 0; i < n; i++) b[i] = (uint8_t)(rnd() * 256);
        }
        for (int k = 0; k < NU; k++) {
            unit_t *v = &U[k];
            if (v->asleep || !v->radio_on || v->nrx >= 64) continue;
            v->rx[v->nrx].t = now + 1000; v->rx[v->nrx].n = n; memcpy(v->rx[v->nrx].b, b, n); v->nrx++;
            if (v->waiting && v->radio_wait && v->wake > now + 1000) v->wake = now + 1000;
        }
    }
}

/* Servo peak current (as hardware/tools/power_sim.py): 0.9 A at 5 V when told to go 12 deg or more further, less for less. */
static void supply(int k, double err)
{
    unit_t *u = &U[k];
    if (u->lightsleep) return;
    double i33 = now - u->tx_at < TICK_US && u->tx_at ? 0.35 : 0.09;
    double v = u->volts - u->ohm * ((u->servo_en ? 0.9 * fmin(1, fabs(err) / 12) : 0) + i33);
    u->v_adc = v;                                        /* seen through 36k x 100 nF (4 ms) */
    if (v - (0.3 + 1.1 * i33) < 2.51) {                   /* TLV767 dropout: 1.4 V at 1 A at most, less at less; ESP32 brownout level */
        event(k, "brownout", "%.2f", v);
        u->brownout = 1; u->servo_en = 0; u->pulse_us = 0; u->led[0] = u->led[1] = u->led[2] = 0;
    }
}

static void physics_step(void)
{
    changes();
    for (int k = 0; k < NU; k++) {
        unit_t *u = &U[k];
        double dt = TICK_US / 1e6;
        /* servo: follows the PWM when powered; unpowered, its gears and the cam's dead point hold it where it is
         * (the worst case; the plate bands may turn it back from a small squeeze) */
        double target = u->angle, speed = 0, prev = u->angle;
        if (u->servo_en && !u->asleep && u->pulse_us > 400 && u->pulse_us < 2600) {
            target = (u->pulse_us - 500) / 1900.0 * 180.0;
            speed = 600;
        }
        double d = target - u->angle, step = speed * dt;
        /* an MG90S on a 3 mm cam lever stalls at ~26 N per plate; a stronger hand holds the plates still */
        double push = held(u) ? u->sq_force + 4.0 * lift_mm(u->angle) : 0;
        int over = u->servo_en && !u->asleep && (push > SERVO_STALL_N || u->jam) && lift_mm(u->angle) > 0.2 && d > -1;
        if (over != u->overload) event(k, over ? "overload_start" : "overload_end", "%.0f", push);
        u->overload = over;
        if (over && d > 0) d = 0;
        u->angle += fmax(-step, fmin(step, d));
        /* air temperature: warms toward the hand when held */
        double tt = held(u) ? 27.0 : 22.0, tau = held(u) ? 300.0 : 600.0;
        u->t_air += (tt - u->t_air) * dt / tau;
        u->tremor_state += (-u->tremor_state * dt / 0.15) + gauss() * sqrt(2 * dt / 0.15);   /* OU, unit variance */
        u->sq_force = squeeze_force(u);
        /* what the holder feels */
        u->felt_n = held(u) ? 4.0 * lift_mm(u->angle) : 0;
        int on = u->felt_n > (u->felt_on ? 0.6 : 1.0);
        if (on != u->felt_on) {
            if (now - u->felt_change > 60000 || u->felt_change == 0) {
                u->felt_on = on;
                u->felt_change = now;
                if (on) {
                    u->felt_peak = 0;
                    if (u->nfelt < 64) u->felt_starts[u->nfelt] = now;
                    event(k, "felt_start", "");
                } else {
                    if (u->nfelt < 64) u->felt_ends[u->nfelt++] = now;
                    u->last_felt_end = now;
                    event(k, "felt_end", "%.1f", u->felt_peak);
                }
            }
        } else {
            u->felt_change = now;
        }
        if (u->felt_on) u->felt_peak = fmax(u->felt_peak, u->felt_n);
        if (u->leak_tau > 0) u->leak += (gauge(u) - u->leak) * dt / u->leak_tau;
        supply(k, target - prev);
        u->i_ma = current_ma(u, (u->angle - prev) / dt);
        /* the monitor sees the starting surge too: 0.9 A when told to go 12 deg or more further, as in supply() */
        double sv = u->servo_en && !u->asleep ? fmax(servo_ma(u, (u->angle - prev) / dt), 900 * fmin(1, fabs(target - prev) / 12)) : 0;
        if (u->ina_on) u->ina_ma += (sv - u->ina_ma) * fmin(1, dt / 0.018);
        account(u, (u->angle - prev) / dt);
        people(k);
        /* LED as seen: colour name + brightness bucket, logged on change */
        double r = u->led[0], g = u->led[1], b = u->led[2], m = fmax(r, fmax(g, b));
        char led[24] = "off";
        if (!u->asleep && m > 0.01) {
            const char *c = "white";
            if (b > 0.6 * m && r < 0.3 * m) c = "blue";
            else if (r > 0.6 * m && g < 0.15 * m && b < 0.15 * m) c = "red";
            else if (r > 0.6 * m && g >= 0.15 * m && g < 0.6 * m && b < 0.2 * m) c = "orange";
            else if (g > 0.6 * m && r < 0.3 * m && b < 0.3 * m) c = "green";
            snprintf(led, sizeof led, "%s:%s", c, m < 0.08 ? "faint" : m < 0.3 ? "dim" : m < 0.7 ? "mid" : "bright");
        }
        if (strcmp(led, u->last_led)) {
            strcpy(u->last_led, led);
            event(k, "led", "%s,%.2f,%.2f,%.2f", led, r, g, b);
        }
    }
}

/* ---------------- world API for the shims ---------------- */
static int64_t w_now(void) { return now; }

static void block(int k)
{
    unit_t *u = &U[k];
    u->waiting = 1;
    u->granted = 0;
    running = -1;
    pthread_cond_signal(&main_cv);
    while (!u->granted)
        pthread_cond_wait(&u->cv, &M);
}

static void w_wait_until(int k, int64_t t) { pthread_mutex_lock(&M); U[k].wake = t; U[k].radio_wait = 0; block(k); pthread_mutex_unlock(&M); }

static void w_wait_radio(int k, int64_t deadline)
{
    pthread_mutex_lock(&M);
    unit_t *u = &U[k];
    int64_t w = deadline;
    for (int i = 0; i < u->nrx; i++)
        if (u->rx[i].t < w) w = u->rx[i].t;
    u->wake = w > now ? w : now + 1;
    u->radio_wait = 1;
    block(k);
    pthread_mutex_unlock(&M);
}

static void w_log(int k, char level, const char *tag, const char *msg)
{
    fprintf(lg, "%10.3f %s %c (%s) %s\n", now / 1e6, NAME[k], level, tag, msg);
    if (level == 'E' || level == 'W')
        event(k, "log", "%c %s: %s", level, tag, msg);
}

static bool w_i2c_present(int k, uint8_t addr) { return addr == 0x40 ? U[k].ina : U[k].sensor && addr == 0x46; }

/* conversion time, us (datasheet table: pressure + temperature, typ) */
static int64_t conv_us(uint8_t osr)
{
    static const int p[8] = { 1000, 1700, 2900, 5400, 10400, 20400, 40400, 80400 };
    static const int t[8] = { 1000, 1100, 1500, 2100, 3300, 5800, 10800, 20800 };
    return ((osr & 0x40) ? p[(osr >> 3) & 7] : 0) + t[osr & 7];
}

/* Bring the data registers up to date: normal mode samples every 10 ms (ODR 0x0A), forced mode once. */
static void bmp_run(unit_t *u)
{
    int mode = u->odr & 3;
    if (!mode || now < u->conv_end) return;
    if (u->osr & 0x40) u->last_p = pressure(u);
    if (mode == 2) u->odr &= ~3;                         /* forced -> standby */
    else u->conv_end += ((now - u->conv_end) / 10000 + 1) * 10000;
}

/* INA232: powers up running; the last result stays in the register when it is switched off */
static void w_ina_write(int k, uint8_t reg, uint16_t val)
{
    account(&U[k], 0);
    if (reg == 0) U[k].ina_on = (val & 1) && (val & 7);
}
static uint16_t w_ina_read(int k, uint8_t reg)
{
    return reg == 0x3E ? 0x5449 : reg == 1 ? (uint16_t)(int16_t)lround(fmin(U[k].ina_ma, 1638) * 20) : 0;   /* 50 mohm, 2.5 uV */
}

static void w_i2c_write(int k, uint8_t reg, uint8_t val)
{
    unit_t *u = &U[k];
    bmp_run(u);
    if (reg == 0x7E && val == 0xB6) { u->osr = 0; u->odr = 0x70; u->last_p = 0; }
    if (reg == 0x36) u->osr = val;
    if (reg == 0x37) {
        if ((u->odr & 3) && (val & 3))
            event(k, "log", "E sim: BMP581 mode changed without standby");
        u->odr = val;
        if (val & 3) u->conv_end = now + conv_us(u->osr);
    }
}

static void w_i2c_read(int k, uint8_t reg, uint8_t *buf, size_t n)
{
    unit_t *u = &U[k];
    bmp_run(u);
    uint32_t raw = u->last_p ? (uint32_t)(u->last_p * 64 + 0.5) : 0x7F7F7F;      /* reset value */
    for (size_t i = 0; i < n; i++) {
        uint8_t r = (uint8_t)(reg + i), v = 0;
        if (r == 0x01) v = 0x50;
        else if (r == 0x28) v = 0x02;                    /* memory ready */
        else if (r >= 0x20 && r <= 0x22) v = (uint8_t)(raw >> (8 * (r - 0x20)));
        else if (r == 0x36) v = u->osr;
        else if (r == 0x37) v = u->odr;
        buf[i] = v;
    }
}

static void w_gpio_set(int k, int pin, int level)
{
    if (pin == PIN_SERVO_EN && U[k].servo_en != level) {
        U[k].servo_en = level;
        event(k, "servo_power", "%d", level);
    }
}

static int w_usb_host(int k) { return U[k].host; }

static void w_pwm(int k, int gpio, double frac, double freq)
{
    unit_t *u = &U[k];
    if (gpio == PIN_PWM) u->pulse_us = freq > 0 ? frac * 1e6 / freq : 0;
    else if (gpio == PIN_LED_R) u->led[0] = 1 - frac;      /* LED cathode: low = on */
    else if (gpio == PIN_LED_G) u->led[1] = 1 - frac;
    else if (gpio == PIN_LED_B) u->led[2] = 1 - frac;
}

static int w_adc_mv(int k, int ch) { return ch == 0 ? (int)(U[k].v_adc * 1000 * 56 / 156) : 0; }

static void w_radio_on(int k, bool on, int ch) { U[k].radio_on = on; U[k].channel = ch; }

static void w_radio_send(int k, const uint8_t *d, int n)
{
    double t = now / 1e6;
    if (t >= out_from && t < out_to) return;                       /* out of range */
    U[k].tx_at = now;
    event(k, "tx", "%d", n >= 4 ? d[3] : -1);
    if (n <= (int)sizeof last_frame) { memcpy(last_frame, d, n); last_n = n; }
    for (int j = 0; j < NU; j++) {
        unit_t *v = &U[j];
        if (j == k || v->asleep || !v->radio_on || v->channel != U[k].channel || rnd() < loss || v->nrx >= 64)
            continue;
        int64_t at = now + 1500 + (int64_t)(rnd() * 1000);            /* ESP-NOW: ~2 ms */
        v->rx[v->nrx].t = at; v->rx[v->nrx].n = n; memcpy(v->rx[v->nrx].b, d, n); v->nrx++;
        if (v->waiting && v->radio_wait && v->wake > at) v->wake = at;
    }
}

static int w_radio_take(int k, uint8_t *buf, int max)
{
    unit_t *u = &U[k];
    for (int i = 0; i < u->nrx; i++)
        if (u->rx[i].t <= now) {
            int n = u->rx[i].n < max ? u->rx[i].n : max;
            memcpy(buf, u->rx[i].b, n);
            memmove(&u->rx[i], &u->rx[i + 1], (u->nrx - i - 1) * sizeof u->rx[0]);
            u->nrx--;
            return n;
        }
    return -1;
}

static void w_deep_sleep(int k, int64_t us)
{
    unit_t *u = &U[k];
    account(u, 0);
    u->asleep = 1; u->servo_en = 0; u->pulse_us = 0; u->led[0] = u->led[1] = u->led[2] = 0; u->nrx = 0;
    u->sleeps++;
    event(k, "sleep", "%lld", (long long)us);
}

static void w_light_sleep(int k, bool on)
{
    unit_t *u = &U[k];
    account(u, 0);
    u->lightsleep = on;
    if (!on) u->mah += 20.0 * 0.0012 / 3600.0;          /* wake-up + I2C: ~1.2 ms at 20 mA */
}

static bool w_browned_out(int k) { bool b = U[k].brownout; U[k].brownout = 0; return b; }
static int w_typed(int k)
{
    for (int i = 0; i < ntyped; i++) {
        if (typed[i].k != k || now / 1e6 < typed[i].t || typed[i].done < 0) continue;
        int c = (unsigned char)typed[i].s[typed[i].done];
        typed[i].done = c ? typed[i].done + 1 : -1;
        return c ? c : '\n';
    }
    return -1;
}
static int w_bus(int k) { return U[k].bus; }
static void w_bus_cleared(int k) { U[k].bus = 0; event(k, "bus_cleared", ""); }
static void w_loop_gap(int k, double ms)
{
    U[k].gaps++;
    if (ms > U[k].gap_max) U[k].gap_max = ms;
    if (ms > 25 || ms < 15) { U[k].gaps_late++; event(k, "loop_gap", "%.1f", ms); }   /* meant to be 20 ms */
}
static bool w_frozen(int k) { return U[k].frozen; }
static void w_chip_reset(int k)
{
    unit_t *u = &U[k];
    account(u, 0);
    event(k, u->frozen ? "watchdog" : "restart", "");
    u->frozen = 0; u->pulse_us = 0; u->led[0] = u->led[1] = u->led[2] = 0; u->nrx = 0; u->radio_on = 0; u->lightsleep = 0;
    if (u->servo_en) event(k, "servo_power", "0");
    u->servo_en = 0;                                     /* SERVO_EN floats: its pull-down switches the servo off */
}
static int64_t w_uptime(int k) { return (int64_t)(U[k].uptime_s * 1e6); }

static const world_api_t API = { w_now, w_wait_until, w_wait_radio, w_log, w_i2c_present, w_i2c_write, w_i2c_read, w_ina_write, w_ina_read, w_browned_out, w_typed, w_bus, w_bus_cleared, w_loop_gap, w_frozen, w_chip_reset, w_uptime,
                                 w_gpio_set, w_usb_host, w_pwm, w_adc_mv, w_radio_on, w_radio_send, w_radio_take,
                                 w_deep_sleep, w_light_sleep };

static void *thread_main(void *arg)
{
    int k = (int)(intptr_t)arg;
    pthread_mutex_lock(&M);
    U[k].wake = (int64_t)(U[k].start_s * 1e6);
    registered++;
    pthread_cond_signal(&main_cv);
    U[k].waiting = 1;
    while (!U[k].granted) pthread_cond_wait(&U[k].cv, &M);
    pthread_mutex_unlock(&M);
    event(k, "boot", "power on");
    if (k == 0) uA_sim_unit_run(&API, 0); else uB_sim_unit_run(&API, 1);
    return NULL;
}

/* ---------------- scenario parsing ---------------- */
static void parse(const char *path)
{
    FILE *f = fopen(path, "r");
    if (!f) { perror(path); exit(1); }
    char line[512];
    for (int k = 0; k < NU; k++) {
        U[k].sensor = 1; U[k].ina = U[k].ina_on = 1; U[k].volts = 5.0; U[k].ohm = CABLE_R; U[k].held_from = 0; U[k].held_to = 1e9; U[k].t_air = 22;
        U[k].angle = 45; U[k].agent_force = 15; U[k].agent_rounds = 3; U[k].channel = 1;
    }
    while (fgets(line, sizeof line, f)) {
        char *h = strchr(line, '#');
        if (h && !strstr(line, " type ")) *h = 0;
        char a[32], b[32];
        double x, y, z;
        int k;
        if (sscanf(line, "duration %lf", &x) == 1) T_end = x;
        else if (sscanf(line, "seed %u", &seed) == 1) {}
        else if (sscanf(line, "loss %lf", &x) == 1) loss = x;
        else if (sscanf(line, "junk %lf", &x) == 1) junk = x;
        else if (sscanf(line, "junk_until %lf", &x) == 1) junk_until = x;
        else if (sscanf(line, "loss_until %lf", &x) == 1) loss_until = x;
        else if (sscanf(line, "out_of_range %lf %lf", &x, &y) == 2) { out_from = x; out_to = y; }
        else if (sscanf(line, "%31s %31s", a, b) == 2 && (!strcmp(a, "A") || !strcmp(a, "B"))) {
            k = a[0] - 'A';
            unit_t *u = &U[k];
            char *p = line + 1;
            int off = 0;
            if (sscanf(p, " type %lf %n", &x, &off) == 1 && off && ntyped < 128) {
                typed[ntyped].t = x; typed[ntyped].k = k;
                snprintf(typed[ntyped++].s, sizeof typed[0].s, "%s", strtok(p + off, "\r\n") ? p + off : "");
            }
            else if (sscanf(p, " start %lf", &x) == 1) u->start_s = x;
            else if (sscanf(p, " at %lf %15s %lf", &x, b, &y) == 3 && nchg < 256) {   /* a fault or a change at a given time */
                chg[nchg].t = x; chg[nchg].k = k; chg[nchg].v = y; strcpy(chg[nchg++].what, b);
            }
            else if (sscanf(p, " cable_ohm %lf", &x) == 1) u->ohm = x;
            else if (sscanf(p, " uptime_days %lf", &x) == 1) u->uptime_s = x * 86400;
            else if (sscanf(p, " held %lf %lf", &x, &y) == 2) { u->held_from = x; u->held_to = y; }
            else if (sscanf(p, " host %d", &u->host) == 1) {}
            else if (sscanf(p, " supply %lf", &x) == 1) u->volts = x;
            else if (sscanf(p, " leak %lf", &x) == 1) u->leak_tau = x;
            else if (sscanf(p, " sensor %d", &u->sensor) == 1) {}
            else if (sscanf(p, " grip %lf", &x) == 1) u->grip_n = x;
            else if (sscanf(p, " angle %lf", &x) == 1) u->angle = x;      /* unplugged in mid-push: the plates were left out */
            else if (sscanf(p, " tremor %lf", &x) == 1) u->tremor_n = x;
            else if (sscanf(p, " squeeze %lf %lf %lf", &x, &y, &z) == 3) add_squeeze(u, x, y, z);
            else if (sscanf(p, " parent %lf %lf %d", &x, &y, &u->agent_rounds) == 3) { u->agent = AG_PARENT; u->agent_start = x; u->agent_force = y; }
            else if (sscanf(p, " child %lf", &x) == 1) { u->agent = AG_CHILD; u->agent_force = x; }
        }
    }
    fclose(f);
}

int main(int argc, char **argv)
{
    if (argc < 3) { fprintf(stderr, "usage: sim scenario.txt out_prefix\n"); return 2; }
    char p[512];
    snprintf(p, sizeof p, "%s.events.csv", argv[2]); ev = fopen(p, "w");
    snprintf(p, sizeof p, "%s.log", argv[2]); lg = fopen(p, "w");
    fprintf(ev, "t,unit,kind,data\n");
    parse(argv[1]);
    pthread_t th[NU];
    pthread_mutex_lock(&M);
    for (int k = 0; k < NU; k++) {
        pthread_cond_init(&U[k].cv, NULL);
        pthread_create(&th[k], NULL, thread_main, (void *)(intptr_t)k);
    }
    while (registered < NU) pthread_cond_wait(&main_cv, &M);
    int64_t next_tick = 0, end = (int64_t)(T_end * 1e6);
    while (now < end) {
        int best = -1;
        for (int k = 0; k < NU; k++)
            if (U[k].waiting && (best < 0 || U[k].wake < U[best].wake)) best = k;
        if (best < 0 || next_tick <= U[best].wake) {
            now = next_tick;
            next_tick += TICK_US;
            physics_step();
            continue;
        }
        unit_t *u = &U[best];
        if (u->wake > now) now = u->wake;
        if (u->asleep) {
            u->asleep = 0; u->boots++;
            u->last_power_t = now;
            event(best, "wake", "");
        }
        u->waiting = 0;
        u->granted = 1;
        running = best;
        pthread_cond_signal(&u->cv);
        while (running >= 0) pthread_cond_wait(&main_cv, &M);
    }
    for (int k = 0; k < NU; k++) {
        account(&U[k], 0);
        printf("unit %s: %.2f mAh used from the 5 V source (%.2f mA average), %d sleeps\n", NAME[k],
               U[k].mah, U[k].mah / (T_end / 3600.0), U[k].sleeps);
        fprintf(ev, "%.3f,%s,summary,%.4f\n", T_end, NAME[k], U[k].mah);
        fprintf(ev, "%.3f,%s,loops,%ld,%ld,%.1f\n", T_end, NAME[k], U[k].gaps, U[k].gaps_late, U[k].gap_max);
    }
    fflush(ev); fflush(lg); fflush(stdout);
    _exit(0);
}
