#include "bny_estimator.hpp"
#include <cmath>

namespace bny {
namespace {

constexpr float kEps = 1e-6f;

float vec_norm(const float v[3]) {
    return std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]);
}

} // namespace

void est_init(Estimator& est, const float acc_m_s2[3]) {
    const float n = vec_norm(acc_m_s2);
    if (!(n > kEps)) { // zero, tiny, or NaN accel: keep placeholder, stay uninitialized
        est.gravity[0] = 0.0f;
        est.gravity[1] = 0.0f;
        est.gravity[2] = -1.0f;
        est.initialized = false;
        return;
    }
    // Sim convention is the negation of the measured specific force (see header).
    const float inv = -1.0f / n;
    est.gravity[0] = acc_m_s2[0] * inv;
    est.gravity[1] = acc_m_s2[1] * inv;
    est.gravity[2] = acc_m_s2[2] * inv;
    est.initialized = true;
}

void est_update(Estimator& est, const float acc_m_s2[3], const float gyro_rad_s[3], float dt_s) {
    if (!(dt_s > 0.0f)) return; // dt <= 0 (or NaN): no-op
    if (!est.initialized) {
        est_init(est, acc_m_s2);
        return;
    }

    float g[3] = {est.gravity[0], est.gravity[1], est.gravity[2]};

    // Predict: rotate g by rotation vector v = -gyro*dt (Rodrigues). Body-frame
    // gyro omega gives dg/dt = -omega x g, i.e. g_new = Exp(-omega*dt) @ g_old.
    const float v[3] = {-gyro_rad_s[0] * dt_s, -gyro_rad_s[1] * dt_s, -gyro_rad_s[2] * dt_s};
    const float angle = vec_norm(v);
    if (angle > kEps) {
        const float inv = 1.0f / angle;
        const float k[3] = {v[0] * inv, v[1] * inv, v[2] * inv};
        const float c = std::cos(angle), s = std::sin(angle);
        const float cross[3] = {
            k[1] * g[2] - k[2] * g[1],
            k[2] * g[0] - k[0] * g[2],
            k[0] * g[1] - k[1] * g[0],
        };
        const float dot = k[0] * g[0] + k[1] * g[1] + k[2] * g[2];
        for (int i = 0; i < 3; ++i)
            g[i] = g[i] * c + cross[i] * s + k[i] * dot * (1.0f - c);
    }

    // Correct toward the accelerometer direction (sim convention: negated).
    const float an = vec_norm(acc_m_s2);
    if (an > kEps) {
        float gain = 1.0f - std::exp(-dt_s / kEstTauS);
        if (gain < 0.0f) gain = 0.0f;
        if (gain > 1.0f) gain = 1.0f;
        const float inv = -1.0f / an;
        for (int i = 0; i < 3; ++i) {
            const float m = acc_m_s2[i] * inv;
            g[i] += gain * (m - g[i]);
        }
    }

    const float n = vec_norm(g);
    if (n > kEps) {
        const float inv = 1.0f / n;
        est.gravity[0] = g[0] * inv;
        est.gravity[1] = g[1] * inv;
        est.gravity[2] = g[2] * inv;
    }
    // Degenerate norm: keep the previous estimate untouched.
}

} // namespace bny
