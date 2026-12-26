#ifndef LTD_FIXTURE_H
#define LTD_FIXTURE_H

#include <stdint.h>

uint16_t checksum16(const uint8_t *data, uint32_t length);
int32_t clamp_i16(int32_t value, int32_t low, int32_t high);
int32_t q16_mul(int32_t left, int32_t right);
uint32_t isqrt32(uint32_t value);
uint32_t lerp_q8(uint32_t from, uint32_t to, uint32_t amount);
uint32_t ring_count(uint32_t head, uint32_t tail, uint32_t capacity);
int32_t ring_push(int32_t *items, uint32_t capacity, uint32_t *head, int32_t value);
int32_t ring_pop(const int32_t *items, uint32_t capacity, uint32_t *tail, int32_t *value);
int32_t ring_find(const int32_t *items, uint32_t capacity, uint32_t head, uint32_t tail, int32_t value);
uint8_t rotate8(uint8_t value, uint32_t amount);
uint32_t crc32_byte(uint32_t crc, uint8_t value);
uint32_t popcount32(uint32_t value);
int32_t zigzag_decode(uint32_t value);
int32_t median3(int32_t a, int32_t b, int32_t c);

#endif
