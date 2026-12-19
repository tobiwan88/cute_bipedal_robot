#pragma once
// LSM6DSV16X 6-axis IMU driver, template over a SpiBus concept (see
// bny_bus.hpp): the ESP-IDF SPI adapter on target, a fake register file in
// host tests. Full-duplex SPI: first byte is reg|0x80 (read) or reg (write),
// data follows from the second byte, address auto-increments per byte.
// CS (and SPI mode/clock) is the bus's job. No FIFO, interrupts or filtering.
//
// UNVERIFIED: every register address, bit pattern and scale below except
// WHO_AM_I (0x0F = 0x70) awaits a live board answer — the mainboard power
// path is dead and the probe currently reads 0x00. Verify against the
// datasheet before trusting init.
#include "bny_bus.hpp"
#include "bny_bytes.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace bny {

enum class LsmReg : std::uint8_t {
    WhoAmI = 0x0F,
    Ctrl1 = 0x10,  // UNVERIFIED
    Ctrl2 = 0x11,  // UNVERIFIED
    OutXLG = 0x22, // UNVERIFIED, gyro burst starts here
    OutXLA = 0x28, // UNVERIFIED, accel burst starts here
};

inline constexpr std::uint8_t kLsmWhoAmIId = 0x70;

// CTRL1/CTRL2 field composition (bit layouts UNVERIFIED): ODR in bits 7:4,
// FS in bits 3:2. 1001 ~ 1 kHz ODR (datasheet 960 Hz); FS_A 00 = +/-2 g,
// FS_G 00 = +/-250 dps (FS_125 = 0 in bit 1).
inline constexpr std::uint8_t kLsmOdrField960Hz = 0b1001;
inline constexpr std::uint8_t kLsmCtrl1AccelCfg =
    static_cast<std::uint8_t>((kLsmOdrField960Hz << 4u) | (0b00u << 2u)); // UNVERIFIED
inline constexpr std::uint8_t kLsmCtrl2GyroCfg =
    static_cast<std::uint8_t>((kLsmOdrField960Hz << 4u) | (0b00u << 2u)); // UNVERIFIED

// Scales for the configs above (UNVERIFIED, follow the FS fields):
// accel 61 ug/LSB (+/-2 g), gyro 8.75 mdps/LSB (+/-250 dps).
inline constexpr float kLsmAccelMps2PerLsb = 61.0e-6f * 9.80665f;
inline constexpr float kLsmGyroRadPerSPerLsb = 8.75e-3f * 0.01745329252f;

struct ImuSample {
    Acceleration acceleration{};
    AngularVelocity angular_velocity{};

    bool operator==(const ImuSample&) const = default;
};

template <SpiBus Bus> class Lsm6dsv16x {
   public:
    explicit Lsm6dsv16x(Bus& bus) : bus_(bus) {}

    [[nodiscard]] BusResult<std::uint8_t> who_am_i() {
        std::array<std::byte, 1> data{};
        if (auto rc = read_regs(LsmReg::WhoAmI, data); !rc) return std::unexpected(rc.error());
        return std::to_integer<std::uint8_t>(data[0]);
    }

    [[nodiscard]] BusResult<void> init() {
        auto id = who_am_i();
        if (!id) return std::unexpected(id.error());
        if (*id != kLsmWhoAmIId) return std::unexpected(bus_failure(BusError::BadId));
        if (auto rc = write_reg(LsmReg::Ctrl1, kLsmCtrl1AccelCfg); !rc) return rc;
        return write_reg(LsmReg::Ctrl2, kLsmCtrl2GyroCfg);
    }

    [[nodiscard]] BusResult<ImuSample> read() {
        std::array<std::byte, 6> gyro{};
        std::array<std::byte, 6> accel{};
        if (auto rc = read_regs(LsmReg::OutXLG, gyro); !rc) return std::unexpected(rc.error());
        if (auto rc = read_regs(LsmReg::OutXLA, accel); !rc) return std::unexpected(rc.error());
        ImuSample sample;
        const std::span<const std::byte> gyro_view(gyro);
        const std::span<const std::byte> accel_view(accel);
        for (std::size_t axis = 0; axis < 3; ++axis) {
            sample.angular_velocity[axis] =
                static_cast<float>(from_le16s(gyro_view.subspan(axis * 2, 2))) * kLsmGyroRadPerSPerLsb;
            sample.acceleration[axis] =
                static_cast<float>(from_le16s(accel_view.subspan(axis * 2, 2))) * kLsmAccelMps2PerLsb;
        }
        return sample;
    }

   private:
    static constexpr std::size_t kMaxRead = 6; // one burst: 3 axes x int16

    [[nodiscard]] BusResult<void> read_regs(LsmReg reg, std::span<std::byte> data) {
        if (data.empty() || data.size() > kMaxRead) return std::unexpected(bus_failure(BusError::InvalidArgument));
        std::array<std::byte, 1 + kMaxRead> tx{};
        std::array<std::byte, 1 + kMaxRead> rx{};
        tx[0] = static_cast<std::byte>(static_cast<std::uint8_t>(reg) | 0x80u);
        const std::size_t n = data.size() + 1;
        if (auto rc =
                bus_.transfer(std::span<const std::byte>(tx).subspan(0, n), std::span<std::byte>(rx).subspan(0, n));
            !rc) {
            return rc;
        }
        for (std::size_t i = 0; i < data.size(); ++i)
            data[i] = rx[i + 1];
        return {};
    }

    [[nodiscard]] BusResult<void> write_reg(LsmReg reg, std::uint8_t value) {
        const std::array<std::byte, 2> tx{static_cast<std::byte>(reg), static_cast<std::byte>(value)};
        std::array<std::byte, 2> rx{};
        return bus_.transfer(tx, rx);
    }

    Bus& bus_;
};

} // namespace bny
