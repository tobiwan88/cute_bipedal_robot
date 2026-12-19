#include "lsm6dsv16x.h"
#include <string.h>

#define LSM6DSV16X_MAX_READ 6u /* one burst: 3 axes x int16 */

static int read_regs(const lsm_hal_t* h, uint8_t reg, uint8_t* d, size_t n) {
    uint8_t tx[1 + LSM6DSV16X_MAX_READ], rx[1 + LSM6DSV16X_MAX_READ];
    if (!h || !h->xfer || !d || n == 0 || n > LSM6DSV16X_MAX_READ) return -1;
    tx[0] = (uint8_t)(reg | 0x80);
    memset(&tx[1], 0, n);
    if (h->xfer(h->ctx, tx, rx, n + 1) != (int)(n + 1)) return -1;
    memcpy(d, &rx[1], n);
    return 0;
}

static int write_reg(const lsm_hal_t* h, uint8_t reg, uint8_t value) {
    uint8_t tx[2] = {reg, value}, rx[2];
    if (!h || !h->xfer) return -1;
    return h->xfer(h->ctx, tx, rx, sizeof tx) == (int)sizeof tx ? 0 : -1;
}

static int16_t le16(const uint8_t* d, size_t axis) {
    return (int16_t)(d[2 * axis] | (d[2 * axis + 1] << 8));
}

int lsm_whoami(const lsm_hal_t* h, uint8_t* id_out) {
    if (!id_out) return -1;
    return read_regs(h, LSM6DSV16X_REG_WHO_AM_I, id_out, 1);
}

int lsm_init(const lsm_hal_t* h) {
    uint8_t id = 0;
    if (lsm_whoami(h, &id) != 0 || id != LSM6DSV16X_WHO_AM_I_ID) return -1;
    if (write_reg(h, LSM6DSV16X_REG_CTRL1, LSM6DSV16X_CTRL1_ACCEL_CFG) != 0) return -1;
    return write_reg(h, LSM6DSV16X_REG_CTRL2, LSM6DSV16X_CTRL2_GYRO_CFG);
}

int lsm_read(const lsm_hal_t* h, lsm_state_t* out) {
    uint8_t gyro[6], accel[6];
    if (!out) return -1;
    memset(out, 0, sizeof *out);
    out->ok = false;
    if (read_regs(h, LSM6DSV16X_REG_OUTX_L_G, gyro, sizeof gyro) != 0) return -1;
    if (read_regs(h, LSM6DSV16X_REG_OUTX_L_A, accel, sizeof accel) != 0) return -1;
    for (size_t i = 0; i < 3; i++) {
        out->gyro_rad_s[i] = (float)le16(gyro, i) * LSM6DSV16X_GYRO_RAD_S_PER_LSB;
        out->acc_m_s2[i] = (float)le16(accel, i) * LSM6DSV16X_ACCEL_M_S2_PER_LSB;
    }
    out->ok = true;
    return 0;
}
