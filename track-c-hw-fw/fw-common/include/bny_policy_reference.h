#ifndef BNY_POLICY_REFERENCE_H
#define BNY_POLICY_REFERENCE_H
/* Float-accumulate INT8 policy: the host test and benchmark reference for the PIE path. Not part of the firmware. */
#include "bny_policy.h"

#ifdef __cplusplus
extern "C" {
#endif

/* Hidden layers ELU(alpha=1), output layer tanh. Returns false on invalid dims. */
bool bny_policy_eval_i8(const bny_policy_i8_t* net, const float* obs, float* out_act);

/* One control step: stack push -> INT8 eval -> bny_action_to_target. */
bool bny_policy_step_i8(const bny_policy_i8_t* net,
                        bny_ctrl_state_t* ctrl,
                        const float* raw_obs,
                        const float q0[BNY_ACT_DIM],
                        float out_q_target[BNY_ACT_DIM]);

#ifdef __cplusplus
}
#endif
#endif
