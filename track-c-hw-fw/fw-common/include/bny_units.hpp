#pragma once
// Strongly typed physical quantities, shared by fw-common (drivers) and
// fw-app (logic): values of different quantities cannot be mixed up at
// compile time. This header lives in fw-common (the lowest layer) so device
// drivers can already return typed samples; the type is erased to a plain
// number only at the two boundaries that are numbers by definition — the
// dimensionless policy observation (assemble_obs) and the packed wire
// structs in bny_link.h. Conversions are constexpr functions with the
// target unit in the name.
#include <array>
#include <compare>
#include <cstddef>
#include <cstdint>
#include <type_traits>

namespace bny {

template <typename Tag, typename T> struct StrongValue {
    T value{};

    constexpr StrongValue() = default;
    constexpr explicit StrongValue(T input) : value(input) {}

    [[nodiscard]] constexpr bool is_zero() const {
        return value == T{};
    }
    [[nodiscard]] constexpr StrongValue operator-() const
        requires std::is_signed_v<T>
    {
        return StrongValue{static_cast<T>(-value)};
    }
    friend constexpr StrongValue operator+(StrongValue a, StrongValue b) {
        return StrongValue{static_cast<T>(a.value + b.value)};
    }
    friend constexpr StrongValue operator-(StrongValue a, StrongValue b) {
        return StrongValue{static_cast<T>(a.value - b.value)};
    }
    friend constexpr StrongValue operator*(StrongValue a, T scale)
        requires std::is_floating_point_v<T>
    {
        return StrongValue{static_cast<T>(a.value * scale)};
    }
    friend constexpr StrongValue operator*(T scale, StrongValue a)
        requires std::is_floating_point_v<T>
    {
        return a * scale;
    }
    bool operator==(const StrongValue&) const = default;
    auto operator<=>(const StrongValue&) const = default;
};

// 3-axis quantity (acceleration, angular velocity, gravity direction, ...).
// Distinct tags make e.g. Acceleration and AngularVelocity non-interchangeable.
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
    friend constexpr Vec3Value operator+(Vec3Value a, Vec3Value b) {
        return Vec3Value{{a.value[0] + b.value[0], a.value[1] + b.value[1], a.value[2] + b.value[2]}};
    }
    friend constexpr Vec3Value operator-(Vec3Value a, Vec3Value b) {
        return Vec3Value{{a.value[0] - b.value[0], a.value[1] - b.value[1], a.value[2] - b.value[2]}};
    }
    friend constexpr Vec3Value operator*(Vec3Value a, float scale) {
        return Vec3Value{{a.value[0] * scale, a.value[1] * scale, a.value[2] * scale}};
    }
    friend constexpr Vec3Value operator*(float scale, Vec3Value a) {
        return a * scale;
    }
    bool operator==(const Vec3Value&) const = default;
};

struct MillimetresPerSecondTag;
struct MilliradiansPerSecondTag;
struct MillisecondsTag;
struct MicrosecondsTag;
struct DegreesTag;
struct CentidegreesTag;
struct RadiansTag;
struct RadiansPerSecondTag;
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

using MillimetresPerSecond = StrongValue<MillimetresPerSecondTag, int16_t>;
using MilliradiansPerSecond = StrongValue<MilliradiansPerSecondTag, int16_t>;
using Milliseconds = StrongValue<MillisecondsTag, uint32_t>;
using Microseconds = StrongValue<MicrosecondsTag, uint32_t>;
using Degrees = StrongValue<DegreesTag, int8_t>;
using Centidegrees = StrongValue<CentidegreesTag, int16_t>;
using Radians = StrongValue<RadiansTag, float>;
using RadiansPerSecond = StrongValue<RadiansPerSecondTag, float>;
using Metres = StrongValue<MetresTag, float>;
using Seconds = StrongValue<SecondsTag, float>;
using Volts = StrongValue<VoltsTag, float>;
using Amps = StrongValue<AmpsTag, float>;
using Watts = StrongValue<WattsTag, float>;
using Ohms = StrongValue<OhmsTag, float>;
using ServoTicks = StrongValue<ServoTicksTag, int16_t>;
using TicksPerSecond = StrongValue<TicksPerSecondTag, int16_t>;
using LoadTenthsPercent = StrongValue<LoadTenthsPercentTag, int16_t>;
using I2cAddress = StrongValue<I2cAddressTag, uint8_t>;

using Acceleration = Vec3Value<AccelerationTag>;         // m/s^2 per axis
using AngularVelocity = Vec3Value<AngularVelocityTag>;   // rad/s per axis
using GravityDirection = Vec3Value<GravityDirectionTag>; // unitless, magnitude ~1

constexpr float metres_per_second(MillimetresPerSecond speed) {
    return static_cast<float>(speed.value) / 1000.0f;
}
constexpr float radians_per_second(MilliradiansPerSecond rate) {
    return static_cast<float>(rate.value) / 1000.0f;
}
// Unsigned wraparound subtraction: correct elapsed time across a 32-bit wrap.
constexpr Milliseconds elapsed_milliseconds(Milliseconds now, Milliseconds earlier) {
    return Milliseconds{static_cast<uint32_t>(now.value - earlier.value)};
}

// Saturating float -> int16 conversion for wire/telemetry fields.
constexpr int16_t saturating_int16(float v) {
    if (v > 32767.0f) return 32767;
    if (v < -32768.0f) return -32768;
    return static_cast<int16_t>(v);
}

} // namespace bny
