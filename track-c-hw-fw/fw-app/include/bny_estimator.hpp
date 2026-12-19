#pragma once
// Complementary-filter gravity estimator (no heap). Sim convention (level:
// (0,0,-1)) is the negation of measured specific force, hence
// gravity = -normalize(accelerometer) throughout.
#include <array>
#include <cstdint>
#include <span>

namespace bny {

inline constexpr float kEstTauS = 0.05f; // correction time constant (s)
inline constexpr float kEstGain = 0.02f; // gain at a 1 ms step

using Vec3 = std::array<float, 3>;

struct Estimator {
    Vec3 gravity_direction{0.0f, 0.0f, -1.0f}; // placeholder until est_init
    bool initialized = false;
};

void est_init(Estimator& estimator, std::span<const float, 3> accelerometer_m_s2);

// Rodrigues gyro prediction + accelerometer correction; dt_s <= 0 is a no-op,
// zero/tiny accel skips the correction, uninitialized estimates initialize.
void est_update(Estimator& estimator,
                std::span<const float, 3> accelerometer_m_s2,
                std::span<const float, 3> gyroscope_rad_s,
                float dt_s);

} // namespace bny
