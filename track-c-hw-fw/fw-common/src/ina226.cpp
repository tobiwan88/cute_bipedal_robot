#include "ina226.h"
#include <string.h>

static uint16_t be16(const uint8_t* d) {
    return (uint16_t)((uint16_t)d[0] << 8 | d[1]);
}

static int read_reg16(const ina_hal_t* h, uint8_t addr, uint8_t reg, uint16_t* out) {
    uint8_t buf[2];
    if (!h || !h->reg_read || !out) return -1;
    if (h->reg_read(h->ctx, addr, reg, buf, sizeof buf) != 0) return -1;
    *out = be16(buf);
    return 0;
}

static int write_reg16(const ina_hal_t* h, uint8_t addr, uint8_t reg, uint16_t value) {
    uint8_t buf[2] = {(uint8_t)(value >> 8), (uint8_t)(value & 0xFF)};
    if (!h || !h->reg_write) return -1;
    return h->reg_write(h->ctx, addr, reg, buf, sizeof buf);
}

uint16_t ina_calibration(float i_max_a, float r_shunt_ohm) {
    if (!(i_max_a > 0.0f) || !(r_shunt_ohm > 0.0f)) return 0;
    float current_lsb_a = i_max_a / 32768.0f;
    float cal = 0.00512f / (current_lsb_a * r_shunt_ohm);
    if (cal > 65535.0f) cal = 65535.0f;
    return (uint16_t)(cal + 0.5f);
}

int ina_init(const ina_hal_t* h, const ina_cfg_t* cfg) {
    if (!h || !h->reg_read || !h->reg_write || !cfg) return -1;
    if (!(cfg->i_max_a > 0.0f) || !(cfg->r_shunt_ohm > 0.0f)) return -1;
    uint16_t cal = ina_calibration(cfg->i_max_a, cfg->r_shunt_ohm);
    if (cal == 0) return -1;
    uint16_t id = 0;
    if (read_reg16(h, cfg->addr, INA_REG_MANUFACTURER_ID, &id) != 0 || id != INA_MANUFACTURER_ID) return -1;
    if (read_reg16(h, cfg->addr, INA_REG_DIE_ID, &id) != 0 || id != INA_DIE_ID) return -1;
    if (write_reg16(h, cfg->addr, INA_REG_CALIBRATION, cal) != 0) return -1;
    return write_reg16(h, cfg->addr, INA_REG_CONFIG, INA_CFG_DEFAULT);
}

int ina_read(const ina_hal_t* h, const ina_cfg_t* cfg, ina_state_t* out) {
    if (!out) return -1;
    memset(out, 0, sizeof *out);
    if (!h || !h->reg_read || !cfg) return -1;
    float current_lsb_a = cfg->current_lsb_a;
    if (!(current_lsb_a > 0.0f)) current_lsb_a = cfg->i_max_a / 32768.0f;
    if (!(current_lsb_a > 0.0f)) return -1;
    /* one burst: registers 0x01..0x04 are consecutive (shunt, bus, power, current) */
    uint8_t buf[8];
    if (h->reg_read(h->ctx, cfg->addr, INA_REG_SHUNT_VOLTAGE, buf, sizeof buf) != 0) return -1;
    out->shunt_v = (float)(int16_t)be16(&buf[0]) * INA_SHUNT_V_PER_LSB;
    out->bus_v = (float)be16(&buf[2]) * INA_BUS_V_PER_LSB;
    out->power_w = (float)be16(&buf[4]) * INA_POWER_PER_CURRENT_LSB * current_lsb_a;
    out->current_a = (float)(int16_t)be16(&buf[6]) * current_lsb_a;
    out->ok = true;
    return 0;
}
