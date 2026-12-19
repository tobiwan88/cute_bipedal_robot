/* bny_policy_pie: INT8 policy eval with per-layer activation quantization (R3).
 * Same net struct/weights as bny_policy_eval_i8; only the activation path differs:
 * each layer input is quantized once to per-tensor symmetric INT8 (scale =
 * max|a|/127), the dot runs in exact INT32 (PIE s8.xacc on target, portable C on
 * host), and the result is dequantized in float (dot*(sx*row_scale)+bias) before
 * the float ELU/tanh. Bias and activations stay float at the boundaries.
 * Caller-owned ctx (no heap, no large stack arrays). */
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

/* Exact INT32 dot of two s8 rows; target builds use the PIE asm version when
 * BNY_POLICY_HAS_PIE is set, host builds use the portable loop. Integer MAC is
 * associative, so both give bit-identical results for the same inputs. */
int32_t bny_policy_pie_dot_s8(const int8_t* a, const int8_t* b, uint32_t n);

bool bny_policy_eval_pie(const bny_policy_i8_t* net, bny_policy_pie_ctx_t* ctx, const float* obs, float* out_act);

/* Full 50 Hz control step: stack push -> PIE eval -> 0.75/0.25 EMA -> q0 + ACTION_SCALE * a_filt. */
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
