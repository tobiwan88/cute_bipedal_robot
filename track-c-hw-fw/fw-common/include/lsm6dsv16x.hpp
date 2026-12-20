#pragma once
// LSM6DSV16X 6-axis IMU driver, template over a SpiBus concept (see
// bny_bus.hpp): the ESP-IDF SPI adapter on target, a fake register file in
// host tests. Full-duplex SPI: first byte is reg|0x80 (read) or reg (write),
// data follows from the second byte, address auto-increments per byte.
// CS (and SPI mode/clock) is the bus's job. No FIFO or filtering; data-ready is routed to INT1.
//
// ST DS13510 Rev 4 §§9.14–9.16, 9.19, 9.21, 9.28. Live board behavior remains UNVERIFIED.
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
    Ctrl1 = 0x10,
    Ctrl2 = 0x11,
    Int1Ctrl = 0x0D,
    Ctrl3 = 0x12,
    Ctrl6 = 0x15,
    Ctrl8 = 0x17,
    Status = 0x1E,
    OutXLG = 0x22,
    OutXLA = 0x28,
};

inline constexpr std::uint8_t kLsmWhoAmIId = 0x70;
inline constexpr std::uint8_t kLsmOdr960Hz = 0x09;
inline constexpr int kLsmOutputDataRateHz = 960;        // nearest ODR to the 1 kHz target in config/bunny.json
inline constexpr std::uint8_t kLsmCtrl3BduIfInc = 0x44; // block data update and register auto-increment
inline constexpr std::uint8_t kLsmGyroFs250dps = 0x01;
inline constexpr std::uint8_t kLsmAccelFs2g = 0x00;
inline constexpr std::uint8_t kLsmSpiReadFlag = 0x80;
inline constexpr std::uint8_t kLsmBothReady = 0x03;     // GDA and XLDA
inline constexpr std::uint8_t kLsmInt1BothReady = 0x03; // INT1_DRDY_G and INT1_DRDY_XL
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
        if (auto rc = write_reg(LsmReg::Ctrl3, kLsmCtrl3BduIfInc); !rc) return rc;
        if (auto rc = write_reg(LsmReg::Int1Ctrl, kLsmInt1BothReady); !rc) return rc;
        if (auto rc = write_reg(LsmReg::Ctrl6, kLsmGyroFs250dps); !rc) return rc;
        if (auto rc = write_reg(LsmReg::Ctrl8, kLsmAccelFs2g); !rc) return rc;
        if (auto rc = write_reg(LsmReg::Ctrl1, kLsmOdr960Hz); !rc) return rc;
        return write_reg(LsmReg::Ctrl2, kLsmOdr960Hz);
    }

    [[nodiscard]] BusResult<ImuSample> read() {
        std::array<std::byte, kBurstBytes> burst{};
        if (auto rc = read_regs(LsmReg::Status, burst); !rc) return std::unexpected(rc.error());
        const auto flags = std::to_integer<std::uint8_t>(burst[0]);
        if (flags == 0xff) return std::unexpected(bus_failure(BusError::BadHeader));
        if ((flags & kLsmBothReady) != kLsmBothReady) return std::unexpected(bus_failure(BusError::NotReady));

        ImuSample sample;
        const auto gyro_view = std::span(burst).subspan(kGyroOffset, 6);
        const auto accel_view = std::span(burst).last(6);
        for (std::size_t axis = 0; axis < 3; ++axis) {
            sample.angular_velocity[axis] =
                static_cast<float>(from_le16s(gyro_view.subspan(axis * 2, 2))) * kLsmGyroRadPerSPerLsb;
            sample.acceleration[axis] =
                static_cast<float>(from_le16s(accel_view.subspan(axis * 2, 2))) * kLsmAccelMps2PerLsb;
        }
        return sample;
    }

   private:
    // One burst from STATUS_REG: status, reserved, temperature (2), gyroscope (6), accelerometer (6).
    static constexpr std::size_t kBurstBytes = 16;
    static constexpr std::size_t kGyroOffset = 4;
    static constexpr std::size_t kMaxRead = kBurstBytes;
    static constexpr std::size_t kRxBytes = (kMaxRead + 1 + 3) / 4 * 4; // SPI RX may write complete words

    [[nodiscard]] BusResult<void> read_regs(LsmReg reg, std::span<std::byte> data) {
        if (data.empty() || data.size() > kMaxRead) return std::unexpected(bus_failure(BusError::InvalidArgument));
        std::array<std::byte, 1 + kMaxRead> tx{};
        alignas(4) std::array<std::byte, kRxBytes> rx{};
        tx[0] = static_cast<std::byte>(static_cast<std::uint8_t>(reg) | kLsmSpiReadFlag);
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
        alignas(4) std::array<std::byte, 4> rx{};
        return bus_.transfer(tx, std::span(rx).first(tx.size()));
    }

    Bus& bus_;
};

} // namespace bny
