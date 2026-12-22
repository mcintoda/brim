cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
# Older ESP-IDFs have an ESP-NOW memory bug (CVE-2025-52471: fixed in 5.3.4 and 5.4.2), and up to 5.3.1 an ESP32-C3
# of revision v1.1 reboots for ever with the USB console (AR2025-006). See docs/errata.md.
set(idf "${IDF_VERSION_MAJOR}.${IDF_VERSION_MINOR}.${IDF_VERSION_PATCH}")
if(idf VERSION_LESS 5.3.4 OR (idf VERSION_GREATER_EQUAL 5.4 AND idf VERSION_LESS 5.4.2))
    message(FATAL_ERROR "ESP-IDF ${idf} has known bugs that affect this device: use v5.3.6 (docs/errata.md)")
endif()
project(squeeze)
