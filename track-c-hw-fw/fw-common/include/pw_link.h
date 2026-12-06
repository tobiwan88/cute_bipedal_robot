/* pw_link: UART link between two MCUs (motion <-> face) (2 Mbps, COBS framing, CRC-16/CCITT-FALSE, 0x00 delimiter).
 * Frame on the wire:  COBS( type | seq | payload[len] | crc16_lo | crc16_hi ) 0x00
 * Same file builds on both MCUs (C99, no malloc, no HAL dependency). */
#ifndef PW_LINK_H
#define PW_LINK_H
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#ifdef __cplusplus
extern "C" {
#endif

#define PW_LINK_MAX_PAYLOAD 32u
#define PW_LINK_MAX_FRAME   (PW_LINK_MAX_PAYLOAD + 4u + 2u + 1u)  /* raw + COBS overhead + delimiter */
#define PW_CMD_WATCHDOG_MS  200u

enum pw_pkt_type { PW_PKT_CMD = 0x01, PW_PKT_TELEM = 0x02 };
enum pw_mode { PW_MODE_STAND = 0, PW_MODE_WALK = 1, PW_MODE_SIT = 2, PW_MODE_ESTOP = 3 };

/* face MCU -> motion MCU, 50 Hz, 16 bytes */
typedef struct __attribute__((packed)) {
    int16_t vx_mm_s;        /* forward velocity command */
    int16_t vy_mm_s;        /* lateral velocity command */
    int16_t yaw_mrad_s;     /* yaw rate command */
    uint8_t mode;           /* enum pw_mode */
    int8_t  ear_deg[2];     /* left, right ear target, -40..40 */
    uint8_t flags;          /* bit0: telemetry verbose */
    uint8_t reserved[6];
} pw_cmd_t;

/* motion MCU -> face MCU, 50 Hz, 32 bytes */
typedef struct __attribute__((packed)) {
    int16_t  pitch_cdeg;
    int16_t  roll_cdeg;
    int16_t  yaw_rate_mrad_s;
    uint16_t battery_mv;
    int16_t  current_ma;
    uint8_t  fall_flag;
    uint8_t  robot_state;     /* enum pw_mode actually running */
    uint8_t  max_servo_temp_c;
    uint16_t servo_fault_mask; /* bit i = servo i not responding / error */
    uint32_t uptime_ms;
    uint16_t loop_overruns;
    uint8_t  reserved[11];
} pw_telem_t;

_Static_assert(sizeof(pw_cmd_t) == 16, "CmdPacket must be 16 bytes");
_Static_assert(sizeof(pw_telem_t) == 32, "TelemPacket must be 32 bytes");

uint16_t pw_crc16(const uint8_t *d, size_t n);
size_t   pw_cobs_encode(const uint8_t *in, size_t n, uint8_t *out);      /* returns encoded length (no delimiter) */
size_t   pw_cobs_decode(const uint8_t *in, size_t n, uint8_t *out);      /* returns decoded length, 0 on error */

/* Build a full frame including trailing 0x00. Returns bytes written to out (>= PW_LINK_MAX_FRAME). */
size_t pw_link_encode(uint8_t type, uint8_t seq, const void *payload, size_t len, uint8_t *out);

/* Streaming receiver: feed bytes from the UART (DMA ring); returns true when a valid packet is ready. */
typedef struct {
    uint8_t buf[PW_LINK_MAX_FRAME];
    size_t  n;
    uint8_t type, seq, len;
    uint8_t payload[PW_LINK_MAX_PAYLOAD];
    uint32_t crc_errors, frame_errors;
} pw_link_rx_t;

void pw_link_rx_init(pw_link_rx_t *rx);
bool pw_link_rx_feed(pw_link_rx_t *rx, uint8_t byte);

/* STM32 side: zero velocities and hold stance if no valid CmdPacket for > PW_CMD_WATCHDOG_MS. */
static inline bool pw_cmd_watchdog_expired(uint32_t last_ok_ms, uint32_t now_ms) {
    return (uint32_t)(now_ms - last_ok_ms) > PW_CMD_WATCHDOG_MS;
}

#ifdef __cplusplus
}
#endif
#endif
