#pragma once
// Trained policy from track-b-sim/runs/bunny/bny_policy_weights.hpp; null/empty when that generated header did not
// exist at configure time (the robot then holds the neutral pose).
#include "bny_policy.hpp"
#include <optional>

namespace bnyfw {

[[nodiscard]] std::optional<bny::PolicyNetwork> policy_network();
[[nodiscard]] std::optional<bny::PolicyJointRadians> neutral_pose_radians();

} // namespace bnyfw
