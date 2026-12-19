/* IMU test against a fake LSM6DSV16X: 128-byte register file behind SPI framing
 * (tx[0] = reg|0x80 read / reg write, rx[0] dummy, address auto-increments per byte). */
#include "lsm6dsv16x.h"
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint8_t regs[128];
    bool short_transfer; /* when set, xfer reports one byte fewer than requested */
} fake_imu_t;

static int fake_xfer(void* ctx, const uint8_t* tx, uint8_t* rx, size_t n) {
    fake_imu_t* f = static_cast<fake_imu_t*>(ctx);
    if (!f || !tx || !rx || n == 0) return -1;
    if (f->short_transfer) return (int)(n - 1);
    uint8_t reg = (uint8_t)(tx[0] & 0x7F);
    bool is_read = (tx[0] & 0x80) != 0;
    rx[0] = 0x00; /* dummy byte clocked out while the address is clocked in */
    for (size_t i = 1; i < n; i++) {
        uint8_t addr = (uint8_t)((reg + i - 1) & 0x7F);
        if (is_read)
            rx[i] = f->regs[addr];
        else
            f->regs[addr] = tx[i];
    }
    return (int)n;
}

static void put16(fake_imu_t* f, uint8_t reg, int16_t v) {
    uint16_t u = (uint16_t)v;
    f->regs[reg] = (uint8_t)(u & 0xFF);
    f->regs[reg + 1] = (uint8_t)(u >> 8);
}

static bool feq(float a, float b) {
    float d = a - b;
    if (d < 0) d = -d;
    return d < 0.001f;
}

int main(void) {
    fake_imu_t fake;
    memset(&fake, 0, sizeof fake);
    lsm_hal_t h = {&fake, fake_xfer};

    fake.regs[LSM6DSV16X_REG_WHO_AM_I] = LSM6DSV16X_WHO_AM_I_ID;
    const int16_t gyro_raw[3] = {1000, -2000, 250};
    const int16_t accel_raw[3] = {16384, -8192, 4096};
    for (int i = 0; i < 3; i++) {
        put16(&fake, (uint8_t)(LSM6DSV16X_REG_OUTX_L_G + 2 * i), gyro_raw[i]);
        put16(&fake, (uint8_t)(LSM6DSV16X_REG_OUTX_L_A + 2 * i), accel_raw[i]);
    }

    uint8_t id = 0;
    assert(lsm_whoami(&h, &id) == 0 && id == 0x70);

    assert(lsm_init(&h) == 0);
    assert(fake.regs[LSM6DSV16X_REG_CTRL1] == LSM6DSV16X_CTRL1_ACCEL_CFG);
    assert(fake.regs[LSM6DSV16X_REG_CTRL2] == LSM6DSV16X_CTRL2_GYRO_CFG);

    fake.regs[LSM6DSV16X_REG_WHO_AM_I] = 0x00; /* wrong part / dead board */
    assert(lsm_init(&h) == -1);
    fake.regs[LSM6DSV16X_REG_WHO_AM_I] = LSM6DSV16X_WHO_AM_I_ID;
    assert(lsm_init(&h) == 0);

    lsm_state_t st;
    assert(lsm_read(&h, &st) == 0 && st.ok);
    /* expected by hand: accel raw * 61 ug/LSB * 9.80665 m/s^2 per g */
    assert(feq(st.acc_m_s2[0], 16384.0f * 61.0e-6f * 9.80665f));
    assert(feq(st.acc_m_s2[1], -8192.0f * 61.0e-6f * 9.80665f));
    assert(feq(st.acc_m_s2[2], 4096.0f * 61.0e-6f * 9.80665f));
    /* expected by hand: gyro raw * 8.75 mdps/LSB converted to rad/s */
    assert(feq(st.gyro_rad_s[0], 1000.0f * 8.75e-3f * 0.01745329252f));
    assert(feq(st.gyro_rad_s[1], -2000.0f * 8.75e-3f * 0.01745329252f));
    assert(feq(st.gyro_rad_s[2], 250.0f * 8.75e-3f * 0.01745329252f));

    fake.short_transfer = true;
    lsm_state_t bad;
    assert(lsm_read(&h, &bad) == -1 && !bad.ok);
    fake.short_transfer = false;
    assert(lsm_read(&h, &bad) == 0 && bad.ok);

    printf("test_imu: all passed\n");
    return 0;
}
