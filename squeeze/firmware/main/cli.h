/* Command line on the USB console (docs/design.md section 9). Type `help`. Works only while a computer is plugged in.
 *
 * It runs inside the main loop, not in a task of its own: cli_poll() reads what was typed and either answers at once or
 * leaves a request, which the loop carries out with all of its protection (stall, grip, supply, watchdog) in force. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define CLI_SERVO_MS 10000   /* the plates go back by themselves after this long */

typedef struct {
    bool plates_out;             /* from the loop: no writing to flash now */
    bool status;                 /* print the status */
    bool restart, selftest;      /* restart; run the self-test after it */
    bool freeze;                 /* stop feeding the watchdog, to test it */
    bool servo; float servo_deg; uint32_t servo_until;
    bool led; uint32_t led_rgb; uint32_t led_until;
    uint32_t squeeze_until; float squeeze_pa;     /* pretend that the holder squeezes */
    int push_ms; int push_pct;                    /* pretend that the partner does */
} cli_req_t;

void cli_poll(cli_req_t *r, uint32_t now_ms);
void cli_print(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
