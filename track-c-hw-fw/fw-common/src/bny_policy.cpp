#include "bny_policy.h"
#include "policy_shape.hpp"
#include <math.h>
#include <string.h>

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
