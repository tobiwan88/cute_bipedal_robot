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
    [[nodiscard]] std::optional<Interval> accept(std::int64_t now_us) {
        const auto previous = previous_us_;
        previous_us_ = now_us;
        if (!previous || now_us <= *previous ||
            now_us - *previous > static_cast<std::int64_t>(kMaxEstimateAge.value * 1000))
            return std::nullopt;
        // The last successful burst is the lower bound on when this sample became ready.
        return Interval{Seconds{static_cast<float>(now_us - *previous) / 1.0e6f},
                        Milliseconds{static_cast<std::uint64_t>(*previous / 1000)}};
    }

   private:
    std::optional<std::int64_t> previous_us_;
};

struct Estimator {
    GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}}; // placeholder until initialized
    bool initialized = false;
};

// What the control loop reads from the estimator; the default is the level placeholder before the first IMU sample.
struct EstimateSnapshot {
    GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}};
    AngularVelocity angular_velocity{};
    bool initialized = false;

    std::optional<Milliseconds> sampled_at{};

    bool operator==(const EstimateSnapshot&) const = default;
};

void est_init(Estimator& estimator, const Acceleration& accelerometer);

// Rodrigues gyro prediction + accelerometer correction; dt <= 0 is a no-op, a zero accelerometer skips the
// correction; the caller restarts after a gap (SampleClock).
void est_update(Estimator& estimator, const Acceleration& accelerometer, const AngularVelocity& gyroscope, Seconds dt);

} // namespace bny
