#pragma once
#include "bny_policy_pie.h"
#include <array>
#include <optional>

namespace bny {

using PolicyObservation = std::array<float, BNY_OBS_BASE_DIM>;
using PolicyJointRadians = std::array<float, BNY_ACT_DIM>;

// A numerical fault resets history and the action filter. Invalid dimensions leave state untouched.
[[nodiscard]] inline std::optional<PolicyJointRadians> policy_step(const bny_policy_i8_t& net,
                                                                   bny_policy_pie_ctx_t& pie,
                                                                   bny_ctrl_state_t& state,
                                                                   const PolicyObservation& observation,
                                                                   const PolicyJointRadians& neutral) {
    PolicyJointRadians target;
    if (!bny_policy_step_pie(&net, &pie, &state, observation.data(), neutral.data(), target.data()))
        return std::nullopt;
    return target;
}

} // namespace bny
