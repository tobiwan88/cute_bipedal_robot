#include "bny_policy_reference.h"
#include "policy_shape.hpp"
#include <math.h>
#include <string.h>

static inline float act_fn(float y, bool is_last) {
    if (is_last) {
        return tanhf(y);
    }
    return (y >= 0.0f) ? y : expm1f(y);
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
