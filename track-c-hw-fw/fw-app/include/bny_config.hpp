#pragma once
// Observation layout (matches track-b-sim/bunny_env.py _obs, segments tile 0..44) and typed views of the
// generated constants in bny_config_gen.hpp.
#include "bny_config_gen.hpp"
#include "bny_policy.h"
#include "bny_units.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace bny::cfg {

inline constexpr int kBaseObservationCount = 45;
inline constexpr int kActionCount = 10;
inline constexpr int kDefaultHistoryLength = 3;

inline constexpr Metres kSquatHeightOffset{-0.035f}; // sim range -0.052..0.0, tune on bench

inline constexpr int kObservationVelocityCommandIndex = 6;      // m/s, m/s, rad/s
inline constexpr int kObservationJointPositionIndex = 9;        // q - q0, 10 joints
inline constexpr int kObservationJointVelocityIndex = 19;       // qd
inline constexpr int kObservationLastActionIndex = 29;          // previous filtered action
inline constexpr int kObservationCommandHeightOffsetIndex = 41; // cmd_dh; bounce 42, spare 43/44 follow

static_assert(kObservationJointPositionIndex == kObservationVelocityCommandIndex + 3);
static_assert(kObservationJointVelocityIndex == kObservationJointPositionIndex + kActionCount);
static_assert(kObservationLastActionIndex == kObservationJointVelocityIndex + kActionCount);
static_assert(kObservationCommandHeightOffsetIndex == kObservationLastActionIndex + kActionCount + 2); // gait sin/cos
static_assert(kObservationCommandHeightOffsetIndex + 4 == kBaseObservationCount);
static_assert(kBaseObservationCount == (int)BNY_OBS_BASE_DIM);
static_assert(kActionCount == (int)BNY_ACT_DIM);
static_assert(kDefaultHistoryLength <= (int)BNY_MAX_HISTORY);

} // namespace bny::cfg

namespace bny {

// One angle per policy action, in action order (left leg, then right leg).
using JointAngles = std::array<Radians, cfg::kActionCount>;

namespace cfg {

consteval JointAngles make_neutral_pose() {
    JointAngles pose{};
    for (std::size_t i = 0; i < pose.size(); ++i)
        pose[i] = Radians{kNeutralPoseRad[i]};
    return pose;
}
inline constexpr JointAngles kNeutralPose = make_neutral_pose();

consteval bny_action_map_t make_action_map() {
    bny_action_map_t map{};
    for (std::size_t i = 0; i < kActionCount; ++i)
        map.scale[i] = kActionScaleRad[i];
    map.filter_new = kActionFilterNew;
    return map;
}
inline constexpr bny_action_map_t kActionMap = make_action_map();

} // namespace cfg
} // namespace bny
