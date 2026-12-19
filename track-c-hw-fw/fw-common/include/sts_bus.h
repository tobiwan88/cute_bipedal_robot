/* sts_bus: Feetech STS3215 half-duplex TTL bus driver (C99, HAL-agnostic).
 * Packet: FF FF ID LEN INSTR PARAMS... CHK,  CHK = ~(ID+LEN+INSTR+PARAMS) & 0xFF,  LEN = nparams + 2.
 * STS series stores 16-bit values little-endian. Register addresses follow Feetech's SMS/STS memory table:
 * VERIFY them against the table for your servo firmware before writing EEPROM.
 * Bring it up on the USB bus adapter first (hal = PC serial), then on the STM32 (hal = USART + DIR pin). */
#ifndef STS_BUS_H
#define STS_BUS_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum {
    STS_PING = 0x01,
    STS_READ = 0x02,
    STS_WRITE = 0x03,
    STS_REG_WRITE = 0x04,
    STS_ACTION = 0x05,
    STS_SYNC_READ = 0x82,
    STS_SYNC_WRITE = 0x83,
    STS_BROADCAST = 0xFE
};

enum { /* STS3215 memory table (EEPROM < 0x28, RAM >= 0x28) */
       STS_REG_ID = 0x05,
       STS_REG_BAUD = 0x06,
       STS_REG_RETURN_DELAY = 0x07,
       STS_REG_RESPONSE_LEVEL = 0x08,
       STS_REG_MIN_ANGLE = 0x09,
       STS_REG_MAX_ANGLE = 0x0B,
       STS_REG_TORQUE_ENABLE = 0x28,
       STS_REG_ACC = 0x29,
       STS_REG_GOAL_POS = 0x2A,
       STS_REG_GOAL_TIME = 0x2C,
       STS_REG_GOAL_SPEED = 0x2E,
       STS_REG_LOCK = 0x37,
       STS_REG_PRESENT_POS = 0x38,
       STS_REG_PRESENT_SPEED = 0x3A,
       STS_REG_PRESENT_LOAD = 0x3C,
       STS_REG_PRESENT_VOLT = 0x3E,
       STS_REG_PRESENT_TEMP = 0x3F,
       STS_REG_MOVING = 0x42,
       STS_REG_PRESENT_CURRENT = 0x45
};

#define STS_TICKS_PER_REV 4096
#define STS_CENTER 2048
#define STS_MAX_IDS 8

typedef struct {
    void* ctx;
    /* transmit n bytes; the HAL must switch DIR to TX before and back to RX after the last stop bit */
    int (*write)(void* ctx, const uint8_t* d, size_t n);
    /* read exactly n bytes or time out; returns bytes read */
    int (*read)(void* ctx, uint8_t* d, size_t n, uint32_t timeout_us);
} sts_hal_t;

typedef struct {   /* one block of state read with sync read (6 bytes from PRESENT_POS) */
    int16_t pos;   /* ticks, 0..4095 */
    int16_t speed; /* ticks/s, sign-magnitude on the wire, converted */
    int16_t load;  /* 0.1 % of max, signed */
    bool ok;
} sts_state_t;

size_t sts_build(uint8_t id, uint8_t instr, const uint8_t* params, uint8_t np, uint8_t* out);
uint8_t sts_checksum(const uint8_t* pkt_from_id, size_t n);

int sts_ping(const sts_hal_t* h, uint8_t id);
int sts_write(const sts_hal_t* h, uint8_t id, uint8_t addr, const uint8_t* d, uint8_t n);
int sts_read(const sts_hal_t* h, uint8_t id, uint8_t addr, uint8_t* d, uint8_t n);
/* one packet sets goal position for all servos on the bus (no reply) */
int sts_sync_write_pos(const sts_hal_t* h, const uint8_t* ids, const int16_t* pos, uint8_t count);
/* one request, `count` replies of PRESENT_POS/SPEED/LOAD; returns number of servos that answered */
int sts_sync_read_state(const sts_hal_t* h, const uint8_t* ids, uint8_t count, sts_state_t* out);
/* EEPROM: unlock, write RETURN_DELAY = 0, relock. Needed to fit 5 servos in a 4 ms (250 Hz) cycle. */
int sts_set_return_delay_zero(const sts_hal_t* h, uint8_t id);

static inline int16_t sts_rad_to_ticks(float rad) {
    float t = STS_CENTER + rad * (STS_TICKS_PER_REV / 6.28318531f);
    if (t < 0) t = 0;
    if (t > 4095) t = 4095;
    return (int16_t)(t + 0.5f);
}
static inline float sts_ticks_to_rad(int16_t t) {
    return (t - STS_CENTER) * (6.28318531f / STS_TICKS_PER_REV);
}

/* bus time for one 250 Hz cycle at 1 Mbps (10 bits/byte), for budgeting */
static inline uint32_t sts_cycle_us(uint8_t n_servos) {
    uint32_t sw = 8u + 5u * n_servos;    /* sync write: hdr(7)+addr+len + n*(id+2) + chk */
    uint32_t srq = 8u + n_servos;        /* sync read request */
    uint32_t srp = n_servos * (6u + 6u); /* replies: hdr+id+len+err+6 data+chk */
    return (sw + srq + srp) * 10u + n_servos * 20u;
}

#ifdef __cplusplus
}
#endif
#endif
