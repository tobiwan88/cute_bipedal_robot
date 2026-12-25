#pragma once
// Observation layout (matches track-b-sim/bunny_env.py _obs, segments tile 0..44) and typed views of the
// generated constants in bny_config_gen.hpp.
#include "bny_config_gen.hpp"
#include "bny_policy.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstddef>
#include <cstdint>

namespace bny::cfg {

inline constexpr std::size_t kBaseObservationCount = kPolicyObservationCount;
inline constexpr std::size_t kActionCount = kPolicyActionCount;
inline constexpr std::size_t kStackedObservationCount = kBaseObservationCount * kDefaultHistoryLength;

inline constexpr std::size_t kObservationGravityDirectionIndex = 0;
inline constexpr std::size_t kObservationAngularVelocityIndex = kObservationGravityDirectionIndex + 3;
inline constexpr std::size_t kObservationVelocityCommandIndex = kObservationAngularVelocityIndex + 3;
inline constexpr std::size_t kObservationJointPositionIndex = kObservationVelocityCommandIndex + 3;
inline constexpr std::size_t kObservationJointVelocityIndex = kObservationJointPositionIndex + kActionCount;
inline constexpr std::size_t kObservationLastActionIndex = kObservationJointVelocityIndex + kActionCount;
inline constexpr std::size_t kObservationGaitPhaseSineIndex = kObservationLastActionIndex + kActionCount;
inline constexpr std::size_t kObservationGaitPhaseCosineIndex = kObservationGaitPhaseSineIndex + 1;
inline constexpr std::size_t kObservationCommandHeightOffsetIndex = kObservationGaitPhaseCosineIndex + 1;
inline constexpr std::size_t kObservationCommandBounceIndex = kObservationCommandHeightOffsetIndex + 1;
inline constexpr std::size_t kObservationSpareIndex = kObservationCommandBounceIndex + 1;

static_assert(kObservationSpareIndex + 2 == kBaseObservationCount);
static_assert(kDefaultHistoryLength > 0 && kDefaultHistoryLength <= kMaxHistory);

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

consteval ActionMap make_action_map() {
    ActionMap map{};
    for (std::size_t i = 0; i < kActionCount; ++i)
        map.scale[i] = kActionScaleRad[i];
    map.filter_new = kActionFilterNew;
    return map;
}
inline constexpr ActionMap kActionMap = make_action_map();

} // namespace cfg
} // namespace bny
