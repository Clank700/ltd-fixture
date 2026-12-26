#include "fixture.h"

uint32_t crc32_byte(uint32_t crc, uint8_t value) { (void)crc; (void)value; return 0; }

uint32_t popcount32(uint32_t value) {
    value = value - ((value >> 1) & 0x55555555u);
    value = (value & 0x33333333u) + ((value >> 2) & 0x33333333u);
    value = (value + (value >> 4)) & 0x0f0f0f0fu;
    return (value * 0x01010101u) >> 24;
}

int32_t zigzag_decode(uint32_t value) {
    return (int32_t)(value >> 1) ^ -(int32_t)(value & 1u);
}
int32_t median3(int32_t a, int32_t b, int32_t c) { (void)a; (void)b; (void)c; return 0; }
