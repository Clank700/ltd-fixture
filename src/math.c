#include "fixture.h"

uint16_t checksum16(const uint8_t *data, uint32_t length) {
    uint32_t sum = 0;
    for (uint32_t i = 0; i < length; ++i) {
        sum += data[i];
        sum = (sum & 0xffffu) + (sum >> 16);
    }
    return (uint16_t)~sum;
}

int32_t clamp_i16(int32_t value, int32_t low, int32_t high) {
    if (value < low) return low;
    if (value > high) return high;
    return value;
}

int32_t q16_mul(int32_t left, int32_t right) {
    return (int32_t)(((int64_t)left * right) >> 16);
}
uint32_t isqrt32(uint32_t value) { (void)value; return 0; }
uint32_t lerp_q8(uint32_t from, uint32_t to, uint32_t amount) {
    int32_t delta = (int32_t)(to - from);
    return from + (uint32_t)((delta * (int32_t)amount) >> 8);
}
