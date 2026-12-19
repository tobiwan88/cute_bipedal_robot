#pragma once
// Bus error model and the static bus interfaces every fw-common driver is
// templated on. One error type for all drivers (no per-driver int-code
// dialects), std::expected so a failed transfer cannot be silently ignored,
// and C++20 concepts instead of void* + function-pointer HAL tables: the
// ESP-IDF adapters in fw-idf and the fake buses in the host tests are just
// structurally different types satisfying the same concept. Zero cost —
// the calls inline across the driver boundary.
#include "bny_units.hpp"
#include <concepts>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <span>

namespace bny {

enum class BusError : std::uint8_t {
    Timeout,         // no (more) data within the deadline
    Nack,            // device did not acknowledge
    ShortTransfer,   // fewer bytes moved than requested
    BadAddress,      // address does not match the bound device
    BadId,           // unexpected identity register / packet id
    BadHeader,       // packet header bytes wrong
    BadChecksum,     // packet checksum mismatch
    ServoError,      // servo answered with error bits (see BusFailure::servo_error)
    InvalidArgument, // bad config/lengths caught before touching the bus
};

struct BusFailure {
    BusError kind = BusError::Timeout;
    std::uint8_t servo_error{}; // raw STS error bits, only for kind == ServoError

    bool operator==(const BusFailure&) const = default;
};

template <typename T> using BusResult = std::expected<T, BusFailure>;

inline constexpr BusFailure bus_failure(BusError kind) {
    return BusFailure{kind, 0};
}

// Full-duplex SPI: tx and rx spans have equal length; rx is fully overwritten.
template <typename T>
concept SpiBus = requires(T& bus, std::span<const std::byte> tx, std::span<std::byte> rx) {
    { bus.transfer(tx, rx) } -> std::same_as<BusResult<void>>;
};

// I2C register access: tx is written first (register pointer + data), then rx
// is read in the same transaction when non-empty (repeated start on ESP-IDF).
template <typename T>
concept I2cBus = requires(T& bus, I2cAddress addr, std::span<const std::byte> tx, std::span<std::byte> rx) {
    { bus.transfer(addr, tx, rx) } -> std::same_as<BusResult<void>>;
};

// Byte stream (STS3215 half-duplex UART). read() returns the number of bytes
// actually received (may be short on timeout); judging completeness is the
// driver's job. write() must have flushed (TX done) before returning — the
// half-duplex direction switch depends on it.
template <typename T>
concept UartBus = requires(T& bus, std::span<const std::byte> tx, std::span<std::byte> rx, Microseconds timeout) {
    { bus.write(tx) } -> std::same_as<BusResult<void>>;
    { bus.read(rx, timeout) } -> std::same_as<BusResult<std::size_t>>;
};

} // namespace bny
