#pragma once
// INA226 I2C current/voltage/power monitor driver, template over an I2cBus
// concept (see bny_bus.hpp). All registers are 16-bit, MSB first on the wire,
// and the register pointer auto-increments per register, so consecutive
// registers burst-read in one transaction.
// Board: address 0x40 (A0/A1 both GND), 2 mOhm shunt on the servo rail
// (3S, <= 12.6 V) — both arrive via InaConfig, nothing is hardcoded here.
#include "bny_bus.hpp"
#include "bny_bytes.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <span>

namespace bny {

enum class InaReg : std::uint8_t {
    Config = 0x00,
    ShuntVoltage = 0x01,
    BusVoltage = 0x02,
    Power = 0x03,
    Current = 0x04,
    Calibration = 0x05,
    ManufacturerId = 0xFE,
    DieId = 0xFF,
};

inline constexpr I2cAddress kInaAddress{0x40}; // A0 = A1 = GND on the mainboard
inline constexpr std::uint16_t kInaManufacturerId = 0x5449;
inline constexpr std::uint16_t kInaDieId = 0x2260;
// Config register: AVG = 1 sample, VBUSCT = VSHCT = 588 us, MODE = shunt + bus, continuous.
inline constexpr std::uint16_t kInaConversion588us = 0b011;
inline constexpr std::uint16_t kInaModeShuntBusContinuous = 0b111;
inline constexpr std::uint16_t kInaConfigDefault =
    static_cast<std::uint16_t>(kInaConversion588us << 6 | kInaConversion588us << 3 | kInaModeShuntBusContinuous);
inline constexpr float kInaBusVoltsPerLsb = 0.00125f;
inline constexpr float kInaShuntVoltsPerLsb = 2.5e-6f;
inline constexpr float kInaPowerPerCurrentLsb = 25.0f; // power LSB = 25 * current LSB

struct InaConfig {
    I2cAddress address{kInaAddress};
    Amps full_scale_current{16.0f}; // calibration is scaled for this full-scale current
    Ohms shunt_resistance{0.002f};

    bool operator==(const InaConfig&) const = default;
};

struct InaSample {
    Volts bus_voltage{};
    Volts shunt_voltage{};
    Amps current{};
    Watts power{};

    bool operator==(const InaSample&) const = default;
};

template <I2cBus Bus> class Ina226 {
   public:
    Ina226(Bus& bus, InaConfig config) : bus_(bus), config_(config) {}

    // Datasheet: CAL = 0.00512 / (Current_LSB * R_SHUNT), Current_LSB =
    // full_scale / 32768, rounded to nearest. InvalidArgument on bad config.
    [[nodiscard]] static BusResult<std::uint16_t> calibration(const InaConfig& config) {
        if (!(config.full_scale_current.value > 0.0f) || !(config.shunt_resistance.value > 0.0f)) {
            return std::unexpected(bus_failure(BusError::InvalidArgument));
        }
        const float current_lsb = current_lsb_of(config);
        float cal = 0.00512f / (current_lsb * config.shunt_resistance.value);
        if (cal > 65535.0f) cal = 65535.0f;
        return static_cast<std::uint16_t>(cal + 0.5f);
    }

    [[nodiscard]] BusResult<void> init() {
        auto cal = calibration(config_);
        if (!cal) return std::unexpected(cal.error());
        if (*cal == 0) return std::unexpected(bus_failure(BusError::InvalidArgument));
        auto mfr = read_reg16(InaReg::ManufacturerId);
        if (!mfr) return std::unexpected(mfr.error());
        if (*mfr != kInaManufacturerId) return std::unexpected(bus_failure(BusError::BadId));
        auto die = read_reg16(InaReg::DieId);
        if (!die) return std::unexpected(die.error());
        if (*die != kInaDieId) return std::unexpected(bus_failure(BusError::BadId));
        if (auto rc = write_reg16(InaReg::Calibration, *cal); !rc) return rc;
        return write_reg16(InaReg::Config, kInaConfigDefault);
    }

    [[nodiscard]] BusResult<InaSample> read() {
        const float current_lsb = current_lsb_of(config_);
        if (!(current_lsb > 0.0f)) return std::unexpected(bus_failure(BusError::InvalidArgument));
        // One burst: registers 0x01..0x04 are consecutive (shunt, bus, power, current).
        std::array<std::byte, 8> buf{};
        const std::array<std::byte, 1> reg{static_cast<std::byte>(InaReg::ShuntVoltage)};
        if (auto rc = bus_.transfer(config_.address, reg, buf); !rc) return std::unexpected(rc.error());
        InaSample sample;
        const std::span<const std::byte> view(buf);
        sample.shunt_voltage = Volts{static_cast<float>(from_be16s(view.subspan(0, 2))) * kInaShuntVoltsPerLsb};
        sample.bus_voltage = Volts{static_cast<float>(from_be16(view.subspan(2, 2))) * kInaBusVoltsPerLsb};
        sample.power = Watts{static_cast<float>(from_be16(view.subspan(4, 2))) * kInaPowerPerCurrentLsb * current_lsb};
        sample.current = Amps{static_cast<float>(from_be16s(view.subspan(6, 2))) * current_lsb};
        return sample;
    }

   private:
    static constexpr float current_lsb_of(const InaConfig& config) {
        return config.full_scale_current.value / 32768.0f;
    }

    [[nodiscard]] BusResult<std::uint16_t> read_reg16(InaReg reg) {
        std::array<std::byte, 2> buf{};
        const std::array<std::byte, 1> tx{static_cast<std::byte>(reg)};
        if (auto rc = bus_.transfer(config_.address, tx, buf); !rc) return std::unexpected(rc.error());
        return from_be16(buf);
    }

    [[nodiscard]] BusResult<void> write_reg16(InaReg reg, std::uint16_t value) {
        const auto bytes = to_be16(value);
        const std::array<std::byte, 3> tx{static_cast<std::byte>(reg), bytes[0], bytes[1]};
        return bus_.transfer(config_.address, tx, std::span<std::byte>{});
    }

    Bus& bus_;
    InaConfig config_;
};

} // namespace bny
