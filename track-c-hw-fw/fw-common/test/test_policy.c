#include "bny_policy.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static void quantize_row(const float* w_f32, size_t out_dim, size_t in_dim, int8_t* w_i8, float* scale) {
    for (size_t r = 0; r < out_dim; r++) {
        float amax = 0.0f;
        for (size_t c = 0; c < in_dim; c++) {
            float v = fabsf(w_f32[r * in_dim + c]);
            if (v > amax) amax = v;
        }
        float s = (amax > 1e-8f) ? (amax / 127.0f) : 1.0f;
        scale[r] = s;
        for (size_t c = 0; c < in_dim; c++) {
            long q = lroundf(w_f32[r * in_dim + c] / s);
            if (q > 127L) q = 127L;
            if (q < -127L) q = -127L;
            w_i8[r * in_dim + c] = (int8_t)q;
        }
    }
}

int main(void) {
    /* 1. ObsStack newest-first ordering test (history = 3 -> 135 floats) */
    bny_obs_stack_t st;
    bny_obs_stack_init(&st, 3);
    assert(st.history == 3 && st.obs_dim == 135);
    float o0[BNY_OBS_BASE_DIM], o1[BNY_OBS_BASE_DIM], o2[BNY_OBS_BASE_DIM];
    for (size_t i = 0; i < BNY_OBS_BASE_DIM; i++) {
        o0[i] = 1.0f + 0.01f * (float)i;
        o1[i] = 2.0f + 0.01f * (float)i;
        o2[i] = 3.0f + 0.01f * (float)i;
    }
    const float* stacked = bny_obs_stack_reset(&st, o0);
    assert(fabsf(stacked[0] - 1.0f) < 1e-6f && fabsf(stacked[45] - 1.0f) < 1e-6f && fabsf(stacked[90] - 1.0f) < 1e-6f);
    stacked = bny_obs_stack_push(&st, o1);
    assert(fabsf(stacked[0] - 2.0f) < 1e-6f && fabsf(stacked[45] - 1.0f) < 1e-6f && fabsf(stacked[90] - 1.0f) < 1e-6f);
    stacked = bny_obs_stack_push(&st, o2);
    assert(fabsf(stacked[0] - 3.0f) < 1e-6f && fabsf(stacked[45] - 2.0f) < 1e-6f && fabsf(stacked[90] - 1.0f) < 1e-6f);

    /* 2. Synthetic [135, 128, 128, 64, 10] FP32 vs INT8 parity test */
    static float w0[128 * 135], b0[128], w1[128 * 128], b1[128], w2[64 * 128], b2[64], w3[10 * 64], b3[10];
    static int8_t qi0[128 * 135], qi1[128 * 128], qi2[64 * 128], qi3[10 * 64];
    static float sc0[128], sc1[128], sc2[64], sc3[10];
    srand(42);
    for (size_t i = 0; i < 128 * 135; i++)
        w0[i] = 0.08f * (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
    for (size_t i = 0; i < 128 * 128; i++)
        w1[i] = 0.08f * (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
    for (size_t i = 0; i < 64 * 128; i++)
        w2[i] = 0.10f * (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
    for (size_t i = 0; i < 10 * 64; i++)
        w3[i] = 0.12f * (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
    for (size_t i = 0; i < 128; i++) {
        b0[i] = 0.02f * ((float)(i % 5) - 2.0f);
        b1[i] = -0.01f * ((float)(i % 7) - 3.0f);
    }
    for (size_t i = 0; i < 64; i++)
        b2[i] = 0.015f * ((float)(i % 3) - 1.0f);
    for (size_t i = 0; i < 10; i++)
        b3[i] = 0.05f * ((float)(i % 4) - 1.5f);

    quantize_row(w0, 128, 135, qi0, sc0);
    quantize_row(w1, 128, 128, qi1, sc1);
    quantize_row(w2, 64, 128, qi2, sc2);
    quantize_row(w3, 10, 64, qi3, sc3);

    bny_policy_f32_t pf32 = {.num_layers = 4,
                             .obs_dim = 135,
                             .act_dim = 10,
                             .layers = {{135, 128, w0, b0}, {128, 128, w1, b1}, {128, 64, w2, b2}, {64, 10, w3, b3}}};
    bny_policy_i8_t pi8 = {
        .num_layers = 4,
        .obs_dim = 135,
        .act_dim = 10,
        .in_scale = NULL,
        .layers = {
            {135, 128, qi0, sc0, b0}, {128, 128, qi1, sc1, b1}, {128, 64, qi2, sc2, b2}, {64, 10, qi3, sc3, b3}}};

    float max_diff = 0.0f;
    float in135[135], out_f32[10], out_i8[10];
    for (int t = 0; t < 20; t++) {
        for (size_t i = 0; i < 135; i++)
            in135[i] = (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
        assert(bny_policy_eval_f32(&pf32, in135, out_f32));
        assert(bny_policy_eval_i8(&pi8, in135, out_i8));
        for (size_t j = 0; j < 10; j++) {
            float d = fabsf(out_f32[j] - out_i8[j]);
            if (d > max_diff) max_diff = d;
            assert(fabsf(out_i8[j]) <= 1.0f);
        }
    }
    assert(max_diff < 2e-2f);

    /* 3. Closed-loop step helper test (EMA + ACTION_SCALE + q0) */
    bny_ctrl_state_t ctrl;
    bny_ctrl_init(&ctrl, 3, o0);
    float q0[10] = {0.0f, 0.0f, -0.35f, 0.70f, -0.35f, 0.0f, 0.0f, -0.35f, 0.70f, -0.35f};
    float qt[10];
    assert(bny_policy_step_i8(&pi8, &ctrl, o1, q0, qt));
    assert(bny_policy_eval_i8(&pi8, ctrl.stack.buf, out_i8));
    for (size_t j = 0; j < 10; j++) {
        float expected_ema = 0.75f * out_i8[j];
        assert(fabsf(ctrl.last_act[j] - expected_ema) < 1e-6f);
        assert(fabsf(qt[j] - (q0[j] + BNY_ACTION_SCALE[j] * expected_ema)) < 1e-6f);
    }

    printf("test_policy: all passed (max FP32 vs INT8 diff = %.5f)\n", (double)max_diff);
    return 0;
}
