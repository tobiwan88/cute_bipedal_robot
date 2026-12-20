#pragma once
// Complementary-filter gravity estimator. Sim convention (level: (0,0,-1)) is the negation of the measured
// specific force, hence gravity = -normalize(accelerometer).
#include "bny_config_gen.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstdint>
#include <optional>

namespace bny {

inline constexpr Milliseconds kMaxEstimateAge{1000u / cfg::kPolicyHz};
inline constexpr Seconds kEstimatorTau{0.05f}; // accelerometer correction time constant

// With block data update, the first unread sample after a gap can predate the gap.
class SampleClock {
   public:
    struct Interval {
        Seconds dt;
        Milliseconds earliest;
    };
    [[nodiscard]] std::optional<Interval> accept(MonotonicMicroseconds now) {
        const auto previous = previous_;
        previous_ = now;
        if (!previous || now <= *previous ||
            elapsed_microseconds(now, *previous) > static_cast<std::int64_t>(kMaxEstimateAge.value * 1000))
            return std::nullopt;
        // The last successful burst is the lower bound on when this sample became ready.
        return Interval{Seconds{static_cast<float>(elapsed_microseconds(now, *previous)) / 1.0e6f},
                        Milliseconds{static_cast<std::uint64_t>(previous->value / 1000)}};
    }

   private:
    std::optional<MonotonicMicroseconds> previous_;
};

// Rodrigues gyro prediction + accelerometer correction; update() with dt <= 0 is a no-op, a zero accelerometer skips
// the correction, and the caller restarts with a fresh estimator after a gap (SampleClock).
class GravityEstimator {
   public:
    void init(const Acceleration& accelerometer);
    void update(const Acceleration& accelerometer, const AngularVelocity& gyroscope, Seconds dt);

    [[nodiscard]] const GravityDirection& gravity() const {
        return gravity_;
    }
    [[nodiscard]] bool initialized() const {
        return initialized_;
    }

   private:
    GravityDirection gravity_{std::array<float, 3>{0.0f, 0.0f, -1.0f}}; // placeholder until initialized
    bool initialized_ = false;
};

// What the control loop reads from the estimator; the default is the level placeholder before the first IMU sample.
struct EstimateSnapshot {
    GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}};
    AngularVelocity angular_velocity{};
    bool initialized = false;

    std::optional<Milliseconds> sampled_at{};

    bool operator==(const EstimateSnapshot&) const = default;
};

} // namespace bny
