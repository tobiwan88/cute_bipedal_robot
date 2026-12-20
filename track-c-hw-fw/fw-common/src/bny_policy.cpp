#include "bny_policy.h"
#include "policy_shape.hpp"
#include <math.h>
#include <string.h>

static inline float act_fn(float y, bool is_last) {
    if (is_last) {
        return tanhf(y);
    }
    return (y >= 0.0f) ? y : expm1f(y);
}

void bny_obs_stack_init(bny_obs_stack_t* st, uint8_t history) {
    if (!st) return;
    if (history == 0u) history = 1u;
    if (history > BNY_MAX_HISTORY) history = BNY_MAX_HISTORY;
    st->history = history;
    st->initialized = false;
    st->obs_dim = (uint16_t)(history * BNY_OBS_BASE_DIM);
    memset(st->buf, 0, sizeof(st->buf));
}

const float* bny_obs_stack_reset(bny_obs_stack_t* st, const float* raw_obs) {
    if (!st || !raw_obs) return NULL;
    st->initialized = true;
    for (uint8_t h = 0; h < st->history; h++) {
        memcpy(st->buf + (size_t)h * BNY_OBS_BASE_DIM, raw_obs, BNY_OBS_BASE_DIM * sizeof(float));
    }
    return st->buf;
}

const float* bny_obs_stack_push(bny_obs_stack_t* st, const float* raw_obs) {
    if (!st || !raw_obs) return NULL;
    if (!st->initialized) return bny_obs_stack_reset(st, raw_obs);
    if (st->history > 1u) {
        memmove(st->buf + BNY_OBS_BASE_DIM, st->buf, (size_t)(st->history - 1u) * BNY_OBS_BASE_DIM * sizeof(float));
    }
    memcpy(st->buf, raw_obs, BNY_OBS_BASE_DIM * sizeof(float));
    return st->buf;
}

void bny_ctrl_init(bny_ctrl_state_t* ctrl, uint8_t history, const bny_action_map_t* action_map, const float* raw_obs) {
    if (!ctrl || !action_map) return;
    bny_obs_stack_init(&ctrl->stack, history);
    memset(ctrl->last_act, 0, sizeof(ctrl->last_act));
    ctrl->action_map = *action_map;
    if (raw_obs) {
        (void)bny_obs_stack_reset(&ctrl->stack, raw_obs);
    }
}

static bool eval_valid_i8(const bny_policy_i8_t* net, const float* obs, float* out_act) {
    float buf_a[BNY_MAX_WIDTH];
    float buf_b[BNY_MAX_WIDTH];
    memcpy(buf_a, obs, net->obs_dim * sizeof(float));
    if (net->in_scale) {
        for (uint16_t i = 0; i < net->obs_dim; i++) {
            buf_a[i] *= net->in_scale[i];
        }
    }
    const float* x_in = buf_a;
    float* x_out = buf_b;

    for (uint8_t li = 0; li < net->num_layers; li++) {
        const bny_layer_i8_t* L = &net->layers[li];
        const uint16_t stride = L->stride ? L->stride : L->in_dim;
        bool is_last = (li + 1u == net->num_layers);
        for (uint16_t r = 0; r < L->out_dim; r++) {
            const int8_t* wr = L->w + (size_t)r * stride;
            float acc = 0.0f;
            for (uint16_t c = 0; c < L->in_dim; c++) {
                acc += x_in[c] * (float)wr[c];
            }
            float y = acc * L->scale[r] + L->bias[r];
            if (!isfinite(y)) return false;
            x_out[r] = act_fn(y, is_last);
        }
        x_in = x_out;
        x_out = (x_out == buf_a) ? buf_b : buf_a;
    }
    memcpy(out_act, x_in, net->act_dim * sizeof(float));
    return true;
}

bool bny_policy_eval_i8(const bny_policy_i8_t* net, const float* obs, float* out_act) {
    if (!net || !obs || !out_act || !bny::detail::valid_shape(*net)) return false;
    return eval_valid_i8(net, obs, out_act);
}

bool bny_action_to_target(bny_ctrl_state_t* ctrl,
                          const float act_raw[BNY_ACT_DIM],
                          const float q0[BNY_ACT_DIM],
                          float out_q_target[BNY_ACT_DIM]) {
    float next[BNY_ACT_DIM], targets[BNY_ACT_DIM];
    const float keep = 1.0f - ctrl->action_map.filter_new;
    for (uint8_t j = 0; j < BNY_ACT_DIM; j++) {
        float a = act_raw[j];
        if (!isfinite(a)) return false;
        if (a > 1.0f) a = 1.0f;
        if (a < -1.0f) a = -1.0f;
        const float filtered = ctrl->action_map.filter_new * a + keep * ctrl->last_act[j];
        next[j] = filtered;
        targets[j] = q0[j] + ctrl->action_map.scale[j] * filtered;
        if (!isfinite(filtered) || !isfinite(targets[j])) return false;
    }
    memcpy(ctrl->last_act, next, sizeof(next));
    memcpy(out_q_target, targets, sizeof(targets));
    return true;
}

bool bny_policy_step_i8(const bny_policy_i8_t* net,
                        bny_ctrl_state_t* ctrl,
                        const float* raw_obs,
                        const float q0[BNY_ACT_DIM],
                        float out_q_target[BNY_ACT_DIM]) {
    if (!net || !ctrl || !raw_obs || !q0 || !out_q_target) return false;
    if (net->act_dim != BNY_ACT_DIM || net->obs_dim != ctrl->stack.obs_dim || !bny::detail::valid_shape(*net))
        return false;
    const float* obs = bny_obs_stack_push(&ctrl->stack, raw_obs);
    float act_raw[BNY_ACT_DIM];
    if (eval_valid_i8(net, obs, act_raw) && bny_action_to_target(ctrl, act_raw, q0, out_q_target)) return true;
    bny_ctrl_init(ctrl, ctrl->stack.history, &ctrl->action_map, nullptr);
    return false;
}
