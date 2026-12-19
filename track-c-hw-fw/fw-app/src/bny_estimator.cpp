#include "bny_estimator.hpp"
#include <array>
#include <cmath>

namespace bny {
namespace {

constexpr float kEps = 1e-6f;

// Estimator-internal quantities get their own tags (not shared units): the
// rotation vector -omega*dt [rad] and its normalized axis [unitless]. The
// cross product k x g lives in gravity-direction space, so it reuses
// GravityDirection below.
struct RotationVectorTag;
struct RotationAxisTag;
using RotationVector = Vec3Value<RotationVectorTag>;
using RotationAxis = Vec3Value<RotationAxisTag>;

template <typename Tag> float vec_norm(const Vec3Value<Tag>& v) {
    return std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
}

} // namespace

void est_init(Estimator& est, const Acceleration& acc_m_s2) {
    const float n = vec_norm(acc_m_s2);
    if (!(n > kEps)) { // zero, tiny, or NaN accel: keep placeholder, stay uninitialized
        est.gravity_direction = GravityDirection{std::array<float, 3>{0.0f, 0.0f, -1.0f}};
        est.initialized = false;
        return;
    }
    // Sim convention is the negation of the measured specific force (see header).
    const float inv = -1.0f / n;
    est.gravity_direction =
        GravityDirection{std::array<float, 3>{acc_m_s2[0] * inv, acc_m_s2[1] * inv, acc_m_s2[2] * inv}};
    est.initialized = true;
}

void est_update(Estimator& est, const Acceleration& acc_m_s2, const AngularVelocity& gyro_rad_s, Seconds dt_s) {
    if (!(dt_s.value > 0.0f)) return; // dt <= 0 (or NaN): no-op
    if (!est.initialized) {
        est_init(est, acc_m_s2);
        return;
    }

    GravityDirection g = est.gravity_direction;

    // Predict: rotate g by rotation vector v = -gyro*dt (Rodrigues). Body-frame
    // gyro omega gives dg/dt = -omega x g, i.e. g_new = Exp(-omega*dt) @ g_old.
    const RotationVector v{
        std::array<float, 3>{-gyro_rad_s[0] * dt_s.value, -gyro_rad_s[1] * dt_s.value, -gyro_rad_s[2] * dt_s.value}};
    const float angle = vec_norm(v);
    if (angle > kEps) {
        const float inv = 1.0f / angle;
        const RotationAxis k{std::array<float, 3>{v[0] * inv, v[1] * inv, v[2] * inv}};
        const float c = std::cos(angle), s = std::sin(angle);
        const GravityDirection cross{std::array<float, 3>{
            k[1] * g[2] - k[2] * g[1],
            k[2] * g[0] - k[0] * g[2],
            k[0] * g[1] - k[1] * g[0],
        }};
        const float dot = k[0] * g[0] + k[1] * g[1] + k[2] * g[2];
        for (int i = 0; i < 3; ++i)
            g[(size_t)i] = g[(size_t)i] * c + cross[(size_t)i] * s + k[(size_t)i] * dot * (1.0f - c);
    }

    // Correct toward the accelerometer direction (sim convention: negated).
    const float an = vec_norm(acc_m_s2);
    if (an > kEps) {
        float gain = 1.0f - std::exp(-dt_s.value / kEstTau.value);
        if (gain < 0.0f) gain = 0.0f;
        if (gain > 1.0f) gain = 1.0f;
        const float inv = -1.0f / an;
        for (int i = 0; i < 3; ++i) {
            const float m = acc_m_s2[(size_t)i] * inv;
            g[(size_t)i] += gain * (m - g[(size_t)i]);
        }
    }

    const float n = vec_norm(g);
    if (n > kEps) {
        const float inv = 1.0f / n;
        est.gravity_direction = GravityDirection{std::array<float, 3>{g[0] * inv, g[1] * inv, g[2] * inv}};
    }
    // Degenerate norm: keep the previous estimate untouched.
}

} // namespace bny
