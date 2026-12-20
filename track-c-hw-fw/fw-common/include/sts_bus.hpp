#pragma once
// Feetech STS3215 half-duplex TTL bus driver, template over a UartBus
// concept (see bny_bus.hpp). Packet: FF FF ID LEN INSTR PARAMS... CHK,
// CHK = ~(ID+LEN+INSTR+PARAMS) & 0xFF, LEN = nparams + 2. STS series stores
// 16-bit values little-endian; speed/load are sign-magnitude on the wire.
// Register addresses follow Feetech's SMS/STS memory table: VERIFY them
// against the table for your servo firmware before writing EEPROM.
// The mainboard RX buffer is always enabled, so every transmitted packet is received back first;
// send_packet() consumes and verifies that echo.
#include "bny_bus.hpp"
#include "bny_bytes.hpp"
#include "bny_units.hpp"
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <numbers>
#include <span>

namespace bny {

struct ServoId {
    std::uint8_t value{};

    constexpr explicit ServoId(std::uint8_t input = 0) : value(input) {}

    constexpr bool operator==(const ServoId&) const = default;
    constexpr auto operator<=>(const ServoId&) const = default;

    static constexpr ServoId broadcast_id() {
        return ServoId{0xFE};
    }
};

enum class StsInstr : std::uint8_t {
    Ping = 0x01,
    Read = 0x02,
    Write = 0x03,
    RegWrite = 0x04,
    Action = 0x05,
    SyncRead = 0x82,
    SyncWrite = 0x83,
};

enum class StsReg : std::uint8_t { // EEPROM < 0x28, RAM >= 0x28
    Id = 0x05,
    Baud = 0x06,
    ReturnDelay = 0x07,
    ResponseLevel = 0x08,
    MinAngle = 0x09,
    MaxAngle = 0x0B,
    TorqueEnable = 0x28,
    Acc = 0x29,
    GoalPos = 0x2A,
    GoalTime = 0x2C,
    GoalSpeed = 0x2E,
    Lock = 0x37,
    PresentPos = 0x38,
    PresentSpeed = 0x3A,
    PresentLoad = 0x3C,
    PresentVolt = 0x3E,
    PresentTemp = 0x3F,
    Moving = 0x42,
    PresentCurrent = 0x45,
};

inline constexpr std::size_t kStsMaxServos = 8;
inline constexpr Microseconds kStsReplyTimeout{600}; // per-reply pacing (1 Mbaud)

inline constexpr int16_t kStsCenterTick = 2048;
inline constexpr int16_t kStsTicksPerRev = 4096;

// One block of state read with sync read (6 bytes from PresentPos).
struct ServoState {
    ServoTicks position{};    // ticks, 0..4095
    TicksPerSecond speed{};   // ticks/s, sign-magnitude on the wire, converted
    LoadTenthsPercent load{}; // 0.1 % of max, signed
    bool answered = false;

    bool operator==(const ServoState&) const = default;
};

struct SyncReadResult {
    std::array<ServoState, kStsMaxServos> servos{};
    std::uint8_t count = 0;    // requested servos (slots used in servos[])
    std::uint8_t answered = 0; // slots with answered == true

    bool operator==(const SyncReadResult&) const = default;
};

constexpr ServoTicks radians_to_ticks(Radians rad) {
    float t = static_cast<float>(kStsCenterTick) +
              rad.value * (static_cast<float>(kStsTicksPerRev) / (2.0f * std::numbers::pi_v<float>));
    t = std::clamp(t, 0.0f, 4095.0f);
    return ServoTicks{static_cast<int16_t>(t + 0.5f)};
}
constexpr Radians ticks_to_radians(ServoTicks ticks) {
    return Radians{(static_cast<float>(ticks.value - kStsCenterTick)) *
                   (2.0f * std::numbers::pi_v<float> / static_cast<float>(kStsTicksPerRev))};
}

// Bus time for one 250 Hz cycle at 1 Mbps (10 bits/byte), for budgeting.
constexpr Microseconds sts_cycle_time(std::uint8_t n_servos) {
    const uint32_t sw = 8u + 3u * n_servos;                           // sync write: hdr(7)+addr+len + n*(id+2) + chk
    const uint32_t srq = 8u + n_servos;                               // sync read request
    const uint32_t srp = static_cast<uint32_t>(n_servos) * (6u + 6u); // replies: hdr+id+len+err+6 data+chk
    return Microseconds{(sw + srq + srp) * 10u + static_cast<uint32_t>(n_servos) * 20u};
}

constexpr std::uint8_t sts_checksum(std::span<const std::byte> bytes) {
    uint32_t sum = 0;
    for (const std::byte b : bytes)
        sum += std::to_integer<uint32_t>(b);
    return static_cast<std::uint8_t>(~sum & 0xFFu);
}

// Builds FF FF ID LEN INSTR PARAMS CHK into out; returns packet size, or 0
// if out is too small for params.
constexpr std::size_t
sts_build_packet(ServoId id, StsInstr instr, std::span<const std::byte> params, std::span<std::byte> out) {
    if (out.size() < params.size() + 6) return 0;
    out[0] = std::byte{0xFF};
    out[1] = std::byte{0xFF};
    out[2] = static_cast<std::byte>(id.value);
    out[3] = static_cast<std::byte>(params.size() + 2);
    out[4] = static_cast<std::byte>(instr);
    for (std::size_t i = 0; i < params.size(); ++i)
        out[5 + i] = params[i];
    out[5 + params.size()] = static_cast<std::byte>(sts_checksum(out.subspan(2, 3 + params.size())));
    return params.size() + 6;
}

template <UartBus Bus> class StsBus {
   public:
    explicit StsBus(Bus& bus) : bus_(bus) {}

    [[nodiscard]] BusResult<void> ping(ServoId id) {
        return exchange(id, StsInstr::Ping, {}, {});
    }

    [[nodiscard]] BusResult<void> write_register(ServoId id, StsReg reg, std::span<const std::byte> data) {
        if (data.size() > kMaxData) return std::unexpected(bus_failure(BusError::InvalidArgument));
        std::array<std::byte, 1 + kMaxData> params{};
        params[0] = static_cast<std::byte>(reg);
        std::copy(data.begin(), data.end(), params.begin() + 1);
        const std::span<const std::byte> param_span(params.data(), data.size() + 1);
        if (id == ServoId::broadcast_id()) return send_packet(id, StsInstr::Write, param_span);
        return exchange(id, StsInstr::Write, param_span, {});
    }

    [[nodiscard]] BusResult<void> read_register(ServoId id, StsReg reg, std::span<std::byte> data) {
        const std::array<std::byte, 2> params{static_cast<std::byte>(reg), static_cast<std::byte>(data.size())};
        return exchange(id, StsInstr::Read, params, data);
    }

    // One packet sets goal position for all servos on the bus (no reply).
    [[nodiscard]] BusResult<void> sync_write_positions(std::span<const ServoId> ids,
                                                       std::span<const ServoTicks> positions) {
        if (ids.size() != positions.size() || ids.size() > kStsMaxServos) {
            return std::unexpected(bus_failure(BusError::InvalidArgument));
        }
        std::array<std::byte, 2 + kStsMaxServos * 3> params{};
        params[0] = static_cast<std::byte>(StsReg::GoalPos);
        params[1] = std::byte{2};
        for (std::size_t i = 0; i < ids.size(); ++i) {
            const auto le = to_le16(static_cast<std::uint16_t>(positions[i].value));
            params[2 + 3 * i] = static_cast<std::byte>(ids[i].value);
            params[3 + 3 * i] = le[0];
            params[4 + 3 * i] = le[1];
        }
        return send_packet(ServoId::broadcast_id(),
                           StsInstr::SyncWrite,
                           std::span<const std::byte>(params.data(), 2 + 3 * ids.size()));
    }

    // One request, count replies of PresentPos/Speed/Load; servos that stay
    // silent keep answered == false in their slot (no failure for the group).
    [[nodiscard]] BusResult<SyncReadResult> sync_read_state(std::span<const ServoId> ids) {
        if (ids.empty() || ids.size() > kStsMaxServos) {
            return std::unexpected(bus_failure(BusError::InvalidArgument));
        }
        std::array<std::byte, 2 + kStsMaxServos> params{};
        params[0] = static_cast<std::byte>(StsReg::PresentPos);
        params[1] = std::byte{6};
        for (std::size_t i = 0; i < ids.size(); ++i)
            params[2 + i] = static_cast<std::byte>(ids[i].value);
        if (auto rc = send_packet(
                ServoId::broadcast_id(), StsInstr::SyncRead, std::span<const std::byte>(params.data(), 2 + ids.size()));
            !rc) {
            return std::unexpected(rc.error());
        }
        SyncReadResult result;
        result.count = static_cast<std::uint8_t>(ids.size());
        // Read every reply, then match packets by ID. A silent servo only
        // costs its own slot and does not desynchronise the ones after it.
        std::array<std::byte, kStsMaxServos * 12> buf{};
        const Microseconds timeout{static_cast<uint32_t>(kStsReplyTimeout.value * ids.size())};
        auto got = bus_.read(std::span<std::byte>(buf).first(ids.size() * 12), timeout);
        if (!got) return std::unexpected(got.error());
        for (std::size_t j = 0; j + 12 <= *got;) {
            if (buf[j] != std::byte{0xFF} || buf[j + 1] != std::byte{0xFF} || buf[j + 3] != std::byte{8}) {
                ++j;
                continue;
            }
            const std::span<const std::byte> buf_view(buf);
            const std::span<const std::byte> pkt = buf_view.subspan(j, 12);
            if (sts_checksum(pkt.subspan(2, 9)) != std::to_integer<std::uint8_t>(pkt[11]) || pkt[4] != std::byte{0}) {
                j += 12;
                continue;
            }
            const auto id = ServoId{std::to_integer<std::uint8_t>(pkt[2])};
            for (std::size_t i = 0; i < ids.size(); ++i) {
                if (ids[i] != id || result.servos[i].answered) continue;
                const auto data = pkt.subspan(5, 6);
                result.servos[i].position = ServoTicks{from_le16s(data.subspan(0, 2))};
                result.servos[i].speed = TicksPerSecond{sign_magnitude(from_le16(data.subspan(2, 2)), 15)};
                result.servos[i].load = LoadTenthsPercent{sign_magnitude(from_le16(data.subspan(4, 2)), 10)};
                result.servos[i].answered = true;
                ++result.answered;
            }
            j += 12;
        }
        return result;
    }

    // EEPROM: unlock, write ReturnDelay = 0, relock. Needed to fit 5 servos
    // in a 4 ms (250 Hz) cycle.
    [[nodiscard]] BusResult<void> set_return_delay_zero(ServoId id) {
        const std::array<std::byte, 1> zero{std::byte{0}};
        const std::array<std::byte, 1> one{std::byte{1}};
        if (auto rc = write_register(id, StsReg::Lock, zero); !rc) return rc;
        auto rc = write_register(id, StsReg::ReturnDelay, zero);
        auto rc2 = write_register(id, StsReg::Lock, one);
        return rc ? rc : rc2;
    }

   private:
    static constexpr std::size_t kMaxData = 32;

    static constexpr int16_t sign_magnitude(std::uint16_t v, int signbit) {
        const std::uint16_t mag = static_cast<std::uint16_t>(v & static_cast<std::uint16_t>((1u << signbit) - 1u));
        return (v & static_cast<std::uint16_t>(1u << signbit)) != 0 ? static_cast<int16_t>(-static_cast<int16_t>(mag))
                                                                    : static_cast<int16_t>(mag);
    }

    [[nodiscard]] BusResult<void> send_packet(ServoId id, StsInstr instr, std::span<const std::byte> params) {
        std::array<std::byte, 6 + 1 + kMaxData> pkt{}; // header+chk + addr + max write data
        const std::size_t n = sts_build_packet(id, instr, params, pkt);
        if (n == 0) return std::unexpected(bus_failure(BusError::InvalidArgument));
        const auto request = std::span<const std::byte>(pkt).first(n);
        bus_.discard_input();
        if (auto rc = bus_.write(request); !rc) return rc;
        std::array<std::byte, 6 + 1 + kMaxData> echo{};
        const auto echoed = std::span<std::byte>(echo).first(n);
        auto got = bus_.read(echoed, kStsReplyTimeout);
        if (!got) return std::unexpected(got.error());
        if (*got != n) return std::unexpected(bus_failure(BusError::ShortTransfer));
        if (!std::ranges::equal(echoed, request)) return std::unexpected(bus_failure(BusError::BadEcho));
        return {};
    }

    // Send a request and read its status packet (FF FF ID LEN ERR PARAMS CHK);
    // params_out receives the LEN-2 parameter bytes (may be empty).
    [[nodiscard]] BusResult<void>
    exchange(ServoId id, StsInstr instr, std::span<const std::byte> params, std::span<std::byte> params_out) {
        if (auto rc = send_packet(id, instr, params); !rc) return rc;
        std::array<std::byte, 6 + kMaxData> buf{};
        const std::size_t want = 6 + params_out.size();
        auto got = bus_.read(std::span<std::byte>(buf).subspan(0, want), kStsReplyTimeout);
        if (!got) return std::unexpected(got.error());
        if (*got != want) return std::unexpected(bus_failure(BusError::ShortTransfer));
        if (buf[0] != std::byte{0xFF} || buf[1] != std::byte{0xFF} ||
            buf[3] != static_cast<std::byte>(params_out.size() + 2)) {
            return std::unexpected(bus_failure(BusError::BadHeader));
        }
        if (ServoId{std::to_integer<std::uint8_t>(buf[2])} != id) {
            return std::unexpected(bus_failure(BusError::BadId));
        }
        if (sts_checksum(std::span<const std::byte>(buf).subspan(2, 3 + params_out.size())) !=
            std::to_integer<std::uint8_t>(buf[5 + params_out.size()])) {
            return std::unexpected(bus_failure(BusError::BadChecksum));
        }
        if (buf[4] != std::byte{0}) {
            return std::unexpected(BusFailure{BusError::ServoError, std::to_integer<std::uint8_t>(buf[4])});
        }
        for (std::size_t i = 0; i < params_out.size(); ++i)
            params_out[i] = buf[5 + i];
        return {};
    }

    Bus& bus_;
};

} // namespace bny
