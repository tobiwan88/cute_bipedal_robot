#pragma once
// Strongly typed scalar units: values of different physical quantities (and
// raw wire integers) cannot be mixed up at compile time. Conversions are
// constexpr functions with the target unit in the name.
#include <compare>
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

struct MillimetresPerSecondTag;
struct MilliradiansPerSecondTag;
struct MillisecondsTag;
struct DegreesTag;

using MillimetresPerSecond = StrongValue<MillimetresPerSecondTag, int16_t>;
using MilliradiansPerSecond = StrongValue<MilliradiansPerSecondTag, int16_t>;
using Milliseconds = StrongValue<MillisecondsTag, uint32_t>;
using Degrees = StrongValue<DegreesTag, int8_t>;

constexpr float metres_per_second(MillimetresPerSecond speed) {
    return (float)speed.value / 1000.0f;
}
constexpr float radians_per_second(MilliradiansPerSecond rate) {
    return (float)rate.value / 1000.0f;
}
// Unsigned wraparound subtraction: correct elapsed time across a 32-bit wrap.
constexpr uint32_t elapsed_milliseconds(Milliseconds now, Milliseconds earlier) {
    return now.value - earlier.value;
}

} // namespace bny
