/* INA226 test against a fake I2C register file: 256 16-bit registers behind
 * reg_read/reg_write, MSB first per register, register auto-increment per
 * 2 bytes (burst reads/writes span consecutive registers). */
#include "ina226.h"
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint16_t regs[256];
    bool fail_read; /* when set, reg_read reports a bus error */
} fake_ina_t;

static int fake_reg_read(void* ctx, uint8_t addr, uint8_t reg, uint8_t* buf, size_t n) {
    fake_ina_t* f = static_cast<fake_ina_t*>(ctx);
    if (!f || !buf || n == 0 || f->fail_read || addr != INA_ADDR_DEFAULT) return -1;
    for (size_t i = 0; i < n; i++) {
        uint16_t v = f->regs[(uint8_t)(reg + i / 2)];
        buf[i] = (i % 2 == 0) ? (uint8_t)(v >> 8) : (uint8_t)(v & 0xFF);
    }
    return 0;
}

static int fake_reg_write(void* ctx, uint8_t addr, uint8_t reg, const uint8_t* buf, size_t n) {
    fake_ina_t* f = static_cast<fake_ina_t*>(ctx);
    if (!f || !buf || n == 0 || addr != INA_ADDR_DEFAULT) return -1;
    for (size_t i = 0; i < n; i++) {
        uint8_t r = (uint8_t)(reg + i / 2);
        if (i % 2 == 0)
            f->regs[r] = (uint16_t)(buf[i] << 8);
        else
            f->regs[r] = (uint16_t)((f->regs[r] & 0xFF00) | buf[i]);
    }
    return 0;
}

static bool feq(float a, float b) {
    float d = a - b;
    if (d < 0) d = -d;
    return d < 0.001f;
}

int main(void) {
    fake_ina_t fake;
    memset(&fake, 0, sizeof fake);
    ina_hal_t h = {&fake, fake_reg_read, fake_reg_write};
    /* i_max = 16 A, R_shunt = 2 mOhm (mainboard) -> Current_LSB = 16/32768 A */
    const ina_cfg_t cfg = {INA_ADDR_DEFAULT, 16.0f, 0.002f, 16.0f / 32768.0f};
    const float lsb = 16.0f / 32768.0f;

    fake.regs[INA_REG_MANUFACTURER_ID] = INA_MANUFACTURER_ID;
    fake.regs[INA_REG_DIE_ID] = INA_DIE_ID;
    /* hand-picked raw values: 4 mV shunt, 12.0 V bus, power/current counts below */
    fake.regs[INA_REG_SHUNT_VOLTAGE] = 1600;
    fake.regs[INA_REG_BUS_VOLTAGE] = 9600;
    fake.regs[INA_REG_POWER] = 1966;
    fake.regs[INA_REG_CURRENT] = 4096;

    /* datasheet: CAL = 0.00512 / ((16/32768) * 0.002) = 5242.88 -> 5243 */
    assert(ina_calibration(16.0f, 0.002f) == 5243);
    assert(ina_calibration(0.0f, 0.002f) == 0);

    assert(ina_init(&h, &cfg) == 0);
    assert(fake.regs[INA_REG_CALIBRATION] == 5243);
    assert(fake.regs[INA_REG_CONFIG] == INA_CFG_DEFAULT);

    fake.regs[INA_REG_MANUFACTURER_ID] = 0x0000; /* wrong part / dead board */
    assert(ina_init(&h, &cfg) == -1);
    fake.regs[INA_REG_MANUFACTURER_ID] = INA_MANUFACTURER_ID;
    fake.regs[INA_REG_DIE_ID] = 0x0000;
    assert(ina_init(&h, &cfg) == -1);
    fake.regs[INA_REG_DIE_ID] = INA_DIE_ID;
    assert(ina_init(&h, &cfg) == 0);

    ina_state_t st;
    assert(ina_read(&h, &cfg, &st) == 0 && st.ok);
    /* expected by hand: shunt 1600 * 2.5 uV, bus 9600 * 1.25 mV,
     * current 4096 * (16/32768) A, power 1966 * 25 * (16/32768) W */
    assert(feq(st.shunt_v, 1600.0f * 2.5e-6f));
    assert(feq(st.bus_v, 9600.0f * 0.00125f));
    assert(feq(st.current_a, 4096.0f * lsb));
    assert(feq(st.power_w, 1966.0f * 25.0f * lsb));

    /* signed shunt/current registers decode negative values */
    fake.regs[INA_REG_SHUNT_VOLTAGE] = (uint16_t)(int16_t)-1600;
    fake.regs[INA_REG_CURRENT] = (uint16_t)(int16_t)-4096;
    assert(ina_read(&h, &cfg, &st) == 0 && st.ok);
    assert(feq(st.shunt_v, -1600.0f * 2.5e-6f));
    assert(feq(st.current_a, -4096.0f * lsb));

    fake.fail_read = true;
    ina_state_t bad = {1.0f, 2.0f, 3.0f, 4.0f, true};
    assert(ina_read(&h, &cfg, &bad) == -1 && !bad.ok);
    assert(bad.bus_v == 0.0f && bad.shunt_v == 0.0f && bad.current_a == 0.0f && bad.power_w == 0.0f);
    fake.fail_read = false;
    assert(ina_read(&h, &cfg, &bad) == 0 && bad.ok);

    printf("test_ina226: all passed\n");
    return 0;
}
