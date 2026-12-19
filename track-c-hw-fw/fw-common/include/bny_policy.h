/* bny_policy: Zero-malloc C11 policy runner for ESP32-S31 (FP32 and per-row INT8 MLP).
 * Designed for dual-core 320 MHz RISC-V HP core (runtime-confirmed on S31 rev v0.0, cpu_start log; 512 KB HP SRAM, SP FPU, 128-bit SIMD):
 * ~44 KB INT8 weights + 1.5 KB stack/scratch stay in internal HP SRAM with deterministic latency. */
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

/* Dimension chain (hand-owned constants only; the real 135-128-128-64-10 layer
 * dims live in the generated weights header and keep runtime validation). */
_Static_assert(BNY_MAX_OBS_DIM == 45u * 4u, "max stacked obs = base 45 x history 4 = 180");
_Static_assert(BNY_MAX_WIDTH == BNY_MAX_OBS_DIM, "scratch width covers max stacked obs (180)");

/* Canonical action scale (rad), matching track-b-sim/bunny_env.py: single source for the
 * C11 static const table and the C++ inline constexpr table (usable in constant
 * expressions, e.g. cfg::kActionScale). The attribute silences -Wunused-const-variable
 * in C11 TUs that include this header without using the table. */
#define BNY_ACTION_SCALE_VALUES 0.25f, 0.25f, 0.72f, 1.12f, 0.62f, 0.25f, 0.25f, 0.72f, 1.12f, 0.62f
#ifdef __cplusplus
inline constexpr float BNY_ACTION_SCALE[BNY_ACT_DIM] = {BNY_ACTION_SCALE_VALUES};
#else
static const float BNY_ACTION_SCALE[BNY_ACT_DIM] __attribute__((unused)) = {BNY_ACTION_SCALE_VALUES};
#endif
#undef BNY_ACTION_SCALE_VALUES
_Static_assert(sizeof(BNY_ACTION_SCALE) / sizeof(BNY_ACTION_SCALE[0]) == BNY_ACT_DIM, "action scale size");

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    uint16_t in_dim;
    uint16_t out_dim;
    const float* w;    /* row-major [out_dim, in_dim] */
    const float* bias; /* [out_dim] */
} bny_layer_f32_t;

typedef struct {
    uint16_t in_dim;
    uint16_t out_dim;
    const int8_t* w;    /* row-major symmetric INT8 [out_dim, stride] (zero-padded columns) */
    const float* scale; /* per-output-row dequant scale [out_dim] */
    const float* bias;  /* [out_dim] */
    uint16_t stride;    /* row pitch in w; 0 = in_dim (unpadded). Exporter pads to 16 so
                           PIE rows stay 16 B-aligned (n=135 unpadded cost 185 vs 66 cycles padded). */
} bny_layer_i8_t;

typedef struct {
    uint8_t num_layers;
    uint16_t obs_dim;
    uint16_t act_dim;
    bny_layer_f32_t layers[BNY_MAX_LAYERS];
} bny_policy_f32_t;

typedef struct {
    uint8_t num_layers;
    uint16_t obs_dim;
    uint16_t act_dim;
    const float* in_scale; /* optional [obs_dim] column pre-scale for obs_rms invariance (NULL if none) */
    bny_layer_i8_t layers[BNY_MAX_LAYERS];
} bny_policy_i8_t;

/* Newest-first stacked observation buffer matching bunny_env.ObsStack */
typedef struct {
    uint8_t history;
    uint16_t obs_dim;
    float buf[BNY_MAX_OBS_DIM];
} bny_obs_stack_t;

/* Closed-loop controller state holding the 0.75/0.25 action EMA filter */
typedef struct {
    bny_obs_stack_t stack;
    float last_act[BNY_ACT_DIM];
} bny_ctrl_state_t;

void bny_obs_stack_init(bny_obs_stack_t* st, uint8_t history);
const float* bny_obs_stack_reset(bny_obs_stack_t* st, const float* raw_obs);
const float* bny_obs_stack_push(bny_obs_stack_t* st, const float* raw_obs);

void bny_ctrl_init(bny_ctrl_state_t* ctrl, uint8_t history, const float* raw_obs);

/* Forward pass: hidden layers use ELU(alpha=1), output layer uses Tanh. Returns false on invalid dims. */
bool bny_policy_eval_f32(const bny_policy_f32_t* net, const float* obs, float* out_act);
bool bny_policy_eval_i8(const bny_policy_i8_t* net, const float* obs, float* out_act);

/* Full 50 Hz control step: stack push -> INT8 eval -> 0.75/0.25 EMA -> q0 + ACTION_SCALE * a_filt. */
bool bny_policy_step_i8(const bny_policy_i8_t* net,
                        bny_ctrl_state_t* ctrl,
                        const float* raw_obs,
                        const float q0[BNY_ACT_DIM],
                        float out_q_target[BNY_ACT_DIM]);

#ifdef __cplusplus
}
#endif
#endif
