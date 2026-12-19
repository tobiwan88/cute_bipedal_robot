#pragma once
// Complementary-filter gravity estimator. Sim convention (level: (0,0,-1)) is the negation of the measured
// specific force, hence gravity = -normalize(accelerometer).
#include "bny_units.hpp"
#include <array>

namespace bny {

inline constexpr Seconds kEstTau{0.05f}; // accelerometer correction time constant

struct Estimator {
    GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}}; // placeholder until initialized
    bool initialized = false;
};

// What the control loop reads from the estimator; the default is the level placeholder before the first IMU sample.
struct EstSnapshot {
    GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}};
    AngularVelocity angular_velocity{};
    bool initialized = false;

    bool operator==(const EstSnapshot&) const = default;
};

void est_init(Estimator& estimator, const Acceleration& accelerometer);

// Rodrigues gyro prediction + accelerometer correction; dt <= 0 is a no-op, a zero accelerometer skips the
// correction, an uninitialized estimator initializes.
void est_update(Estimator& estimator, const Acceleration& accelerometer, const AngularVelocity& gyroscope, Seconds dt);

} // namespace bny
