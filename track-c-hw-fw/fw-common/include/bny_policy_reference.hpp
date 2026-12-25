#pragma once
// Float-accumulate INT8 policy: the host test and benchmark reference for the PIE evaluator. Not part of the firmware.
#include "bny_policy.hpp"

namespace bny {

// Hidden layers ELU(alpha=1), output layer tanh. False on invalid dimensions or a non-finite activation.
[[nodiscard]] bool
evaluate_reference(const PolicyNetwork& net, std::span<const float> observation, std::span<float> action);

[[nodiscard]] inline std::optional<PolicyJointRadians> reference_step(const PolicyNetwork& net,
                                                                      PolicyState& state,
                                                                      const PolicyObservation& raw_observation,
                                                                      const PolicyJointRadians& q0) {
    return policy_step(net, state, raw_observation, q0, evaluate_reference);
}

} // namespace bny
