#include "weights.hpp"

#ifdef BNY_HAS_WEIGHTS
#include "bny_policy_weights.h"
#endif

namespace bnyfw {

const bny_policy_i8_t* bny_weights_i8() {
#ifdef BNY_HAS_WEIGHTS
    return &BNY_POLICY_I8;
#else
    return nullptr;
#endif
}

const float* bny_weights_q0() {
#ifdef BNY_HAS_WEIGHTS
    return BNY_Q0_RAD;
#else
    return nullptr;
#endif
}

} // namespace bnyfw
