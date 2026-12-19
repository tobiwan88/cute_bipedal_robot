/* lsm6dsv16x: LSM6DSV16X 6-axis IMU SPI driver (C11, HAL-agnostic).
 * Full-duplex SPI: first byte is reg|0x80 (read) or reg (write), data follows
 * from the second byte, address auto-increments per byte. CS (and SPI mode/clock)
 * is the HAL's job (ESP-IDF spi_device on target). No FIFO, interrupts or filtering.
 * UNVERIFIED: every register address, bit pattern and scale below except WHO_AM_I
 * (0x0F = 0x70) awaits a live board answer — the mainboard power path is dead and
 * the probe currently reads 0x00. Verify against the datasheet before trusting init. */
#ifndef LSM6DSV16X_H
#define LSM6DSV16X_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum { /* register map */
       LSM6DSV16X_REG_WHO_AM_I = 0x0F,
       LSM6DSV16X_REG_CTRL1 = 0x10,    /* UNVERIFIED */
       LSM6DSV16X_REG_CTRL2 = 0x11,    /* UNVERIFIED */
       LSM6DSV16X_REG_OUTX_L_G = 0x22, /* UNVERIFIED */
       LSM6DSV16X_REG_OUTY_L_G = 0x23, /* UNVERIFIED */
       LSM6DSV16X_REG_OUTZ_L_G = 0x24, /* UNVERIFIED */
       LSM6DSV16X_REG_OUTX_L_A = 0x28, /* UNVERIFIED */
       LSM6DSV16X_REG_OUTY_L_A = 0x29, /* UNVERIFIED */
       LSM6DSV16X_REG_OUTZ_L_A = 0x2A  /* UNVERIFIED */
};

#define LSM6DSV16X_WHO_AM_I_ID 0x70
/* UNVERIFIED accel config (CTRL1): ODR_A = 1001 in bits 7:4 (~1 kHz, datasheet 960 Hz), FS_A = 00 in bits 3:2 (+/-2 g) */
#define LSM6DSV16X_CTRL1_ACCEL_CFG 0x90 /* UNVERIFIED */
/* UNVERIFIED gyro config (CTRL2): ODR_G = 1001 in bits 7:4 (~1 kHz, datasheet 960 Hz), FS_G = 00 in bits 3:2 (+/-250 dps), FS_125 = 0 in bit 1 */
#define LSM6DSV16X_CTRL2_GYRO_CFG 0x90 /* UNVERIFIED */
/* UNVERIFIED scales for the configs above: accel 61 ug/LSB (+/-2 g), gyro 8.75 mdps/LSB (+/-250 dps) */
#define LSM6DSV16X_ACCEL_M_S2_PER_LSB (61.0e-6f * 9.80665f)       /* UNVERIFIED (follows FS_A above) */
#define LSM6DSV16X_GYRO_RAD_S_PER_LSB (8.75e-3f * 0.01745329252f) /* UNVERIFIED (follows FS_G above) */

typedef struct {
    void* ctx;
    /* full-duplex transfer of n bytes; returns bytes transferred, or <0. CS is the HAL's job */
    int (*xfer)(void* ctx, const uint8_t* tx, uint8_t* rx, size_t n);
} lsm_hal_t;

typedef struct {
    float acc_m_s2[3];
    float gyro_rad_s[3];
    bool ok;
} lsm_state_t;

int lsm_whoami(const lsm_hal_t* h, uint8_t* id_out);
int lsm_init(const lsm_hal_t* h);
int lsm_read(const lsm_hal_t* h, lsm_state_t* out);

#ifdef __cplusplus
}
#endif
#endif
