#pragma once
// Complementary-filter gravity estimator (no heap). Sim convention (level:
// (0,0,-1)) is the negation of measured specific force, hence
// gravity = -normalize(accelerometer) throughout. Inputs are typed
// quantities (Acceleration m/s^2, AngularVelocity rad/s, Seconds dt) so the
// two vector inputs cannot be swapped by accident.
#include "bny_units.hpp"
#include <array>
#include <cstdint>

namespace bny {

inline constexpr Seconds kEstTau{0.05f}; // correction time constant (s)

struct Estimator {
    GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}}; // placeholder until est_init
    bool initialized = false;
};

void est_init(Estimator& estimator, const Acceleration& accelerometer);

/// Rodrigues gyro prediction + accelerometer correction; dt <= 0 is a no-op,
/// zero/tiny accel skips the correction, uninitialized estimates initialize.
void est_update(Estimator& estimator, const Acceleration& accelerometer, const AngularVelocity& gyroscope, Seconds dt);

} // namespace bny
