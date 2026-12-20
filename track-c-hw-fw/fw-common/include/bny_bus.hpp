#pragma once
// Bus error type and the bus concepts every fw-common driver is templated on: the ESP-IDF adapters in fw-idf
// and the fake buses in the host tests are different types satisfying the same concept.
#include "bny_units.hpp"
#include <concepts>
#include <cstddef>
#include <cstdint>
#include <expected>
#include <span>
#include <string_view>

namespace bny {

enum class BusError : std::uint8_t {
    Timeout,         // no (more) data within the deadline
    Nack,            // device did not acknowledge
    ShortTransfer,   // fewer bytes moved than requested
    BadAddress,      // address does not match the bound device
    BadId,           // unexpected identity register / packet id
    BadHeader,       // packet header bytes wrong
    BadChecksum,     // packet checksum mismatch
    BadEcho,         // half-duplex bus: received bytes differ from what was sent
    ServoError,      // servo answered with error bits (see BusFailure::servo_error)
    InvalidArgument, // bad config/lengths caught before touching the bus
    NotReady,        // No new sensor sample yet.
    DriverInit,      // ESP-IDF driver or GPIO setup failed before any transfer
};

constexpr std::string_view to_string(BusError error) {
    switch (error) {
    case BusError::Timeout:
        return "timeout";
    case BusError::Nack:
        return "nack";
    case BusError::ShortTransfer:
        return "short-transfer";
    case BusError::BadAddress:
        return "bad-address";
    case BusError::BadId:
        return "bad-id";
    case BusError::BadHeader:
        return "bad-header";
    case BusError::BadChecksum:
        return "bad-checksum";
    case BusError::BadEcho:
        return "bad-echo";
    case BusError::ServoError:
        return "servo-error";
    case BusError::InvalidArgument:
        return "invalid-argument";
    case BusError::NotReady:
        return "not-ready";
    case BusError::DriverInit:
        return "driver-init";
    }
    return "unknown";
}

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
    { bus.discard_input() } -> std::same_as<void>;
};

} // namespace bny
