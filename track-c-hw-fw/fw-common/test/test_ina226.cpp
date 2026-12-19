// INA226 test against a fake I2C register file behind a fake I2cBus:
// 256 16-bit registers, MSB first per register, register auto-increment
// per 2 bytes (burst reads/writes span consecutive registers).
#include "bny_bus.hpp"
#include "ina226.hpp"
#include <array>
#include <cassert>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>

using namespace bny;

struct FakeI2cBus {
    std::array<std::uint16_t, 256> regs{};
    bool fail_transfer = false; // when set, transfer reports Nack

    BusResult<void> transfer(I2cAddress addr, std::span<const std::byte> tx, std::span<std::byte> rx) {
        if (fail_transfer || addr != kInaAddress || tx.empty()) {
            return std::unexpected(bus_failure(BusError::Nack));
        }
        const std::uint8_t reg = std::to_integer<std::uint8_t>(tx[0]);
        for (std::size_t i = 1; i < tx.size(); ++i) { // write data after the reg byte
            const std::size_t byte_idx = i - 1;
            auto& r = regs[static_cast<std::uint8_t>(reg + byte_idx / 2)];
            const auto b = std::to_integer<std::uint16_t>(tx[i]);
            r = (byte_idx % 2 == 0) ? static_cast<std::uint16_t>(b << 8u)
                                    : static_cast<std::uint16_t>((r & 0xFF00u) | b);
        }
        for (std::size_t i = 0; i < rx.size(); ++i) {
            const std::uint16_t v = regs[static_cast<std::uint8_t>(reg + i / 2)];
            rx[i] = static_cast<std::byte>((i % 2 == 0) ? (v >> 8u) : (v & 0xFFu));
        }
        return {};
    }
};

static bool feq(float a, float b) {
    return std::fabs(a - b) < 0.001f;
}

int main() {
    FakeI2cBus bus;
    /* i_max = 16 A, R_shunt = 2 mOhm (mainboard) -> Current_LSB = 16/32768 A */
    const InaConfig cfg{.address = kInaAddress, .full_scale_current = Amps{16.0f}, .shunt_resistance = Ohms{0.002f}};
    Ina226 ina(bus, cfg);
    const float lsb = 16.0f / 32768.0f;

    bus.regs[static_cast<std::size_t>(InaReg::ManufacturerId)] = kInaManufacturerId;
    bus.regs[static_cast<std::size_t>(InaReg::DieId)] = kInaDieId;
    /* hand-picked raw values: 4 mV shunt, 12.0 V bus, power/current counts below */
    bus.regs[static_cast<std::size_t>(InaReg::ShuntVoltage)] = 1600;
    bus.regs[static_cast<std::size_t>(InaReg::BusVoltage)] = 9600;
    bus.regs[static_cast<std::size_t>(InaReg::Power)] = 1966;
    bus.regs[static_cast<std::size_t>(InaReg::Current)] = 4096;

    /* datasheet: CAL = 0.00512 / ((16/32768) * 0.002) = 5242.88 -> 5243 */
    auto cal = Ina226<FakeI2cBus>::calibration(cfg);
    assert(cal && *cal == 5243);
    const InaConfig bad_cfg{.address = kInaAddress, .full_scale_current = Amps{0.0f}, .shunt_resistance = Ohms{0.002f}};
    auto bad_cal = Ina226<FakeI2cBus>::calibration(bad_cfg);
    assert(!bad_cal && bad_cal.error().kind == BusError::InvalidArgument);

    assert(ina.init());
    assert(bus.regs[static_cast<std::size_t>(InaReg::Calibration)] == 5243);
    assert(bus.regs[static_cast<std::size_t>(InaReg::Config)] == kInaConfigDefault);

    bus.regs[static_cast<std::size_t>(InaReg::ManufacturerId)] = 0x0000; // wrong part / dead board
    auto bad1 = ina.init();
    assert(!bad1 && bad1.error().kind == BusError::BadId);
    bus.regs[static_cast<std::size_t>(InaReg::ManufacturerId)] = kInaManufacturerId;
    bus.regs[static_cast<std::size_t>(InaReg::DieId)] = 0x0000;
    assert(!ina.init());
    bus.regs[static_cast<std::size_t>(InaReg::DieId)] = kInaDieId;
    assert(ina.init());

    auto sample = ina.read();
    assert(sample);
    /* expected by hand: shunt 1600 * 2.5 uV, bus 9600 * 1.25 mV,
     * current 4096 * (16/32768) A, power 1966 * 25 * (16/32768) W */
    assert(feq(sample->shunt_voltage.value, 1600.0f * 2.5e-6f));
    assert(feq(sample->bus_voltage.value, 9600.0f * 0.00125f));
    assert(feq(sample->current.value, 4096.0f * lsb));
    assert(feq(sample->power.value, 1966.0f * 25.0f * lsb));

    /* signed shunt/current registers decode negative values */
    bus.regs[static_cast<std::size_t>(InaReg::ShuntVoltage)] =
        static_cast<std::uint16_t>(static_cast<std::int16_t>(-1600));
    bus.regs[static_cast<std::size_t>(InaReg::Current)] = static_cast<std::uint16_t>(static_cast<std::int16_t>(-4096));
    sample = ina.read();
    assert(sample);
    assert(feq(sample->shunt_voltage.value, -1600.0f * 2.5e-6f));
    assert(feq(sample->current.value, -4096.0f * lsb));

    bus.fail_transfer = true;
    auto bad = ina.read();
    assert(!bad && bad.error().kind == BusError::Nack);
    bus.fail_transfer = false;
    assert(ina.read());

    std::printf("test_ina226: all passed\n");
    return 0;
}
