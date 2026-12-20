#pragma once
// Trained policy from track-b-sim/runs/bunny/bny_policy_weights.hpp; null/empty when that generated header did not
// exist at configure time (the robot then holds the neutral pose).
#include "bny_policy.hpp"

namespace bnyfw {

[[nodiscard]] const bny::PolicyNetwork* policy_network();
[[nodiscard]] const bny::PolicyJointRadians* neutral_pose_radians();

} // namespace bnyfw
