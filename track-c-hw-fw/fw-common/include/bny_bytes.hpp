#pragma once
// Byte-order helpers for the device wire formats (LSM little-endian, INA226
// big-endian, STS little-endian). Explicit shifts via std::to_integer: no
// alignment assumptions, no UB, and the compiler turns these into a single
// load/byteswap where profitable.
#include <array>
#include <cstddef>
#include <cstdint>
#include <span>

namespace bny {

// Callers pass a 2-byte subspan; only the first two bytes are read.
constexpr std::uint16_t from_le16(std::span<const std::byte> b) {
    return static_cast<std::uint16_t>(std::to_integer<std::uint16_t>(b[0]) |
                                      (std::to_integer<std::uint16_t>(b[1]) << 8u));
}
constexpr std::uint16_t from_be16(std::span<const std::byte> b) {
    return static_cast<std::uint16_t>((std::to_integer<std::uint16_t>(b[0]) << 8u) |
                                      std::to_integer<std::uint16_t>(b[1]));
}
constexpr std::int16_t from_le16s(std::span<const std::byte> b) {
    return static_cast<std::int16_t>(from_le16(b));
}
constexpr std::int16_t from_be16s(std::span<const std::byte> b) {
    return static_cast<std::int16_t>(from_be16(b));
}
constexpr std::array<std::byte, 2> to_le16(std::uint16_t v) {
    return {static_cast<std::byte>(v & 0xFFu), static_cast<std::byte>((v >> 8u) & 0xFFu)};
}
constexpr std::array<std::byte, 2> to_be16(std::uint16_t v) {
    return {static_cast<std::byte>((v >> 8u) & 0xFFu), static_cast<std::byte>(v & 0xFFu)};
}

} // namespace bny
