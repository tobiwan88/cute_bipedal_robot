// IMU test against a fake LSM6DSV16X SpiBus: 128-byte register file behind
// SPI framing (tx[0] = reg|0x80 read / reg write, rx[0] dummy byte,
// address auto-increments per byte).
#include "bny_bus.hpp"
#include "lsm6dsv16x.hpp"
#include <array>
#include <cassert>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <span>

using namespace bny;

struct FakeSpiBus {
    std::array<std::uint8_t, 128> regs{};
    bool short_transfer = false; // when set, transfer reports ShortTransfer

    BusResult<void> transfer(std::span<const std::byte> tx, std::span<std::byte> rx) {
        if (tx.empty() || tx.size() != rx.size()) return std::unexpected(bus_failure(BusError::ShortTransfer));
        if (short_transfer) return std::unexpected(bus_failure(BusError::ShortTransfer));
        const std::uint8_t reg = static_cast<std::uint8_t>(std::to_integer<std::uint8_t>(tx[0]) & 0x7Fu);
        const bool is_read = std::to_integer<std::uint8_t>(tx[0]) >= 0x80u;
        rx[0] = std::byte{0x00}; // dummy byte clocked out while the address is clocked in
        for (std::size_t i = 1; i < tx.size(); ++i) {
            const std::uint8_t addr = static_cast<std::uint8_t>((reg + (i - 1)) & 0x7Fu);
            if (is_read) {
                rx[i] = static_cast<std::byte>(regs[addr]);
            } else {
                regs[addr] = std::to_integer<std::uint8_t>(tx[i]);
            }
        }
        if (is_read && reg == 0x1e) {
            assert(tx.size() == 17);
            regs[0x1e] &= ~0x03u;
        }
        return {};
    }
};

static void put16(FakeSpiBus& bus, LsmReg reg, std::int16_t v) {
    const auto idx = static_cast<std::size_t>(reg);
    const auto u = static_cast<std::uint16_t>(v);
    bus.regs[idx] = static_cast<std::uint8_t>(u & 0xFFu);
    bus.regs[idx + 1] = static_cast<std::uint8_t>(u >> 8u);
}

static bool feq(float a, float b) {
    return std::fabs(a - b) < 0.001f;
}

int main() {
    FakeSpiBus bus;
    Lsm6dsv16x lsm(bus);

    bus.regs[static_cast<std::size_t>(LsmReg::WhoAmI)] = kLsmWhoAmIId;
    const std::int16_t gyro_raw[3] = {1000, -2000, 250};
    const std::int16_t accel_raw[3] = {16384, -8192, 4096};
    for (int i = 0; i < 3; ++i) {
        put16(bus, static_cast<LsmReg>(static_cast<std::uint8_t>(LsmReg::OutXLG) + 2 * i), gyro_raw[i]);
        put16(bus, static_cast<LsmReg>(static_cast<std::uint8_t>(LsmReg::OutXLA) + 2 * i), accel_raw[i]);
    }

    auto id = lsm.who_am_i();
    assert(id && *id == 0x70);

    assert(lsm.init());
    assert(bus.regs[static_cast<std::size_t>(LsmReg::Ctrl1)] == 0x09);
    assert(bus.regs[static_cast<std::size_t>(LsmReg::Ctrl2)] == 0x09);

    bus.regs[static_cast<std::size_t>(LsmReg::WhoAmI)] = 0x00; // wrong part / dead board
    auto bad_init = lsm.init();
    assert(!bad_init && bad_init.error().kind == BusError::BadId);
    bus.regs[static_cast<std::size_t>(LsmReg::WhoAmI)] = kLsmWhoAmIId;
    assert(lsm.init());

    assert(bus.regs[0x12] == 0x44 && bus.regs[0x0D] == 0x03 && bus.regs[0x15] == 0x01 && bus.regs[0x17] == 0);
    for (const int flag_bits : {0, 1, 2, 4}) {
        const auto flags = static_cast<std::uint8_t>(flag_bits);
        bus.regs[0x1e] = flags;
        const auto pending = lsm.read();
        assert(!pending && pending.error().kind == BusError::NotReady);
    }
    bus.regs[0x1e] = 0xff;
    const auto invalid = lsm.read();
    assert(!invalid && invalid.error().kind == BusError::BadHeader);
    bus.regs[0x1e] = 0x07;
    auto sample = lsm.read();
    assert(sample);
    /* expected by hand: accel raw * 61 ug/LSB * 9.80665 m/s^2 per g */
    assert(feq(sample->acceleration[0], 16384.0f * 61.0e-6f * 9.80665f));
    assert(feq(sample->acceleration[1], -8192.0f * 61.0e-6f * 9.80665f));
    assert(feq(sample->acceleration[2], 4096.0f * 61.0e-6f * 9.80665f));
    /* expected by hand: gyro raw * 8.75 mdps/LSB converted to rad/s */
    assert(feq(sample->angular_velocity[0], 1000.0f * 8.75e-3f * 0.01745329252f));
    assert(feq(sample->angular_velocity[1], -2000.0f * 8.75e-3f * 0.01745329252f));
    assert(feq(sample->angular_velocity[2], 250.0f * 8.75e-3f * 0.01745329252f));

    const auto stale = lsm.read();
    assert(!stale && stale.error().kind == BusError::NotReady);
    bus.regs[0x1e] = 3;
    bus.short_transfer = true;
    auto bad = lsm.read();
    assert(!bad && bad.error().kind == BusError::ShortTransfer);
    bus.short_transfer = false;
    assert(lsm.read());

    std::printf("test_imu: all passed\n");
    return 0;
}
