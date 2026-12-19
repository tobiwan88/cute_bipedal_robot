#pragma once
// Hand tables mirroring track-b-sim/bunny_env.py + track-b-sim/README (obs layout).
// Rates/limits/watchdog come from bny_config_gen.hpp (generated from config/*.json).
#include <array>
#include <cstdint>
#include "bny_config_gen.hpp"

namespace bny::cfg {

inline constexpr int kObsBase = 45;
inline constexpr int kAct = 10;
inline constexpr int kHistoryDefault = 3;

// Base-obs indices (bunny_env.py): 0..2 gravity, 3..5 gyro, 6..8 vel cmd (m/s, m/s, rad/s),
// 9..18 q-q0, 19..28 qd, 29..38 last_act, 39/40 gait sin/cos, 41 cmd_dh, 42 cmd_bounce, 43..44 spare.
inline constexpr int kObsVelCmd = 6;
inline constexpr int kObsQ = 9;
inline constexpr int kObsQd = 19;
inline constexpr int kObsLastAct = 29;
inline constexpr int kObsCmdDh = 41;
inline constexpr float kSquatDh = -0.035f;  // squat offset (m); sim range -0.052..0.0, tune on bench

// ACTION_SCALE rad, mirror of bunny_env.py:38 ([0.25,0.25,0.72,1.12,0.62] x2). test_app.cpp asserts == BNY_ACTION_SCALE.
inline constexpr std::array<float, kAct> kActionScale = {0.25f, 0.25f, 0.72f, 1.12f, 0.62f,
                                                         0.25f, 0.25f, 0.72f, 1.12f, 0.62f};

}  // namespace bny::cfg
