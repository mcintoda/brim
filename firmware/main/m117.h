// Mysentech M117 family temperature sensor: the arithmetic, kept free of hardware so the host tests can run it.
// Datasheet V4.3 (2025-08), sections 9.1 and 11.
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define M117_CMD_CONVERT 0xCC44

// CRC-8, polynomial 0x31, start value 0xFF: the datasheet's example is BE EF -> 92
static inline uint8_t m117_crc8(const uint8_t *p, int n)
{
    uint8_t c = 0xFF;
    while (n--) {
        c ^= *p++;
        for (int i = 0; i < 8; i++) c = (c & 0x80) ? (uint8_t)((c << 1) ^ 0x31) : (uint8_t)(c << 1);
    }
    return c;
}

// msb, lsb, crc -> degrees C. A raw value of 0 is 40 degrees C, not 0. False if the checksum is wrong.
static inline bool m117_decode(const uint8_t b[3], float *temp_c)
{
    if (m117_crc8(b, 2) != b[2]) return false;
    *temp_c = 40.0f + (int16_t)((b[0] << 8) | b[1]) / 256.0f;
    return true;
}
