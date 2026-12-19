#include "bny_estimator.hpp"
#include "bny_obs.hpp"
#include "fixtures_obs.h"
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>

using namespace bny;

static bool close(float a, float b, float eps) {
    return std::fabs(a - b) <= eps;
}

static Acceleration acc3(float x, float y, float z) {
    return Acceleration{std::array<float, 3>{x, y, z}};
}
static AngularVelocity gyro3(float x, float y, float z) {
    return AngularVelocity{std::array<float, 3>{x, y, z}};
}
static float dot3(const std::array<float, 3>& a, const std::array<float, 3>& b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

int main() {
    constexpr float kG = 9.80665f;
    constexpr Seconds kDt{0.001f}; // 1 ms IMU step

    // 1. Level static: accel (0,0,+g) -> sim gravity (0,0,-1), stable under gyro=0 updates.
    {
        Estimator est;
        assert(!est.initialized);
        const Acceleration acc = acc3(0.0f, 0.0f, kG);
        est_init(est, acc);
        assert(est.initialized);
        assert(close(est.gravity_direction[0], 0.0f, 1e-6f) && close(est.gravity_direction[1], 0.0f, 1e-6f));
        assert(close(est.gravity_direction[2], -1.0f, 1e-6f));
        const AngularVelocity gyro{};
        for (int i = 0; i < 1000; ++i)
            est_update(est, acc, gyro, kDt);
        assert(close(est.gravity_direction[0], 0.0f, 1e-5f) && close(est.gravity_direction[1], 0.0f, 1e-5f));
        assert(close(est.gravity_direction[2], -1.0f, 1e-5f));
        assert(close(dot3(est.gravity_direction.value, est.gravity_direction.value), 1.0f, 1e-5f));
    }

    // 2. 90 deg rotation about body +y via gyro steps, accel tracking the true attitude:
    // g_true(theta) = (sin theta, 0, -cos theta), acc = -g * kG. Total angle pi/2 over 1 s.
    {
        Estimator est;
        est_init(est, acc3(0.0f, 0.0f, kG));
        const float omega = 1.57079632679f; // pi/2 rad/s for 1 s -> pi/2 total
        const AngularVelocity gyro = gyro3(0.0f, omega, 0.0f);
        for (int i = 1; i <= 1000; ++i) {
            const float th = omega * static_cast<float>(i) * kDt.value;
            est_update(est, acc3(-kG * std::sin(th), 0.0f, kG * std::cos(th)), gyro, kDt);
        }
        assert(close(est.gravity_direction[0], 1.0f, 1e-3f));
        assert(close(est.gravity_direction[1], 0.0f, 1e-3f));
        assert(close(est.gravity_direction[2], 0.0f, 1e-3f));
    }

    // 3. Convergence from a wrong init via accel correction alone (gyro = 0):
    // start sideways (1,0,0), true attitude level -> (0,0,-1) within 1 s.
    {
        Estimator est;
        est_init(est, acc3(-kG, 0.0f, 0.0f)); // -normalize -> (1,0,0)
        const Acceleration acc = acc3(0.0f, 0.0f, kG);
        const AngularVelocity gyro{};
        for (int i = 0; i < 1000; ++i)
            est_update(est, acc, gyro, kDt);
        const std::array<float, 3> level{0.0f, 0.0f, -1.0f};
        assert(dot3(est.gravity_direction.value, level) > 0.9999f);
    }

    // 4. Guards: zero accel (gyro 0) leaves the estimate unchanged and finite;
    // dt <= 0 is a no-op even with nonzero gyro/accel; first update initializes.
    {
        Estimator est;
        const Acceleration acc = acc3(0.0f, 0.0f, kG);
        est_init(est, acc);
        const std::array<float, 3> before = est.gravity_direction.value;
        const Acceleration zero_acc{};
        const AngularVelocity zero_gyro{};
        const AngularVelocity gyro_spin = gyro3(3.0f, -2.0f, 1.0f);
        for (int i = 0; i < 100; ++i)
            est_update(est, zero_acc, zero_gyro, kDt);
        for (int i = 0; i < 3; ++i) {
            assert(std::isfinite(est.gravity_direction[i]));
            assert(close(est.gravity_direction[i], before[i], 1e-6f));
        }
        est_update(est, acc, gyro_spin, Seconds{0.0f});
        est_update(est, acc, gyro_spin, Seconds{-kDt.value});
        for (int i = 0; i < 3; ++i)
            assert(close(est.gravity_direction[i], before[i], 1e-6f));

        Estimator fresh;
        est_update(fresh, acc3(kG, 0.0f, 0.0f), zero_gyro, kDt);
        assert(fresh.initialized);
        assert(close(fresh.gravity_direction[0], -1.0f, 1e-6f));
        assert(close(fresh.gravity_direction[1], 0.0f, 1e-6f) && close(fresh.gravity_direction[2], 0.0f, 1e-6f));
    }

    // 5. assemble_obs vs sim fixture (fixtures_obs.h), tolerance 1e-5.
    {
        ObsInputs in;
        std::copy(std::begin(kFixtureGravity), std::end(kFixtureGravity), std::begin(in.gravity_direction.value));
        std::copy(std::begin(kFixtureGyro), std::end(kFixtureGyro), std::begin(in.angular_velocity.value));
        std::copy(std::begin(kFixtureVelCmd), std::end(kFixtureVelCmd), std::begin(in.velocity_command));
        for (int i = 0; i < cfg::kActionCount; ++i) {
            in.joint_position[i] = Radians{kFixtureQ[i]};
            in.neutral_joint_position[i] = Radians{kFixtureQ0[i]};
            in.joint_velocity[i] = RadiansPerSecond{kFixtureQd[i]};
            in.last_action[i] = kFixtureLastAct[i];
        }
        in.gait_phase = Radians{kFixtureGaitPhase};
        in.command_height_offset = Metres{kFixtureCmdDh};
        in.command_bounce = kFixtureCmdBounce;
        float obs[cfg::kBaseObservationCount];
        assemble_obs(in, obs);
        for (int i = 0; i < cfg::kBaseObservationCount; ++i)
            assert(close(obs[i], kFixtureExpectedObs[i], 1e-5f));
    }

    // 6. Index spot-checks with distinct synthetic values.
    {
        ObsInputs in;
        in.gravity_direction[0] = 0.11f;
        in.gravity_direction[1] = -0.22f;
        in.gravity_direction[2] = -0.97f;
        in.angular_velocity[0] = 1.0f;
        in.angular_velocity[1] = 2.0f;
        in.angular_velocity[2] = 3.0f;
        in.velocity_command[0] = 0.21f;
        in.velocity_command[1] = -0.05f;
        in.velocity_command[2] = 0.30f;
        for (int i = 0; i < cfg::kActionCount; ++i) {
            in.joint_position[i] = Radians{1.0f + 0.01f * static_cast<float>(i)};
            in.neutral_joint_position[i] = Radians{0.5f};
            in.joint_velocity[i] = RadiansPerSecond{-0.5f - 0.02f * static_cast<float>(i)};
            in.last_action[i] = 0.25f * static_cast<float>(i);
        }
        in.gait_phase = Radians{0.7f};
        in.command_height_offset = Metres{-0.035f};
        in.command_bounce = 0.028f;
        float obs[cfg::kBaseObservationCount] = {};
        assemble_obs(in, obs);
        assert(close(obs[0], 0.11f, 1e-6f) && close(obs[1], -0.22f, 1e-6f));
        assert(close(obs[2], -0.97f, 1e-6f));
        assert(close(obs[3], 1.0f, 1e-6f) && close(obs[4], 2.0f, 1e-6f));
        assert(close(obs[5], 3.0f, 1e-6f));
        // vel cmd at cfg::kObservationVelocityCommandIndex (6..8)
        assert(close(obs[cfg::kObservationVelocityCommandIndex + 0], 0.21f, 1e-6f));
        assert(close(obs[cfg::kObservationVelocityCommandIndex + 1], -0.05f, 1e-6f));
        assert(close(obs[cfg::kObservationVelocityCommandIndex + 2], 0.30f, 1e-6f));
        // q-q0 at 9..18, qd at 19..28, last_act at 29..38
        assert(close(obs[cfg::kObservationJointPositionIndex + 0], 0.5f, 1e-6f));
        assert(close(obs[cfg::kObservationJointPositionIndex + 9], 0.59f, 1e-6f));
        assert(close(obs[cfg::kObservationJointVelocityIndex + 0], -0.5f, 1e-6f));
        assert(close(obs[cfg::kObservationJointVelocityIndex + 9], -0.68f, 1e-6f));
        assert(close(obs[cfg::kObservationLastActionIndex + 0], 0.0f, 1e-6f));
        assert(close(obs[cfg::kObservationLastActionIndex + 9], 2.25f, 1e-6f));
        // gait sin/cos at 39/40, dh at 41, bounce at 42, spares 43/44 zero
        assert(close(obs[kObservationGaitPhaseSineIndex], std::sin(0.7f), 1e-6f));
        assert(close(obs[kObservationGaitPhaseCosineIndex], std::cos(0.7f), 1e-6f));
        assert(obs[kObservationGaitPhaseSineIndex] == obs[39] && obs[kObservationGaitPhaseCosineIndex] == obs[40]);
        assert(close(obs[cfg::kObservationCommandHeightOffsetIndex], -0.035f, 1e-6f));
        assert(obs[cfg::kObservationCommandHeightOffsetIndex] == obs[41]);
        assert(close(obs[kObservationCommandBounceIndex], 0.028f, 1e-6f));
        assert(obs[43] == 0.0f && obs[44] == 0.0f);
    }

    std::printf("test_estimator: all passed\n");
    return 0;
}
