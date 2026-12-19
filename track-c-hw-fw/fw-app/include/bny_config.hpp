#pragma once
// Observation layout and dimension constants; rates/limits/watchdog come from
// the generated bny_config_gen.hpp (config/*.json). Layout matches
// track-b-sim/bunny_env.py _obs: segments tile 0..44 exactly (asserted below).
#include "bny_config_gen.hpp"
#include "bny_policy.h"
#include <array>
#include <cstdint>

namespace bny::cfg {

inline constexpr int kBaseObservationCount = 45;
inline constexpr int kActionCount = 10;
inline constexpr int kDefaultHistoryLength = 3;

// Squat height offset (m); sim range -0.052..0.0, tune on bench.
inline constexpr float kSquatHeightOffset = -0.035f;

inline constexpr int kObservationVelocityCommandIndex = 6;      // m/s, m/s, rad/s
inline constexpr int kObservationJointPositionIndex = 9;        // q - q0, 10 joints
inline constexpr int kObservationJointVelocityIndex = 19;       // qd
inline constexpr int kObservationLastActionIndex = 29;          // previous filtered action
inline constexpr int kObservationCommandHeightOffsetIndex = 41; // cmd_dh; bounce 42, spare 43/44 follow

// Canonical action scale (rad) from bny_policy.h, the single C/C++ source.
consteval std::array<float, kActionCount> make_action_scale() {
    std::array<float, kActionCount> scale{};
    for (int i = 0; i < kActionCount; ++i)
        scale[(size_t)i] = ::BNY_ACTION_SCALE[i];
    return scale;
}
inline constexpr std::array<float, kActionCount> kActionScale = make_action_scale();

static_assert(kObservationVelocityCommandIndex == 6); // gravity 0..2, gyro 3..5 precede
static_assert(kObservationJointPositionIndex == kObservationVelocityCommandIndex + 3);
static_assert(kObservationJointVelocityIndex == kObservationJointPositionIndex + kActionCount);
static_assert(kObservationLastActionIndex == kObservationJointVelocityIndex + kActionCount);
static_assert(kObservationLastActionIndex + kActionCount == 39); // gait sin/cos 39/40 follow
static_assert(kObservationCommandHeightOffsetIndex == 41);
static_assert(kObservationCommandHeightOffsetIndex + 4 == kBaseObservationCount);
static_assert(kBaseObservationCount == (int)BNY_OBS_BASE_DIM);
static_assert(kActionCount == (int)BNY_ACT_DIM);
static_assert(kActionScale.size() == BNY_ACT_DIM);
static_assert(kDefaultHistoryLength * kBaseObservationCount == 135);
static_assert(kDefaultHistoryLength <= (int)BNY_MAX_HISTORY);

} // namespace bny::cfg
