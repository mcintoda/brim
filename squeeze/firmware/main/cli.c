#include "cli.h"

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "hw.h"
#include "settings.h"

#define LINE_MAX_N 80
#define PER_TURN   64        /* characters taken per turn of the main loop */

void cli_print(const char *fmt, ...)
{
    char b[320];
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(b, sizeof b, fmt, ap);
    va_end(ap);
    if (n > 0)
        usb_write(b, n < (int)sizeof b ? n : (int)sizeof b - 1);
}

static bool number(const char *s, long lo, long hi, long *v)
{
    char *end;
    if (!s || !*s)
        return false;
    *v = strtol(s, &end, 10);
    return !*end && *v >= lo && *v <= hi;
}

static void help(void)
{
    cli_print("status               supply, pressure, servo, partner, restarts\n"
              "servo <deg> | off    move the plates to a servo angle, for 10 s at most\n");
    cli_print("push [pct] [ms]      feel a squeeze as if the partner sent it (100 %%, 800 ms)\n"
              "squeeze [ms] [Pa]    send one to the partner as if you squeezed (800 ms, 1200 Pa)\n");
    cli_print("led <RRGGBB> | off   show a color for 10 s, like led FF8000\n"
              "trace on | off       live readings, 5 a second\n");
    cli_print("set [name [value]]   show or change settings\n"
              "save                 keep the changed settings; without it a restart forgets them\n"
              "defaults             all settings back to the built-in values (then save)\n");
    cli_print("crash [clear]        what the last crash or freeze left behind\n"
              "selftest             restart and run the self-test: the plates move\n"
              "reboot               restart without it\n"
              "freeze               test the watchdog: the software hangs, and must restart after 3 s\n");
}

static void show(int i)
{
    cli_print("%-11s %5d   %d..%d, default %d: %s\n", SETTINGS[i].name, setting(i), SETTINGS[i].min, SETTINGS[i].max, SETTINGS[i].def,
              SETTINGS[i].help);
}

static void change(int i, const char *arg)
{
    long v;
    if (!number(arg, -1000000, 1000000, &v) || !setting_change(i, v))
        cli_print("%s takes %d to %d\n", SETTINGS[i].name, SETTINGS[i].min, SETTINGS[i].max);
    else
        cli_print("%s = %ld%s\n", SETTINGS[i].name, v, settings_unsaved() ? " (not saved yet)" : "");
}

/* Writing flash stops the main loop, and with it the stall protection, for up to about a second. */
static bool plates_in(const cli_req_t *r)
{
    if (r->plates_out)
        cli_print("not while the plates are out: servo off, then try again\n");
    return !r->plates_out;
}

static void run(char *line, cli_req_t *r, uint32_t now)
{
    char *arg[4] = { 0 }, *save = NULL;
    int n = 0;
    for (char *t = strtok_r(line, " \t", &save); t; t = strtok_r(NULL, " \t", &save)) {
        if (n == 4) {
            cli_print("too many words\n");
            return;
        }
        arg[n++] = t;
    }
    if (!n)
        return;
    const char *c = arg[0];
    long a, b;
    if (!strcmp(c, "help") || !strcmp(c, "?")) {
        help();
    } else if (!strcmp(c, "status")) {
        r->status = true;
    } else if (!strcmp(c, "servo")) {
        int lo = setting(SET_REST), hi = lo + setting(SET_SWELL);
        if (arg[1] && !strcmp(arg[1], "off")) {
            r->servo = false;
        } else if (number(arg[1], lo, hi, &a)) {
            r->servo = true;
            r->servo_deg = (float)a;
            r->servo_until = now + CLI_SERVO_MS;
        } else {
            cli_print("servo takes %d (plates in) to %d (full squeeze), or off\n", lo, hi);
        }
    } else if (!strcmp(c, "push")) {
        a = 100; b = 800;
        if ((arg[1] && !number(arg[1], 10, 100, &a)) || (arg[2] && !number(arg[2], 100, 4000, &b))) {
            cli_print("push takes 10 to 100 %% and 100 to 4000 ms\n");
            return;
        }
        r->push_pct = (int)a;
        r->push_ms = (int)b;
    } else if (!strcmp(c, "squeeze")) {
        a = 800; b = 1200;
        if ((arg[1] && !number(arg[1], 100, 4000, &a)) || (arg[2] && !number(arg[2], 100, 3000, &b))) {
            cli_print("squeeze takes 100 to 4000 ms and 100 to 3000 Pa\n");
            return;
        }
        r->squeeze_until = now + (uint32_t)a;
        r->squeeze_pa = (float)b;
    } else if (!strcmp(c, "led")) {
        if (arg[1] && !strcmp(arg[1], "off")) {
            r->led = false;
        } else if (arg[1] && strlen(arg[1]) == 6 && strspn(arg[1], "0123456789abcdefABCDEF") == 6) {
            r->led = true;
            r->led_rgb = (uint32_t)strtoul(arg[1], NULL, 16);
            r->led_until = now + 10000;
        } else {
            cli_print("led takes a color like FF8000, or off\n");
        }
    } else if (!strcmp(c, "trace")) {
        if (arg[1] && (!strcmp(arg[1], "on") || !strcmp(arg[1], "off")))
            setting_change(SET_TRACE, !strcmp(arg[1], "on"));
        else
            cli_print("trace on, or trace off\n");
    } else if (!strcmp(c, "set")) {
        int i = arg[1] ? setting_find(arg[1]) : -1;
        if (!arg[1])
            for (int k = 0; k < SET_COUNT; k++)
                show(k);
        else if (i < 0)
            cli_print("no setting is called %s: type set\n", arg[1]);
        else if (!arg[2])
            show(i);
        else
            change(i, arg[2]);
        if (!arg[1] && settings_unsaved())
            cli_print("there are changes that are not saved\n");
    } else if (!strcmp(c, "save")) {
        if (plates_in(r))
            cli_print(settings_save() ? "saved\n" : "NOT saved: the flash storage failed\n");
    } else if (!strcmp(c, "defaults")) {
        settings_default();
        cli_print("back to the built-in values; type save to keep them\n");
    } else if (!strcmp(c, "crash")) {
        if (!arg[1])
            crash_show();
        else if (strcmp(arg[1], "clear"))
            cli_print("crash, or crash clear\n");
        else if (plates_in(r))
            crash_clear();
    } else if (!strcmp(c, "freeze")) {
        r->freeze = true;
    } else if (!strcmp(c, "reboot") || !strcmp(c, "selftest")) {
        r->restart = true;
        r->selftest = *c == 's';
    } else {
        cli_print("no such command: %s. Type help\n", c);
    }
}

void cli_poll(cli_req_t *r, uint32_t now)
{
    static char line[LINE_MAX_N];
    static int n, esc;
    static bool hello, too_long;
    if (!power_computer()) {
        n = esc = 0;
        hello = too_long = false;
        return;
    }
    if (!hello) {
        hello = true;
        cli_print("type help for the commands\n> ");
    }
    for (int i = 0; i < PER_TURN; i++) {
        int ch = usb_getc();
        if (ch < 0)
            return;
        if (ch == '\t')
            ch = ' ';
        if (esc && ch != '\n' && ch != '\r') {                        /* arrow keys and the like: ESC [ ... letter */
            esc = esc == 1 && ch == '[' ? 2 : esc == 2 && !(ch >= '@' && ch <= '~') ? 2 : 0;
        } else if (ch == 27) {
            esc = 1;
        } else if (ch == '\n' || ch == '\r') {
            usb_write("\n", 1);
            line[n] = 0;
            if (too_long)
                cli_print("that line is too long\n");
            else
                run(line, r, now);
            n = esc = 0;
            too_long = false;
            if (!r->status)
                cli_print("> ");
            return;                             /* one command per turn */
        } else if (ch == 8 || ch == 127) {
            if (n > 0) {
                n--;
                usb_write("\b \b", 3);
            }
        } else if (ch == 3 || ch == 21) {       /* Ctrl-C, Ctrl-U: forget the line */
            n = 0;
            too_long = false;
            usb_write("\n> ", 3);
        } else if (ch >= ' ' && ch < 127) {
            if (n < LINE_MAX_N - 1) {
                char out = (char)ch;
                line[n++] = out;
                usb_write(&out, 1);
            } else {
                too_long = true;
            }
        }
    }
}
