#include "fixture.h"

uint32_t ring_count(uint32_t head, uint32_t tail, uint32_t capacity) {
    return head >= tail ? head - tail : capacity - tail + head;
}

int32_t ring_push(int32_t *items, uint32_t capacity, uint32_t *head, int32_t value) {
    (void)items; (void)capacity; (void)head; (void)value; return 0;
}
int32_t ring_pop(const int32_t *items, uint32_t capacity, uint32_t *tail, int32_t *value) {
    (void)items; (void)capacity; (void)tail; (void)value; return 0;
}
int32_t ring_find(const int32_t *items, uint32_t capacity, uint32_t head, uint32_t tail, int32_t value) {
    (void)items; (void)capacity; (void)head; (void)tail; (void)value; return 0;
}
uint8_t rotate8(uint8_t value, uint32_t amount) { (void)value; (void)amount; return 0; }
