#pragma once
// Trained policy from track-b-sim/runs/bunny/bny_policy_weights.h; both accessors return nullptr when that
// generated header did not exist at configure time (the robot then holds the neutral pose).
#include "bny_policy.h"

namespace bnyfw {

[[nodiscard]] const bny_policy_i8_t* bny_weights_i8();
[[nodiscard]] const float* bny_weights_q0(); // neutral pose [BNY_ACT_DIM], rad

} // namespace bnyfw
