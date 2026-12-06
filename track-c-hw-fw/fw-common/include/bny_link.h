/* bny_link: UART link between two MCUs (motion <-> face) (2 Mbps, COBS framing, CRC-16/CCITT-FALSE, 0x00 delimiter).
 * Frame on the wire:  COBS( type | seq | payload[len] | crc16_lo | crc16_hi ) 0x00
 * Same file builds on both MCUs (C99, no malloc, no HAL dependency). */
#ifndef BNY_LINK_H
#define BNY_LINK_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif

#define BNY_LINK_MAX_PAYLOAD 32u
#define BNY_LINK_MAX_FRAME   (BNY_LINK_MAX_PAYLOAD + 4u + 2u + 1u)  /* raw + COBS overhead + delimiter */
#define BNY_CMD_WATCHDOG_MS  200u

enum bny_pkt_type { BNY_PKT_CMD = 0x01, BNY_PKT_TELEM = 0x02 };
enum bny_mode { BNY_MODE_STAND = 0, BNY_MODE_WALK = 1, BNY_MODE_SIT = 2, BNY_MODE_ESTOP = 3 };

/* face MCU -> motion MCU, 50 Hz, 16 bytes */
typedef struct __attribute__((packed)) {
    int16_t vx_mm_s;        /* forward velocity command */
    int16_t vy_mm_s;        /* lateral velocity command */
    int16_t yaw_mrad_s;     /* yaw rate command */
    uint8_t mode;           /* enum bny_mode */
    int8_t  ear_deg[2];     /* left, right ear target, -40..40 */
    uint8_t flags;          /* bit0: telemetry verbose */
    uint8_t reserved[6];
} bny_cmd_t;

/* motion MCU -> face MCU, 50 Hz, 32 bytes */
typedef struct __attribute__((packed)) {
    int16_t  pitch_cdeg;
    int16_t  roll_cdeg;
    int16_t  yaw_rate_mrad_s;
    uint16_t battery_mv;
    int16_t  current_ma;
    uint8_t  fall_flag;
    uint8_t  robot_state;     /* enum bny_mode actually running */
    uint8_t  max_servo_temp_c;
    uint16_t servo_fault_mask; /* bit i = servo i not responding / error */
    uint32_t uptime_ms;
    uint16_t loop_overruns;
    uint8_t  reserved[11];
} bny_telem_t;

_Static_assert(sizeof(bny_cmd_t) == 16, "CmdPacket must be 16 bytes");
_Static_assert(sizeof(bny_telem_t) == 32, "TelemPacket must be 32 bytes");

uint16_t bny_crc16(const uint8_t *d, size_t n);
size_t   bny_cobs_encode(const uint8_t *in, size_t n, uint8_t *out);      /* returns encoded length (no delimiter) */
size_t   bny_cobs_decode(const uint8_t *in, size_t n, uint8_t *out);      /* returns decoded length, 0 on error */

/* Build a full frame including trailing 0x00. Returns bytes written to out (>= BNY_LINK_MAX_FRAME). */
size_t bny_link_encode(uint8_t type, uint8_t seq, const void *payload, size_t len, uint8_t *out);

/* Streaming receiver: feed bytes from the UART (DMA ring); returns true when a valid packet is ready. */
typedef struct {
    uint8_t buf[BNY_LINK_MAX_FRAME];
    size_t  n;
    uint8_t type, seq, len;
    uint8_t payload[BNY_LINK_MAX_PAYLOAD];
    uint32_t crc_errors, frame_errors;
} bny_link_rx_t;

void bny_link_rx_init(bny_link_rx_t *rx);
bool bny_link_rx_feed(bny_link_rx_t *rx, uint8_t byte);

/* STM32 side: zero velocities and hold stance if no valid CmdPacket for > BNY_CMD_WATCHDOG_MS. */
static inline bool bny_cmd_watchdog_expired(uint32_t last_ok_ms, uint32_t now_ms) {
    return (uint32_t)(now_ms - last_ok_ms) > BNY_CMD_WATCHDOG_MS;
}

#ifdef __cplusplus
}
#endif
#endif
