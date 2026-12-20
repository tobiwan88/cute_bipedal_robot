#pragma once
// Strongly typed quantities for values that cross module boundaries (driver samples, commands, joint angles),
// so different units cannot be mixed up. Erased to plain numbers only in the policy observation and the wire
// structs in bny_link.h.
#include <array>
#include <compare>
#include <cstddef>
#include <cstdint>

namespace bny {

template <typename Tag, typename T> struct StrongValue {
    T value{};

    constexpr StrongValue() = default;
    constexpr explicit StrongValue(T input) : value(input) {}

    [[nodiscard]] constexpr bool is_zero() const {
        return value == T{};
    }
    bool operator==(const StrongValue&) const = default;
    auto operator<=>(const StrongValue&) const = default;
};

// 3-axis quantity; distinct tags keep Acceleration, AngularVelocity and GravityDirection apart.
template <typename Tag> struct Vec3Value {
    std::array<float, 3> value{};

    constexpr Vec3Value() = default;
    constexpr explicit Vec3Value(std::array<float, 3> input) : value(input) {}

    constexpr float& operator[](std::size_t i) {
        return value[i];
    }
    [[nodiscard]] constexpr float operator[](std::size_t i) const {
        return value[i];
    }
    bool operator==(const Vec3Value&) const = default;
};

struct MillimetresPerSecondTag;
struct MilliradiansPerSecondTag;
struct MillisecondsTag;
struct MicrosecondsTag;
struct MonotonicMicrosecondsTag;
struct DurationMicrosecondsTag;
struct DegreesTag;
struct CentidegreesTag;
struct RadiansTag;
struct RadiansPerSecondTag;
struct MetresPerSecondTag;
struct MetresTag;
struct SecondsTag;
struct VoltsTag;
struct AmpsTag;
struct WattsTag;
struct OhmsTag;
struct ServoTicksTag;
struct TicksPerSecondTag;
struct LoadTenthsPercentTag;
struct I2cAddressTag;
struct AccelerationTag;
struct AngularVelocityTag;
struct GravityDirectionTag;

using MillimetresPerSecond = StrongValue<MillimetresPerSecondTag, std::int16_t>;
using MilliradiansPerSecond = StrongValue<MilliradiansPerSecondTag, std::int16_t>;
using Milliseconds = StrongValue<MillisecondsTag, std::uint64_t>;
using Microseconds = StrongValue<MicrosecondsTag, std::uint32_t>;
using MonotonicMicroseconds = StrongValue<MonotonicMicrosecondsTag, std::int64_t>; // esp_timer time since boot
using DurationMicroseconds = StrongValue<DurationMicrosecondsTag, std::int64_t>; // signed difference of two timestamps
using Degrees = StrongValue<DegreesTag, std::int8_t>;
using Centidegrees = StrongValue<CentidegreesTag, std::int16_t>;
using Radians = StrongValue<RadiansTag, float>;
using RadiansPerSecond = StrongValue<RadiansPerSecondTag, float>;
using MetresPerSecond = StrongValue<MetresPerSecondTag, float>;
using Metres = StrongValue<MetresTag, float>;
using Seconds = StrongValue<SecondsTag, float>;
using Volts = StrongValue<VoltsTag, float>;
using Amps = StrongValue<AmpsTag, float>;
using Watts = StrongValue<WattsTag, float>;
using Ohms = StrongValue<OhmsTag, float>;
using ServoTicks = StrongValue<ServoTicksTag, std::int16_t>;
using TicksPerSecond = StrongValue<TicksPerSecondTag, std::int16_t>;
using LoadTenthsPercent = StrongValue<LoadTenthsPercentTag, std::int16_t>;
using I2cAddress = StrongValue<I2cAddressTag, std::uint8_t>;

using Acceleration = Vec3Value<AccelerationTag>;         // m/s^2 per axis
using AngularVelocity = Vec3Value<AngularVelocityTag>;   // rad/s per axis
using GravityDirection = Vec3Value<GravityDirectionTag>; // unitless, magnitude ~1

constexpr Radians operator-(Radians a, Radians b) {
    return Radians{a.value - b.value};
}

constexpr MetresPerSecond metres_per_second(MillimetresPerSecond speed) {
    return MetresPerSecond{static_cast<float>(speed.value) / 1000.0f};
}
constexpr RadiansPerSecond radians_per_second(MilliradiansPerSecond rate) {
    return RadiansPerSecond{static_cast<float>(rate.value) / 1000.0f};
}
constexpr DurationMicroseconds operator-(MonotonicMicroseconds now, MonotonicMicroseconds earlier) {
    return DurationMicroseconds{now.value - earlier.value};
}
constexpr MonotonicMicroseconds operator+(MonotonicMicroseconds start, Microseconds duration) {
    return MonotonicMicroseconds{start.value + static_cast<std::int64_t>(duration.value)};
}
// Keep monotonic timestamps wide. Only the wire uptime wraps at 32 bits.
constexpr Milliseconds elapsed_milliseconds(Milliseconds now, Milliseconds earlier) {
    return Milliseconds{now.value - earlier.value};
}

// Saturating float -> int16 conversion for wire/telemetry fields.
constexpr std::int16_t saturating_int16(float v) {
    if (v > 32767.0f) return 32767;
    if (v < -32768.0f) return -32768;
    return static_cast<std::int16_t>(v);
}

} // namespace bny
