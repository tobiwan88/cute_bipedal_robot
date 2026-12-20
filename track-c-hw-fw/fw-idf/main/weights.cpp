#include "weights.hpp"

#ifdef BNY_HAS_WEIGHTS
#include "bny_policy_weights.hpp"
#endif

namespace bnyfw {

const bny::PolicyNetwork* policy_network() {
#ifdef BNY_HAS_WEIGHTS
    return &bny::weights::kNetwork;
#else
    return nullptr;
#endif
}

const bny::PolicyJointRadians* neutral_pose_radians() {
#ifdef BNY_HAS_WEIGHTS
    static constexpr bny::PolicyJointRadians q0 = std::to_array(bny::weights::kQ0Rad);
    return &q0;
#else
    return nullptr;
#endif
}

} // namespace bnyfw
