#pragma once
// Complementary-filter gravity estimator (no heap, no std::vector).
// Sign convention mirrors track-b-sim/bunny_env.py:584-585 (_gravity_body =
// R^T @ (0,0,-1)) and its use in _obs (line 605): upright level gives
// gravity = (0, 0, -1). A physical accelerometer at rest measures specific
// force, the negation of that vector (upright: (0, 0, +9.81) m/s^2), so the
// measured sim-convention direction here is -normalize(acc_m_s2).
#include <array>
#include <cstdint>
#include <span>

namespace bny {

// Correction time constant: gain(dt) = 1 - exp(-dt / kEstTauS).
inline constexpr float kEstTauS = 0.05f;
// Approximate correction gain at a 1 ms step (1 - exp(-0.001 / kEstTauS) ~= 0.0198).
inline constexpr float kEstGain = 0.02f;

using Vec3 = std::array<float, 3>;

struct Estimator {
    // Unit gravity direction in body frame, sim convention (level: (0, 0, -1)).
    // Default is the uninitialized placeholder; call est_init before trusting it.
    Vec3 gravity{0.0f, 0.0f, -1.0f};
    bool initialized = false;
};

// gravity = -normalize(acc_m_s2). Zero/tiny accel keeps the placeholder and
// leaves initialized = false.
void est_init(Estimator& est, std::span<const float, 3> acc_m_s2);

// Predict by rotating gravity with the body gyro (exact Rodrigues step for
// the rotation vector -gyro*dt, since dg_body/dt = -gyro x g_body), correct
// toward -normalize(acc_m_s2) with gain 1-exp(-dt/kEstTauS), re-normalize.
// Guards: dt_s <= 0 is a no-op; zero/tiny accel skips the correction (gyro
// prediction still applies); an uninitialized estimator is initialized from
// acc_m_s2 instead of stepping.
void est_update(Estimator& est, std::span<const float, 3> acc_m_s2, std::span<const float, 3> gyro_rad_s, float dt_s);

} // namespace bny
