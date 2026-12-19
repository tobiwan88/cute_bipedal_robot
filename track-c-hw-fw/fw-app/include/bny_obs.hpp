#pragma once
// 45-dim base observation assembly, pure function (no heap, no state).
// Layout mirrors track-b-sim/bunny_env.py _obs (lines 616-633) and the index
// constants in bny_config.hpp: 0..2 gravity, 3..5 gyro, 6..8 vel cmd,
// 9..18 q-q0, 19..28 qd, 29..38 last_act, 39/40 gait sin/cos, 41 cmd_dh,
// 42 cmd_bounce, 43..44 spare zeros.
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include <array>
#include <span>

namespace bny {

inline constexpr int kObsGravity = 0;
inline constexpr int kObsGyro = 3;
inline constexpr int kObsGaitSin = 39;
inline constexpr int kObsGaitCos = 40;
inline constexpr int kObsCmdBounce = 42;
inline constexpr int kObsSpare = 43;

struct ObsInputs {
    Vec3 gravity{};                          // estimator output, sim convention (level: (0, 0, -1))
    Vec3 gyro{};                             // body gyro rad/s (vx, vy, wz frames as measured)
    Vec3 vel_cmd{};                          // m/s, m/s, rad/s
    std::array<float, cfg::kAct> q{};        // measured joint positions (rad)
    std::array<float, cfg::kAct> q0{};       // neutral joint positions (rad)
    std::array<float, cfg::kAct> qd{};       // joint velocities (rad/s)
    std::array<float, cfg::kAct> last_act{}; // previous filtered action (-1..1)
    float gait_phase = 0.0f;                 // rad; sim env.phase, sin/cos written to 39/40
    float cmd_dh = 0.0f;
    float cmd_bounce = 0.0f;
};

// Writes all 45 entries; q-q0 is computed here, spares 43/44 are zero.
void assemble_obs(const ObsInputs& in, std::span<float, cfg::kObsBase> obs45);

} // namespace bny
