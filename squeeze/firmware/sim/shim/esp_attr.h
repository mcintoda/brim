#pragma once
#define RTC_DATA_ATTR
#define RTC_NOINIT_ATTR __attribute__((section("rtc_noinit")))   /* kept through a restart; other variables are not (shim.c) */
#define IRAM_ATTR
