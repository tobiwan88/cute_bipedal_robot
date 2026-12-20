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
inline constexpr int kStackedObservationCount = kBaseObservationCount * kDefaultHistoryLength;

inline constexpr int kObservationGravityDirectionIndex = 0;
inline constexpr int kObservationAngularVelocityIndex = kObservationGravityDirectionIndex + 3;
inline constexpr int kObservationVelocityCommandIndex = kObservationAngularVelocityIndex + 3;
inline constexpr int kObservationJointPositionIndex = kObservationVelocityCommandIndex + 3;
inline constexpr int kObservationJointVelocityIndex = kObservationJointPositionIndex + kActionCount;
inline constexpr int kObservationLastActionIndex = kObservationJointVelocityIndex + kActionCount;
inline constexpr int kObservationGaitPhaseSineIndex = kObservationLastActionIndex + kActionCount;
inline constexpr int kObservationGaitPhaseCosineIndex = kObservationGaitPhaseSineIndex + 1;
inline constexpr int kObservationCommandHeightOffsetIndex = kObservationGaitPhaseCosineIndex + 1;
inline constexpr int kObservationCommandBounceIndex = kObservationCommandHeightOffsetIndex + 1;
inline constexpr int kObservationSpareIndex = kObservationCommandBounceIndex + 1;

static_assert(kObservationSpareIndex + 2 == kBaseObservationCount);
static_assert(kBaseObservationCount == (int)BNY_OBS_BASE_DIM);
static_assert(kActionCount == (int)BNY_ACT_DIM);
static_assert(kDefaultHistoryLength > 0 && kDefaultHistoryLength <= (int)BNY_MAX_HISTORY);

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

constexpr bool within_joint_limits(const JointAngles& pose) {
    for (std::size_t i = 0; i < pose.size(); ++i) {
        const auto& limits = kJointLimitRad[i];
        if (!(limits[0] <= pose[i].value && pose[i].value <= limits[1])) return false;
    }
    return true;
}
static_assert(within_joint_limits(kNeutralPose));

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
