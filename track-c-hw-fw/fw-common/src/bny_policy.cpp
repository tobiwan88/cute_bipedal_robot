#include "bny_policy.h"
#include <math.h>
#include <string.h>

/* BNY_ACTION_SCALE is defined in bny_policy.h (single source, R4). */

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
    st->obs_dim = (uint16_t)(history * BNY_OBS_BASE_DIM);
    memset(st->buf, 0, sizeof(st->buf));
}

const float* bny_obs_stack_reset(bny_obs_stack_t* st, const float* raw_obs) {
    if (!st || !raw_obs) return NULL;
    for (uint8_t h = 0; h < st->history; h++) {
        memcpy(st->buf + (size_t)h * BNY_OBS_BASE_DIM, raw_obs, BNY_OBS_BASE_DIM * sizeof(float));
    }
    return st->buf;
}

const float* bny_obs_stack_push(bny_obs_stack_t* st, const float* raw_obs) {
    if (!st || !raw_obs) return NULL;
    if (st->history > 1u) {
        memmove(st->buf + BNY_OBS_BASE_DIM, st->buf, (size_t)(st->history - 1u) * BNY_OBS_BASE_DIM * sizeof(float));
    }
    memcpy(st->buf, raw_obs, BNY_OBS_BASE_DIM * sizeof(float));
    return st->buf;
}

void bny_ctrl_init(bny_ctrl_state_t* ctrl, uint8_t history, const float* raw_obs) {
    if (!ctrl) return;
    bny_obs_stack_init(&ctrl->stack, history);
    memset(ctrl->last_act, 0, sizeof(ctrl->last_act));
    if (raw_obs) {
        (void)bny_obs_stack_reset(&ctrl->stack, raw_obs);
    }
}

bool bny_policy_eval_f32(const bny_policy_f32_t* net, const float* obs, float* out_act) {
    if (!net || !obs || !out_act || net->num_layers == 0u || net->num_layers > BNY_MAX_LAYERS) {
        return false;
    }
    if (net->obs_dim > BNY_MAX_WIDTH || net->act_dim > BNY_ACT_DIM) {
        return false;
    }
    if (net->layers[net->num_layers - 1u].out_dim != net->act_dim) {
        return false;
    }
    float buf_a[BNY_MAX_WIDTH];
    float buf_b[BNY_MAX_WIDTH];
    memcpy(buf_a, obs, net->obs_dim * sizeof(float));
    const float* x_in = buf_a;
    float* x_out = buf_b;

    uint16_t expect_in = net->obs_dim; /* validate layer chaining: never read past the initialized prefix */
    for (uint8_t li = 0; li < net->num_layers; li++) {
        const bny_layer_f32_t* L = &net->layers[li];
        if (!L->w || !L->bias || L->in_dim != expect_in || L->out_dim > BNY_MAX_WIDTH) {
            return false;
        }
        expect_in = L->out_dim;
        bool is_last = (li + 1u == net->num_layers);
        for (uint16_t r = 0; r < L->out_dim; r++) {
            const float* wr = L->w + (size_t)r * L->in_dim;
            float acc = L->bias[r];
            for (uint16_t c = 0; c < L->in_dim; c++) {
                acc += x_in[c] * wr[c];
            }
            x_out[r] = act_fn(acc, is_last);
        }
        x_in = x_out;
        x_out = (x_out == buf_a) ? buf_b : buf_a;
    }
    memcpy(out_act, x_in, net->act_dim * sizeof(float));
    return true;
}

bool bny_policy_eval_i8(const bny_policy_i8_t* net, const float* obs, float* out_act) {
    if (!net || !obs || !out_act || net->num_layers == 0u || net->num_layers > BNY_MAX_LAYERS) {
        return false;
    }
    if (net->obs_dim > BNY_MAX_WIDTH || net->act_dim > BNY_ACT_DIM) {
        return false;
    }
    if (net->layers[net->num_layers - 1u].out_dim != net->act_dim) {
        return false;
    }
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

    uint16_t expect_in = net->obs_dim; /* validate layer chaining: never read past the initialized prefix */
    for (uint8_t li = 0; li < net->num_layers; li++) {
        const bny_layer_i8_t* L = &net->layers[li];
        const uint16_t stride = L->stride ? L->stride : L->in_dim;
        if (!L->w || !L->scale || !L->bias || L->in_dim != expect_in || L->out_dim > BNY_MAX_WIDTH ||
            stride < L->in_dim || stride > BNY_MAX_WIDTH) {
            return false;
        }
        expect_in = L->out_dim;
        bool is_last = (li + 1u == net->num_layers);
        for (uint16_t r = 0; r < L->out_dim; r++) {
            const int8_t* wr = L->w + (size_t)r * stride;
            float acc = 0.0f;
            for (uint16_t c = 0; c < L->in_dim; c++) {
                acc += x_in[c] * (float)wr[c];
            }
            float y = acc * L->scale[r] + L->bias[r];
            x_out[r] = act_fn(y, is_last);
        }
        x_in = x_out;
        x_out = (x_out == buf_a) ? buf_b : buf_a;
    }
    memcpy(out_act, x_in, net->act_dim * sizeof(float));
    return true;
}

bool bny_policy_step_i8(const bny_policy_i8_t* net,
                        bny_ctrl_state_t* ctrl,
                        const float* raw_obs,
                        const float q0[BNY_ACT_DIM],
                        float out_q_target[BNY_ACT_DIM]) {
    if (!net || !ctrl || !raw_obs || !q0 || !out_q_target) return false;
    const float* obs = bny_obs_stack_push(&ctrl->stack, raw_obs);
    float act_raw[BNY_ACT_DIM];
    if (!bny_policy_eval_i8(net, obs, act_raw)) return false;
    for (uint8_t j = 0; j < BNY_ACT_DIM; j++) {
        float a = act_raw[j];
        if (a > 1.0f) a = 1.0f;
        if (a < -1.0f) a = -1.0f;
        float filt = 0.75f * a + 0.25f * ctrl->last_act[j];
        ctrl->last_act[j] = filt;
        out_q_target[j] = q0[j] + BNY_ACTION_SCALE[j] * filt;
    }
    return true;
}
