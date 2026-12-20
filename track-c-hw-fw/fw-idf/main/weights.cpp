#include "weights.hpp"

#ifdef BNY_HAS_WEIGHTS
#include "bny_policy_weights.hpp"
#endif

namespace bnyfw {

std::optional<bny::PolicyNetwork> policy_network() {
#ifdef BNY_HAS_WEIGHTS
    return bny::weights::kNetwork;
#else
    return std::nullopt;
#endif
}

std::optional<bny::PolicyJointRadians> neutral_pose_radians() {
#ifdef BNY_HAS_WEIGHTS
    return std::to_array(bny::weights::kQ0Rad);
#else
    return std::nullopt;
#endif
}

} // namespace bnyfw
