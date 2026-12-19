/* ina226: INA226 I2C current/voltage/power monitor driver (C11, HAL-agnostic).
 * All registers are 16-bit, MSB first on the wire. The HAL owns the I2C
 * transaction (address + register pointer + read/write); the pointer
 * auto-increments per register, so consecutive registers can be burst-read.
 * Board: address 0x40 (A0/A1 both GND), 2 mOhm shunt on the servo rail
 * (3S, <= 12.6 V) -- both arrive via ina_cfg_t, nothing is hardcoded here. */
#ifndef INA226_H
#define INA226_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif

enum { /* register map */
       INA_REG_CONFIG = 0x00,
       INA_REG_SHUNT_VOLTAGE = 0x01,
       INA_REG_BUS_VOLTAGE = 0x02,
       INA_REG_POWER = 0x03,
       INA_REG_CURRENT = 0x04,
       INA_REG_CALIBRATION = 0x05,
       INA_REG_MANUFACTURER_ID = 0xFE,
       INA_REG_DIE_ID = 0xFF
};

#define INA_ADDR_DEFAULT 0x40 /* A0 = A1 = GND on the mainboard */
#define INA_MANUFACTURER_ID 0x5449
#define INA_DIE_ID 0x2260
/* INA_CFG_DEFAULT (Config register bits 15:0): RST = 0 (no reset),
 * AVG = 000 (1 sample), VBUSCT = 011 (588 us), VSHCT = 011 (588 us)
 * (588 us is the conversion time nearest to ~0.5 ms), MODE = 111
 * (shunt + bus voltage, continuous). */
#define INA_CFG_DEFAULT 0x019F
#define INA_BUS_V_PER_LSB 0.00125f      /* bus voltage register, unsigned */
#define INA_SHUNT_V_PER_LSB 2.5e-6f     /* shunt voltage register, signed */
#define INA_POWER_PER_CURRENT_LSB 25.0f /* power LSB = 25 * current LSB */

typedef struct {
    void* ctx;
    /* read n bytes starting at reg (MSB first per register); 0 = ok, <0 = bus error */
    int (*reg_read)(void* ctx, uint8_t addr, uint8_t reg, uint8_t* buf, size_t n);
    /* write n bytes starting at reg (MSB first per register); 0 = ok, <0 = bus error */
    int (*reg_write)(void* ctx, uint8_t addr, uint8_t reg, const uint8_t* buf, size_t n);
} ina_hal_t;

typedef struct {
    uint8_t addr;
    float i_max_a;       /* full-scale current the calibration is scaled for */
    float r_shunt_ohm;   /* shunt resistance, e.g. 0.002 on the mainboard */
    float current_lsb_a; /* i_max_a / 32768; if 0, derived from i_max_a */
} ina_cfg_t;

typedef struct {
    float bus_v;
    float shunt_v;
    float current_a;
    float power_w;
    bool ok;
} ina_state_t;

/* Calibration register value: datasheet 0.00512 / (Current_LSB * R_SHUNT) with
 * Current_LSB = i_max_a / 32768, rounded to the nearest integer. 0 on invalid input. */
uint16_t ina_calibration(float i_max_a, float r_shunt_ohm);

int ina_init(const ina_hal_t* h, const ina_cfg_t* cfg);
int ina_read(const ina_hal_t* h, const ina_cfg_t* cfg, ina_state_t* out);

#ifdef __cplusplus
}
#endif
#endif
