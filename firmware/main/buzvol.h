// Buzzer volume -> phase between the two pins that drive the disc. Pure arithmetic, tested on the host.
#pragma once
#include <math.h>

#define BUZ_RES       256                 // counts in one period (8-bit LEDC)
#define BUZ_PCT_MIN   20                  // never off: when the phone alert fails, this beep is the only warning
#define BUZ_PCT_MAX   100

static inline int buz_pct_clamp(int pct) { return pct < BUZ_PCT_MIN ? BUZ_PCT_MIN : pct > BUZ_PCT_MAX ? BUZ_PCT_MAX : pct; }

// Both pins stay at 50 % duty, so the disc never sees DC (changing the duty would put DC on it). Pin B is inverted:
// 0 counts late = exact antiphase = loudest, half a period late = both pins alike = silent. The tone's amplitude goes
// with sin(phase / 2); the 1.5 power makes the steps sound more even (50 % is about -9 dB, 20 % about -21 dB).
static inline int buz_hpoint(int pct)
{
    float amp = powf(buz_pct_clamp(pct) / 100.f, 1.5f);
    return (int)lroundf(BUZ_RES / 2 * (1.f - 2.f * asinf(amp > 1.f ? 1.f : amp) / 3.14159265f));
}
