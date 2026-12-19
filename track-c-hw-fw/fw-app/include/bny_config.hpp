#pragma once
// Hand tables mirroring track-b-sim/bunny_env.py + track-b-sim/README (obs layout).
// Rates/limits/watchdog come from bny_config_gen.hpp (generated from config/*.json).
#include "bny_config_gen.hpp"
#include "bny_policy.h"
#include <array>
#include <cstdint>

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
inline constexpr float kSquatDh = -0.035f; // squat offset (m); sim range -0.052..0.0, tune on bench

// ACTION_SCALE rad: consteval copy of the canonical BNY_ACTION_SCALE table
// (bny_policy.h, single source; now structurally == BNY_ACTION_SCALE, test_app.cpp keeps the assert).
consteval std::array<float, kAct> make_action_scale() {
    std::array<float, kAct> a{};
    for (int i = 0; i < kAct; ++i)
        a[(size_t)i] = ::BNY_ACTION_SCALE[i];
    return a;
}
inline constexpr std::array<float, kAct> kActionScale = make_action_scale();

// Obs layout chain (bunny_env.py _obs): segment starts tile 0..44 exactly.
static_assert(kObsVelCmd == 6);              // gravity 0..2, gyro 3..5 precede
static_assert(kObsQ == kObsVelCmd + 3);      // vel cmd 6..8, q-q0 9..18
static_assert(kObsQd == kObsQ + kAct);       // qd 19..28
static_assert(kObsLastAct == kObsQd + kAct); // last_act 29..38
static_assert(kObsLastAct + kAct == 39);     // gait sin/cos 39/40 follow
static_assert(kObsCmdDh == 41);              // cmd_dh; bounce 42, spare 43/44 follow
static_assert(kObsCmdDh + 4 == kObsBase);    // 41 dh, 42 bounce, 43..44 spare -> end 45
static_assert(kObsBase == 45);
static_assert(kObsBase == (int)BNY_OBS_BASE_DIM);
static_assert(kAct == (int)BNY_ACT_DIM);
static_assert(kActionScale.size() == BNY_ACT_DIM);
static_assert(kHistoryDefault * kObsBase == 135); // default stacked obs 45 x 3
static_assert(kHistoryDefault <= (int)BNY_MAX_HISTORY);

} // namespace bny::cfg
