#include "bny_policy_pie.h"
#include <math.h>
#include <string.h>

/* ELU negative branch without libm expm1f (~260 cycles/call on S31, bench row):
 * LUT over y in [-16, 0] at step 1/32 with linear interpolation (max abs err
 * 1.2e-4, well under the next layer's INT8 step), saturating to -1 below -16.
 * Table entries are expm1(-i/32), i = 0..512. Same alpha=1 ELU as bny_policy.c. */
static float sEluNegLut[513];
static bool sEluNegLutReady;

static inline __attribute__((always_inline)) float elu_fast(float y) {
    if (y >= 0.0f) {
        return y;
    }
    if (y <= -16.0f) {
        return -1.0f;
    }
    /* Table lives in BSS (internal SRAM): a flash-resident LUT measured
     * +24k cycles/eval on target (cache thrash against the weight stream),
     * while libm expm1f costs ~260 cycles/call. Filled once on first use
     * (513 expm1f calls); eval only runs on the control core (ctrl task +
     * bench), and a preempted re-fill writes identical values. */
    if (!sEluNegLutReady) {
        for (int i = 0; i <= 512; ++i)
            sEluNegLut[i] = expm1f(-(float)i / 32.0f);
        sEluNegLutReady = true;
    }
    const float x = -y * 32.0f; /* [0, 512) */
    const int idx = (int)x;
    const float frac = x - (float)idx;
    const float a = sEluNegLut[idx];
    return a + (sEluNegLut[idx + 1] - a) * frac;
}

/* Same float activation as bny_policy.c (ELU hidden, tanh output). */
static inline __attribute__((always_inline)) float act_fn_pie(float y, bool is_last) {
    if (is_last) {
        return tanhf(y);
    }
    return elu_fast(y);
}

static inline __attribute__((always_inline)) int32_t dot_s8_portable(const int8_t* a, const int8_t* b, uint32_t n) {
    int32_t acc = 0;
    for (uint32_t i = 0; i < n; i++) {
        acc += (int32_t)a[i] * (int32_t)b[i];
    }
    return acc;
}

#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
/* Target dot (ESP32-S31 PIE, mirrors the ESP-NN riscv_pie enable condition:
 * esp-nn CMake compiles its PIE sources for CONFIG_IDF_TARGET_ESP32P4/S31 and
 * sdkconfig has CONFIG_SOC_CPU_HAS_PIE=y; fw-idf defines BNY_POLICY_HAS_PIE from
 * that same config). Technique: zero the xacc, stream both operands through
 * 128-bit registers two blocks at a time (32 MACs/iter), fuse the next input
 * load into vmulas.ld.ip so MAC latency overlaps the following vector load,
 * run the body in an esp.lp.setup hardware loop, drain the primed pair, then
 * an optional single 16-wide block and a scalar tail. Written for this runner:
 * pointer registers x28/x29, result via x30, private nop padding so the loop
 * body is 24 bytes and ends on a non-PIE instruction. */
static inline void pie_unaligned_enable(void) {
    /* PIE registers themselves are enabled/context-saved by FreeRTOS on the
     * first PIE instruction (IDF >= 5.3); never hand-enable via CSR 0x7f2.
     * This only sets CFG bits 1+0 (unaligned 128-bit loads/stores), which is
     * per-core state other code may clear, so call it at every eval entry. */
    asm volatile("esp.movx.r.cfg x29\n\t"
                 "ori x29, x29, 3\n\t"
                 "esp.movx.w.cfg x29\n\t" ::
                     : "x29");
}

static int32_t dot_s8_pie_asm(const int8_t* a, const int8_t* b, uint32_t n) {
    int32_t acc = 0;
    uint32_t idx = 0;
    if (n >= 32u) {
        const int32_t trips = (int32_t)(n >> 5) - 1; /* primed block drains after the loop */
        const int32_t blk16 = (int32_t)((n >> 4) & 1u);
        asm volatile("esp.zero.xacc\n\t"
                     "mv x28, %[pa]\n\t"
                     "mv x29, %[pb]\n\t"
                     "esp.vld.128.ip q0, x28, 16\n\t"
                     "esp.vld.128.ip q2, x28, 16\n\t"
                     "esp.vld.128.ip q1, x29, 16\n\t"
                     "esp.vld.128.ip q3, x29, 16\n\t"
                     "beqz %[cnt], 2f\n\t"
                     ".balign 4\n\t"
                     ".option push\n\t"
                     ".option norvc\n\t"
                     "esp.lp.setup 0, %[cnt], 1f\n\t"
                     "esp.vmulas.s8.xacc.ld.ip q0, x28, 16, q0, q1\n\t"
                     "esp.vld.128.ip q1, x29, 16\n\t"
                     "esp.vmulas.s8.xacc.ld.ip q2, x28, 16, q2, q3\n\t"
                     "esp.vld.128.ip q3, x29, 16\n\t"
                     "nop\n\t"
                     "1: nop\n\t"
                     ".option pop\n\t"
                     "2:\n\t"
                     "esp.vmulas.s8.xacc q0, q1\n\t"
                     "esp.vmulas.s8.xacc q2, q3\n\t"
                     "beqz %[b16], 3f\n\t"
                     "esp.vld.128.ip q0, x28, 16\n\t"
                     "esp.vld.128.ip q1, x29, 16\n\t"
                     "esp.vmulas.s8.xacc q0, q1\n\t"
                     "3:\n\t"
                     "esp.movx.r.xacc.l x30\n\t"
                     "mv %[res], x30\n\t"
                     : [res] "=r"(acc)
                     : [pa] "r"(a), [pb] "r"(b), [cnt] "r"(trips), [b16] "r"(blk16)
                     : "x28", "x29", "x30", "memory");
        idx = n & ~15u;
    } else if (n >= 16u) {
        asm volatile("esp.zero.xacc\n\t"
                     "mv x28, %[pa]\n\t"
                     "mv x29, %[pb]\n\t"
                     "esp.vld.128.ip q0, x28, 16\n\t"
                     "esp.vld.128.ip q1, x29, 16\n\t"
                     "esp.vmulas.s8.xacc q0, q1\n\t"
                     "esp.movx.r.xacc.l x30\n\t"
                     "mv %[res], x30\n\t"
                     : [res] "=r"(acc)
                     : [pa] "r"(a), [pb] "r"(b)
                     : "x28", "x29", "x30", "memory");
        idx = 16u;
    }
    for (; idx < n; idx++) {
        acc += (int32_t)a[idx] * (int32_t)b[idx];
    }
    return acc;
}
#endif

int32_t bny_policy_pie_dot_s8(const int8_t* a, const int8_t* b, uint32_t n) {
    if (!a || !b) {
        return 0;
    }
#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
    return dot_s8_pie_asm(a, b, n);
#else
    return dot_s8_portable(a, b, n);
#endif
}

/* Inlined dispatch for the eval row loop (330 rows/eval; a call per row cost
 * several k cycles at -Os). The public wrapper above stays for bench/tests. */
static inline __attribute__((always_inline)) int32_t dot_s8_fast(const int8_t* a, const int8_t* b, uint32_t n) {
#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
    return dot_s8_pie_asm(a, b, n);
#else
    return dot_s8_portable(a, b, n);
#endif
}

/* Per-tensor symmetric activation quantization: q = round_half_away(x * 127/max|x|),
 * clamped to [-127, 127]. Returns the dequant scale max|x|/127 (0 when x is all
 * zero, in which case q is all zero and every dot is 0). Plain IEEE float ops
 * only, so host and target quantize bit-identically. */
static float quantize_act_s8(const float* x, uint16_t n, int8_t* q) {
    float amax = 0.0f;
    for (uint16_t i = 0; i < n; i++) {
        float v = fabsf(x[i]);
        if (v > amax) {
            amax = v;
        }
    }
    if (!(amax > 0.0f)) {
        memset(q, 0, n * sizeof(int8_t));
        return 0.0f;
    }
    const float inv = 127.0f / amax;
    /* Round-to-nearest via the 2^23 magic add + bitcast extract: |v| <= 127
     * (x is bounded by amax), so v + 1.5*2^23 lands in [2^23, 2^24) where the
     * float mantissa holds round(v) + 2^22 — no fcvt, no clamp branches (the
     * clamp was provably dead), ties-to-even instead of half-away. */
    for (uint16_t i = 0; i < n; i++) {
        const float f = x[i] * inv + 12582912.0f;
        uint32_t bits;
        memcpy(&bits, &f, sizeof(bits));
        q[i] = (int8_t)((int32_t)(bits & 0x7FFFFFu) - 4194304);
    }
    return amax / 127.0f;
}

bool bny_policy_eval_pie(const bny_policy_i8_t* net, bny_policy_pie_ctx_t* ctx, const float* obs, float* out_act) {
    if (!net || !ctx || !obs || !out_act || net->num_layers == 0u || net->num_layers > BNY_MAX_LAYERS) {
        return false;
    }
    if (net->obs_dim > BNY_MAX_WIDTH || net->act_dim > BNY_ACT_DIM) {
        return false;
    }
    if (net->layers[net->num_layers - 1u].out_dim != net->act_dim) {
        return false;
    }
#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
    pie_unaligned_enable();
#endif
    float* act_in = ctx->act[0];
    float* act_out = ctx->act[1];
    memcpy(act_in, obs, net->obs_dim * sizeof(float));
    if (net->in_scale) { /* column pre-scale before quantization, exactly as eval_i8 */
        for (uint16_t i = 0; i < net->obs_dim; i++) {
            act_in[i] *= net->in_scale[i];
        }
    }

    uint16_t expect_in = net->obs_dim; /* validate layer chaining before any read past the prefix */
    for (uint8_t li = 0; li < net->num_layers; li++) {
        const bny_layer_i8_t* L = &net->layers[li];
        const uint16_t stride = L->stride ? L->stride : L->in_dim;
        if (!L->w || !L->scale || !L->bias || L->in_dim != expect_in || L->out_dim > BNY_MAX_WIDTH ||
            stride < L->in_dim || stride > BNY_MAX_WIDTH) {
            return false;
        }
        expect_in = L->out_dim;
        const bool is_last = (li + 1u == net->num_layers);
        const float sx = quantize_act_s8(act_in, L->in_dim, ctx->q);
        if (stride > L->in_dim) {
            memset(ctx->q + L->in_dim, 0, stride - L->in_dim); /* padded weight columns are zero */
        }
        for (uint16_t r = 0; r < L->out_dim; r++) {
            const int8_t* wr = L->w + (size_t)r * stride;
            const int32_t dot = dot_s8_fast(ctx->q, wr, stride);
            const float y = (float)dot * (sx * L->scale[r]) + L->bias[r];
            act_out[r] = act_fn_pie(y, is_last);
        }
        float* tmp = act_in;
        act_in = act_out;
        act_out = tmp;
    }
    memcpy(out_act, act_in, net->act_dim * sizeof(float));
    return true;
}

bool bny_policy_step_pie(const bny_policy_i8_t* net,
                         bny_policy_pie_ctx_t* ctx,
                         bny_ctrl_state_t* ctrl,
                         const float* raw_obs,
                         const float q0[BNY_ACT_DIM],
                         float out_q_target[BNY_ACT_DIM]) {
    if (!net || !ctx || !ctrl || !raw_obs || !q0 || !out_q_target) return false;
    const float* obs = bny_obs_stack_push(&ctrl->stack, raw_obs);
    float act_raw[BNY_ACT_DIM];
    if (!bny_policy_eval_pie(net, ctx, obs, act_raw)) return false;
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
