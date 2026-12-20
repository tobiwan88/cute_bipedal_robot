#include "bny_estimator.hpp"
#include <algorithm>
#include <cmath>

namespace bny {
namespace {

using Vec3 = std::array<float, 3>;

constexpr float kEps = 1e-6f;

float norm(const Vec3& v) {
    return std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
}

} // namespace

void est_init(Estimator& est, const Acceleration& acc_m_s2) {
    const float n = norm(acc_m_s2.value);
    if (!(n > kEps)) { // zero, tiny, or NaN accel: keep placeholder, stay uninitialized
        est.gravity_direction = GravityDirection{Vec3{0.0f, 0.0f, -1.0f}};
        est.initialized = false;
        return;
    }
    const float inv = -1.0f / n; // sim convention: negated specific force
    est.gravity_direction = GravityDirection{Vec3{acc_m_s2[0] * inv, acc_m_s2[1] * inv, acc_m_s2[2] * inv}};
    est.initialized = true;
}

void est_update(Estimator& est, const Acceleration& acc_m_s2, const AngularVelocity& gyro_rad_s, Seconds dt_s) {
    if (!(dt_s.value > 0.0f)) return; // dt <= 0 (or NaN): no-op
    if (!est.initialized || dt_s.value > kMaxEstimateAge.value / 1000.0f) {
        est_init(est, acc_m_s2);
        return;
    }

    Vec3 g = est.gravity_direction.value;

    // Predict: rotate g by the rotation vector v = -gyro*dt (Rodrigues). Body-frame gyro omega gives
    // dg/dt = -omega x g, i.e. g_new = Exp(-omega*dt) @ g_old.
    const Vec3 v{-gyro_rad_s[0] * dt_s.value, -gyro_rad_s[1] * dt_s.value, -gyro_rad_s[2] * dt_s.value};
    const float angle = norm(v);
    if (angle > kEps) {
        const Vec3 k{v[0] / angle, v[1] / angle, v[2] / angle}; // unit axis
        const float c = std::cos(angle), s = std::sin(angle);
        const Vec3 cross{k[1] * g[2] - k[2] * g[1], k[2] * g[0] - k[0] * g[2], k[0] * g[1] - k[1] * g[0]};
        const float dot = k[0] * g[0] + k[1] * g[1] + k[2] * g[2];
        for (size_t i = 0; i < 3; ++i)
            g[i] = g[i] * c + cross[i] * s + k[i] * dot * (1.0f - c);
    }

    // Correct toward the accelerometer direction (negated, as in est_init).
    const float an = norm(acc_m_s2.value);
    if (an > kEps) {
        const float gain = std::clamp(1.0f - std::exp(-dt_s.value / kEstTau.value), 0.0f, 1.0f);
        for (size_t i = 0; i < 3; ++i)
            g[i] += gain * (-acc_m_s2[i] / an - g[i]);
    }

    const float n = norm(g);
    if (n > kEps) { // degenerate norm: keep the previous estimate
        est.gravity_direction = GravityDirection{Vec3{g[0] / n, g[1] / n, g[2] / n}};
    }
}

} // namespace bny
