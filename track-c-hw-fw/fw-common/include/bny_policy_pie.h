/* INT8 policy eval with per-layer activation quantization: each layer input is quantized to per-tensor
 * symmetric INT8, the dot runs in exact INT32 (PIE s8.xacc when BNY_POLICY_HAS_PIE, portable C otherwise),
 * then dequantized in float before ELU/tanh. Same net struct as bny_policy_eval_i8. */
#ifndef BNY_POLICY_PIE_H
#define BNY_POLICY_PIE_H

#include "bny_policy.h"

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    float act[2][BNY_MAX_WIDTH]; /* ping-pong float activations, one row per layer */
    int8_t q[BNY_MAX_WIDTH];     /* quantized input of the current layer */
} bny_policy_pie_ctx_t;

/* Exact INT32 dot of two s8 rows; integer MAC is associative, so the PIE and portable versions are identical. */
int32_t bny_policy_pie_dot_s8(const int8_t* a, const int8_t* b, uint32_t n);

bool bny_policy_eval_pie(const bny_policy_i8_t* net, bny_policy_pie_ctx_t* ctx, const float* obs, float* out_act);

/* One control step: stack push -> PIE eval -> bny_action_to_target. */
bool bny_policy_step_pie(const bny_policy_i8_t* net,
                         bny_policy_pie_ctx_t* ctx,
                         bny_ctrl_state_t* ctrl,
                         const float* raw_obs,
                         const float q0[BNY_ACT_DIM],
                         float out_q_target[BNY_ACT_DIM]);

#ifdef __cplusplus
}
#endif
#endif
