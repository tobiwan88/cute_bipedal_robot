/* Bus test against simulated STS3215 servos (mock HAL answers PING/READ/WRITE/SYNC_READ, stores SYNC_WRITE). */
#include "sts_bus.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint8_t mem[0x50];
} servo_t;
static servo_t sv[256];
static uint8_t rxq[512];
static size_t rxn, rxr;
static size_t bytes_on_bus;

static void reply(uint8_t id, const uint8_t* d, uint8_t n) {
    uint8_t p[40];
    p[0] = 0xFF;
    p[1] = 0xFF;
    p[2] = id;
    p[3] = n + 2;
    p[4] = 0;
    memcpy(&p[5], d, n);
    p[5 + n] = sts_checksum(&p[2], 3u + n);
    memcpy(&rxq[rxn], p, 6u + n);
    rxn += 6u + n;
    bytes_on_bus += 6u + n;
}

static int mock_write(void* ctx, const uint8_t* p, size_t n) {
    (void)ctx;
    bytes_on_bus += n;
    assert(p[0] == 0xFF && p[1] == 0xFF && sts_checksum(&p[2], n - 3) == p[n - 1]);
    uint8_t id = p[2], ins = p[4];
    const uint8_t* prm = &p[5];
    uint8_t np = (uint8_t)(p[3] - 2);
    switch (ins) {
    case STS_PING:
        if (sv[id].mem[STS_REG_ID] == id) reply(id, NULL, 0);
        break;
    case STS_READ:
        reply(id, &sv[id].mem[prm[0]], prm[1]);
        break;
    case STS_WRITE:
        if (prm[0] < 0x28 && sv[id].mem[STS_REG_LOCK] != 0) break; /* EEPROM locked: ignore silently */
        memcpy(&sv[id].mem[prm[0]], &prm[1], np - 1u);
        if (id != STS_BROADCAST) reply(id, NULL, 0);
        break;
    case STS_SYNC_WRITE: {
        uint8_t a = prm[0], l = prm[1];
        for (uint8_t i = 2; i + l < np + 1; i += (uint8_t)(l + 1))
            memcpy(&sv[prm[i]].mem[a], &prm[i + 1], l);
        break;
    }
    case STS_SYNC_READ:
        for (uint8_t i = 2; i < np; i++)
            if (sv[prm[i]].mem[STS_REG_ID] == prm[i] && prm[i] != 4) reply(prm[i], &sv[prm[i]].mem[prm[0]], prm[1]);
        break;
    }
    return (int)n;
}

static int mock_read(void* ctx, uint8_t* d, size_t n, uint32_t to) {
    (void)ctx;
    (void)to;
    size_t k = rxn - rxr < n ? rxn - rxr : n;
    memcpy(d, &rxq[rxr], k);
    rxr += k;
    return (int)k;
}

int main(void) {
    sts_hal_t h = {NULL, mock_write, mock_read};
    uint8_t ping[6];
    sts_build(1, STS_PING, NULL, 0, ping);
    const uint8_t ref[6] = {0xFF, 0xFF, 0x01, 0x02, 0x01, 0xFB}; /* Feetech manual example */
    assert(memcmp(ping, ref, 6) == 0);

    uint8_t ids[5] = {1, 2, 3, 4, 5};
    for (int i = 0; i < 5; i++) {
        sv[ids[i]].mem[STS_REG_ID] = ids[i];
        sv[ids[i]].mem[STS_REG_LOCK] = 1;
        sv[ids[i]].mem[STS_REG_RETURN_DELAY] = 250;
    }
    for (int i = 0; i < 5; i++)
        assert(sts_ping(&h, ids[i]) == 0);
    assert(sts_ping(&h, 9) != 0); /* absent servo times out */

    assert(sts_set_return_delay_zero(&h, 2) == 0);
    uint8_t rd = 99;
    assert(sts_read(&h, 2, STS_REG_RETURN_DELAY, &rd, 1) == 0 && rd == 0);
    uint8_t lk;
    sts_read(&h, 2, STS_REG_LOCK, &lk, 1);
    assert(lk == 1); /* relocked */

    int16_t goal[5];
    for (int i = 0; i < 5; i++)
        goal[i] = sts_rad_to_ticks(-0.26f + 0.1f * i);
    bytes_on_bus = 0;
    assert(sts_sync_write_pos(&h, ids, goal, 5) == 0);
    for (int i = 0; i < 5; i++) { /* servo "moves": copy goal into present, add speed/load */
        memcpy(&sv[ids[i]].mem[STS_REG_PRESENT_POS], &sv[ids[i]].mem[STS_REG_GOAL_POS], 2);
        uint16_t spd = 0x8000 | 120, load = 0x400 | 55; /* -120 ticks/s, -5.5 % */
        sv[ids[i]].mem[STS_REG_PRESENT_SPEED] = spd & 0xFF;
        sv[ids[i]].mem[STS_REG_PRESENT_SPEED + 1] = spd >> 8;
        sv[ids[i]].mem[STS_REG_PRESENT_LOAD] = load & 0xFF;
        sv[ids[i]].mem[STS_REG_PRESENT_LOAD + 1] = load >> 8;
    }
    sts_state_t st[5];
    int good = sts_sync_read_state(&h, ids, 5, st);
    assert(good == 4 && !st[3].ok); /* servo 4 is set to not answer */
    for (int i = 0; i < 5; i++)
        if (st[i].ok) {
            assert(st[i].pos == goal[i]);
            assert(st[i].speed == -120 && st[i].load == -55);
        }
    printf("one leg cycle: %zu bytes on the bus (4 of 5 replied); budget %u us for 5 servos at 1 Mbps (cycle 4000 us "
           "at 250 Hz)\n",
           bytes_on_bus,
           sts_cycle_us(5));
    assert(sts_cycle_us(5) < 4000);
    float back = sts_ticks_to_rad(sts_rad_to_ticks(0.5236f));
    assert(back > 0.520f && back < 0.527f);
    printf("test_sts: all passed\n");
    return 0;
}
