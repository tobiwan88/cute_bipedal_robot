/* BLE wire format: packed command (write) and telemetry (read/notify) structs. */
#ifndef BNY_LINK_H
#define BNY_LINK_H
#include <stdint.h>

/* Append only, never renumber. */
enum bny_mode {
    BNY_MODE_STAND = 0,
    BNY_MODE_WALK = 1,
    BNY_MODE_SIT = 2,
    BNY_MODE_ESTOP = 3,
    BNY_MODE_SQUAT = 4,
    BNY_MODE_BOUNCE = 5
};

typedef struct __attribute__((packed)) {
    int16_t vx_mm_s;    /* forward velocity command */
    int16_t vy_mm_s;    /* lateral velocity command */
    int16_t yaw_mrad_s; /* yaw rate command */
    uint8_t mode;       /* enum bny_mode */
    int8_t ear_deg[2];  /* left, right ear target, -40..40 */
    uint8_t flags;      /* bit0: telemetry verbose */
    uint8_t reserved[6];
} bny_cmd_t;

typedef struct __attribute__((packed)) {
    int16_t pitch_cdeg;
    int16_t roll_cdeg;
    int16_t yaw_rate_mrad_s;
    uint16_t battery_mv;
    int16_t current_ma;
    uint8_t fall_flag;
    uint8_t robot_state; /* enum bny_mode actually running */
    uint8_t max_servo_temp_c;
    uint16_t servo_fault_mask; /* bit i = servo i not responding / error */
    uint32_t uptime_ms;
    uint16_t loop_overruns;
    uint8_t reserved[11];
} bny_telem_t;

_Static_assert(sizeof(bny_cmd_t) == 16, "bny_cmd_t must be 16 bytes");
_Static_assert(sizeof(bny_telem_t) == 32, "bny_telem_t must be 32 bytes");

#endif
