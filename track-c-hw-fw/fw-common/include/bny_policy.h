/* INT8 MLP policy runner and closed-loop step, zero-malloc, no dependencies beyond libm. */
#ifndef BNY_POLICY_H
#define BNY_POLICY_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define BNY_OBS_BASE_DIM 45u
#define BNY_ACT_DIM 10u
#define BNY_MAX_HISTORY 4u
#define BNY_MAX_OBS_DIM (BNY_OBS_BASE_DIM * BNY_MAX_HISTORY)
#define BNY_MAX_LAYERS 4u
#define BNY_MAX_WIDTH 180u
#define BNY_MAX_STRIDE ((BNY_MAX_WIDTH + 15u) / 16u * 16u)

_Static_assert(BNY_MAX_WIDTH == BNY_MAX_OBS_DIM, "scratch width covers the max stacked observation");

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint16_t in_dim;
    uint16_t out_dim;
    const int8_t* w;    /* row-major symmetric INT8 [out_dim, stride] (zero-padded columns) */
    const float* scale; /* per-output-row dequant scale [out_dim] */
    const float* bias;  /* [out_dim] */
    uint16_t stride;    /* row pitch in w; 0 = in_dim. The exporter pads to 16 so PIE rows stay 16 B aligned. */
} bny_layer_i8_t;

typedef struct {
    uint8_t num_layers;
    uint16_t obs_dim;
    uint16_t act_dim;
    const float* in_scale; /* optional [obs_dim] column pre-scale (obs_rms invariance), NULL if none */
    bny_layer_i8_t layers[BNY_MAX_LAYERS];
} bny_policy_i8_t;

/* q_target = q0 + scale * filtered action; filtered = filter_new * a + (1 - filter_new) * last. */
typedef struct {
    float scale[BNY_ACT_DIM]; /* rad per unit action */
    float filter_new;         /* weight of the new action in the EMA */
} bny_action_map_t;

/* Newest-first stacked observation buffer matching bunny_env.ObsStack */
typedef struct {
    uint8_t history;
    bool initialized;
    uint16_t obs_dim;
    float buf[BNY_MAX_OBS_DIM];
} bny_obs_stack_t;

typedef struct {
    bny_obs_stack_t stack;
    float last_act[BNY_ACT_DIM];
    bny_action_map_t action_map;
} bny_ctrl_state_t;

void bny_obs_stack_init(bny_obs_stack_t* st, uint8_t history);
const float* bny_obs_stack_reset(bny_obs_stack_t* st, const float* raw_obs);
const float* bny_obs_stack_push(bny_obs_stack_t* st, const float* raw_obs);

/* With NULL raw_obs, the first push fills the entire history. Last action always starts at zero. */
void bny_ctrl_init(bny_ctrl_state_t* ctrl, uint8_t history, const bny_action_map_t* action_map, const float* raw_obs);

/* Hidden layers ELU(alpha=1), output layer tanh. Returns false on invalid dims. */
bool bny_policy_eval_i8(const bny_policy_i8_t* net, const float* obs, float* out_act);

/* Clamp the raw action to [-1, 1], filter it into ctrl->last_act and map it to joint targets. */
bool bny_action_to_target(bny_ctrl_state_t* ctrl,
                          const float act_raw[BNY_ACT_DIM],
                          const float q0[BNY_ACT_DIM],
                          float out_q_target[BNY_ACT_DIM]);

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
