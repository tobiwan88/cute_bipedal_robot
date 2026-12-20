#include "bny_policy.h"
#include "bny_policy_pie.h"
#include "bny_policy_reference.h"
#include <assert.h>
#include <initializer_list>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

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

    /* 2. Synthetic [135, 128, 128, 64, 10] INT8 net: outputs bounded by tanh */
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

    bny_policy_i8_t pi8 = {.num_layers = 4,
                           .obs_dim = 135,
                           .act_dim = 10,
                           .in_scale = NULL,
                           .layers = {{135, 128, qi0, sc0, b0, 0},
                                      {128, 128, qi1, sc1, b1, 0},
                                      {128, 64, qi2, sc2, b2, 0},
                                      {64, 10, qi3, sc3, b3, 0}}};

    float in135[135], out_i8[10];
    for (int t = 0; t < 20; t++) {
        for (size_t i = 0; i < 135; i++)
            in135[i] = (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
        assert(bny_policy_eval_i8(&pi8, in135, out_i8));
        for (size_t j = 0; j < 10; j++)
            assert(fabsf(out_i8[j]) <= 1.0f);
    }

    /* 3. Closed-loop step helper test (EMA + action scale + q0) */
    bny_action_map_t map = {.scale = {0.25f, 0.25f, 0.72f, 1.12f, 0.62f, 0.25f, 0.25f, 0.72f, 1.12f, 0.62f},
                            .filter_new = 0.75f};
    bny_ctrl_state_t ctrl;
    bny_ctrl_init(&ctrl, 3, &map, o0);
    float q0[10] = {0.0f, 0.0f, -0.35f, 0.70f, -0.35f, 0.0f, 0.0f, -0.35f, 0.70f, -0.35f};
    float qt[10];
    assert(bny_policy_step_i8(&pi8, &ctrl, o1, q0, qt));
    assert(bny_policy_eval_i8(&pi8, ctrl.stack.buf, out_i8));
    for (size_t j = 0; j < 10; j++) {
        float expected_ema = 0.75f * out_i8[j];
        assert(fabsf(ctrl.last_act[j] - expected_ema) < 1e-6f);
        assert(fabsf(qt[j] - (q0[j] + map.scale[j] * expected_ema)) < 1e-6f);
    }

    for (int pie = 0; pie < 2; ++pie) {
        bny_policy_pie_ctx_t ctx{};
        bny_policy_i8_t net = pi8;
        const auto step = [&](const float* obs) {
            return pie ? bny_policy_step_pie(&net, &ctx, &ctrl, obs, q0, qt)
                       : bny_policy_step_i8(&net, &ctrl, obs, q0, qt);
        };
        bny_ctrl_init(&ctrl, 3, &map, nullptr);
        const auto before = ctrl;
        float previous[BNY_ACT_DIM];
        memcpy(previous, qt, sizeof(qt));
        for (int delta = -1; delta <= 1; delta += 2) {
            net.act_dim = net.layers[3].out_dim = (uint16_t)(pi8.act_dim + delta);
            assert(!step(o2));
            net = pi8;
            net.obs_dim = net.layers[0].in_dim = (uint16_t)(pi8.obs_dim + delta);
            assert(!step(o2));
            net = pi8;
            assert(memcmp(&ctrl, &before, sizeof(ctrl)) == 0);
            assert(memcmp(qt, previous, sizeof(qt)) == 0);
        }
        ++net.layers[1].in_dim;
        assert(!step(o2));
        assert(memcmp(&ctrl, &before, sizeof(ctrl)) == 0);
        assert(memcmp(qt, previous, sizeof(qt)) == 0);
        net = pi8;
        assert(step(o0));
        for (size_t h = 0; h < ctrl.stack.history; ++h)
            assert(memcmp(ctrl.stack.buf + h * BNY_OBS_BASE_DIM, o0, sizeof(o0)) == 0);
        bny_ctrl_init(&ctrl, 3, &map, o0);
        assert(step(o1));
        assert(memcmp(ctrl.stack.buf, o1, sizeof(o1)) == 0);
        assert(memcmp(ctrl.stack.buf + BNY_OBS_BASE_DIM, o0, sizeof(o0)) == 0);
    }

    {
        static int8_t padded[BNY_MAX_STRIDE * BNY_ACT_DIM]{};
        float values[BNY_ACT_DIM]{};
        bny_policy_i8_t net{};
        net.num_layers = 1;
        net.obs_dim = BNY_MAX_OBS_DIM;
        net.act_dim = BNY_ACT_DIM;
        net.layers[0] = {net.obs_dim, net.act_dim, padded, values, values, BNY_MAX_STRIDE};
        bny_policy_pie_ctx_t ctx{};
        bny_ctrl_init(&ctrl, BNY_MAX_HISTORY, &map, nullptr);
        assert(bny_policy_step_i8(&net, &ctrl, o0, q0, qt));
        assert(bny_policy_step_pie(&net, &ctx, &ctrl, o0, q0, qt));
        ++net.layers[0].stride;
        assert(!bny_policy_step_i8(&net, &ctrl, o0, q0, qt));
        assert(!bny_policy_step_pie(&net, &ctx, &ctrl, o0, q0, qt));
    }

    /* 4. PIE dot identity vs naive scalar (host portable dot; target asm dot is
     * exact-int32, so identical by construction for the same quantized inputs). */
    {
        static const uint32_t lens[] = {0, 1, 15, 16, 17, 31, 32, 33, 63, 64, 65, 127, 128, 135, 180};
        uint32_t lrng = 987654321u;
        for (size_t li = 0; li < sizeof(lens) / sizeof(lens[0]); li++) {
            int8_t va[180], vb[180];
            for (uint32_t i = 0; i < 180u; i++) {
                lrng = lrng * 1664525u + 1013904223u;
                va[i] = (int8_t)((int32_t)(lrng >> 24) % 255 - 127);
                lrng = lrng * 1664525u + 1013904223u;
                vb[i] = (int8_t)((int32_t)(lrng >> 24) % 255 - 127);
            }
            int32_t naive = 0;
            for (uint32_t i = 0; i < lens[li]; i++) {
                naive += (int32_t)va[i] * (int32_t)vb[i];
            }
            assert(bny_policy_pie_dot_s8(va, vb, lens[li]) == naive);
        }
    }

    /* 4b. Stride-padded layer 0 (16 B rows, zero columns) == unpadded, both runners. */
    {
        static int8_t qi0_pad[128 * 144];
        for (size_t r = 0; r < 128; r++)
            for (size_t c = 0; c < 135; c++)
                qi0_pad[r * 144 + c] = qi0[r * 135 + c];
        bny_policy_i8_t pi8_pad = pi8;
        pi8_pad.layers[0].w = qi0_pad;
        pi8_pad.layers[0].stride = 144;
        static bny_policy_pie_ctx_t pctx2;
        for (int t = 0; t < 20; t++) {
            for (size_t i = 0; i < 135; i++)
                in135[i] = (((float)rand() / (float)RAND_MAX) * 2.0f - 1.0f);
            float out_pad_i8[10], out_pad_pie[10], out_ref_pie[10];
            assert(bny_policy_eval_i8(&pi8_pad, in135, out_pad_i8));
            assert(bny_policy_eval_i8(&pi8, in135, out_i8));
            assert(bny_policy_eval_pie(&pi8_pad, &pctx2, in135, out_pad_pie));
            assert(bny_policy_eval_pie(&pi8, &pctx2, in135, out_ref_pie));
            for (size_t j = 0; j < 10; j++) {
                assert(fabsf(out_pad_i8[j] - out_i8[j]) < 1e-7f);
                assert(fabsf(out_pad_pie[j] - out_ref_pie[j]) < 1e-7f);
            }
        }
    }

    /* 5. PIE vs C eval parity: a sim stand obs tiled x3, then 1000 pseudo-random obs in [-1, 1].
     * Gate: max|dq| <= 0.10 rad. */
    {
        static const float kFix45[BNY_OBS_BASE_DIM] = {-0.010163635f,
                                                       -1.59622728e-18f,
                                                       -0.999948323f,
                                                       6.82191932e-17f,
                                                       -0.0749693066f,
                                                       -1.42494384e-17f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       1.17971308e-06f,
                                                       -2.49397054e-08f,
                                                       -1.10162273e-05f,
                                                       0.0134533169f,
                                                       -0.00357069797f,
                                                       -1.17971308e-06f,
                                                       2.49397054e-08f,
                                                       -1.10162273e-05f,
                                                       0.0134533169f,
                                                       -0.00357069797f,
                                                       -1.18666867e-05f,
                                                       2.89915761e-07f,
                                                       0.0015846676f,
                                                       0.00674481643f,
                                                       0.0590805262f,
                                                       1.18666867e-05f,
                                                       -2.89915761e-07f,
                                                       0.0015846676f,
                                                       0.00674481643f,
                                                       0.0590805262f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       1.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f,
                                                       0.0f};
        float fix135[135];
        for (size_t h = 0; h < 3; h++) {
            memcpy(fix135 + h * BNY_OBS_BASE_DIM, kFix45, sizeof(kFix45));
        }
        float fa_i8[10], fa_pie[10];
        static bny_policy_pie_ctx_t pctx;
        assert(bny_policy_eval_i8(&pi8, fix135, fa_i8));
        assert(bny_policy_eval_pie(&pi8, &pctx, fix135, fa_pie));
        float fix_da = 0.0f, fix_da_joint[10] = {0};
        for (size_t j = 0; j < 10; j++) {
            float d = fabsf(fa_i8[j] - fa_pie[j]);
            if (d > fix_da) fix_da = d;
            if (d > fix_da_joint[j]) fix_da_joint[j] = d;
        }
        bny_ctrl_state_t c1, c2;
        bny_ctrl_init(&c1, 3, &map, kFix45);
        bny_ctrl_init(&c2, 3, &map, kFix45);
        float fix_dq = 0.0f, fix_dq_joint[10] = {0};
        for (int t = 0; t < 5; t++) {
            float qi[10], qp[10];
            assert(bny_policy_step_i8(&pi8, &c1, kFix45, q0, qi));
            assert(bny_policy_step_pie(&pi8, &pctx, &c2, kFix45, q0, qp));
            for (size_t j = 0; j < 10; j++) {
                float d = fabsf(qi[j] - qp[j]);
                if (d > fix_dq) fix_dq = d;
                if (d > fix_dq_joint[j]) fix_dq_joint[j] = d;
            }
        }
        printf("pie fixture: eval max|da|=%.5f step max|dq|=%.5f rad (per-joint dq:", (double)fix_da, (double)fix_dq);
        for (size_t j = 0; j < 10; j++) {
            printf(" %.4f", (double)fix_dq_joint[j]);
        }
        printf(")\n");
        /* random: LCG, uniform [-1,1]; slot 39 (stand flag) kept >= 0 as in sim */
        uint32_t rrng = 12345u;
        float rnd_da = 0.0f, rnd_da_joint[10] = {0};
        for (int t = 0; t < 1000; t++) {
            float obs[135];
            for (size_t i = 0; i < 135; i++) {
                rrng = rrng * 1664525u + 1013904223u;
                obs[i] = (float)(rrng >> 8) / 16777216.0f * 2.0f - 1.0f;
            }
            for (size_t h = 0; h < 3; h++) {
                obs[h * BNY_OBS_BASE_DIM + 39] = fabsf(obs[h * BNY_OBS_BASE_DIM + 39]);
            }
            assert(bny_policy_eval_i8(&pi8, obs, fa_i8));
            assert(bny_policy_eval_pie(&pi8, &pctx, obs, fa_pie));
            for (size_t j = 0; j < 10; j++) {
                float d = fabsf(fa_i8[j] - fa_pie[j]);
                assert(isfinite(fa_pie[j]) && fabsf(fa_pie[j]) <= 1.0f);
                if (d > rnd_da) rnd_da = d;
                if (d > rnd_da_joint[j]) rnd_da_joint[j] = d;
            }
        }
        printf("pie random1000: eval max|da|=%.5f (per-joint:", (double)rnd_da);
        for (size_t j = 0; j < 10; j++) {
            printf(" %.4f", (double)rnd_da_joint[j]);
        }
        printf(")\n");
        assert(fix_dq <= 0.10f);
    }

    // A nonfinite value must never turn into a plausible action or partially update the filter.
    bny_policy_pie_ctx_t scratch{};
    in135[0] = NAN;
    assert(!bny_policy_eval_i8(&pi8, in135, out_i8));
    assert(!bny_policy_eval_pie(&pi8, &scratch, in135, out_i8));
    bny_ctrl_state_t state{};
    for (bool pie : {false, true}) {
        bny_ctrl_init(&state, 3, &map, o0);
        const auto step = [&](const float* raw) {
            return pie ? bny_policy_step_pie(&pi8, &scratch, &state, raw, q0, qt)
                       : bny_policy_step_i8(&pi8, &state, raw, q0, qt);
        };
        state.last_act[0] = 0.5f;
        assert(!step(in135));
        assert(!state.stack.initialized && state.last_act[0] == 0);
        assert(step(o1));
        for (size_t h = 0; h < state.stack.history; ++h)
            assert(memcmp(state.stack.buf + h * BNY_OBS_BASE_DIM, o1, sizeof(o1)) == 0);
    }
    state = {};
    state.action_map.filter_new = 1.0f;
    float actions[BNY_ACT_DIM]{}, targets[BNY_ACT_DIM]{};
    actions[0] = 1.0f;
    actions[BNY_ACT_DIM - 1] = INFINITY;
    assert(!bny_action_to_target(&state, actions, q0, targets));
    assert(state.last_act[0] == 0.0f);
    actions[BNY_ACT_DIM - 1] = 0.0f;
    state.action_map.scale[0] = INFINITY;
    assert(!bny_action_to_target(&state, actions, q0, targets));
    assert(state.last_act[0] == 0.0f);

    printf("test_policy: all passed\n");
    return 0;
}
