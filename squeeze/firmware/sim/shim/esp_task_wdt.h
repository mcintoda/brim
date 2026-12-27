#pragma once
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
esp_err_t esp_task_wdt_add(void *task);   /* NULL: the calling task */
esp_err_t esp_task_wdt_reset(void);
