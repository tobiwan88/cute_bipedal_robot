#include "bny_policy_pie.h"
#include "policy_shape.hpp"
#ifdef ESP_PLATFORM
#include "esp_attr.h"
#else
#define DRAM_ATTR
#endif
#include <math.h>
#include <string.h>

// ELU negative branch: LUT over y in [-16, 0] at step 1/32 with linear interpolation (max abs error 1.2e-4, below
// the next layer's INT8 step), -1 below. Built at compile time from a double-precision series; libm expm1f costs
// ~260 cycles/call on the S31.
namespace {

constexpr int kEluLutSteps = 512;
constexpr float kEluLutPerUnit = 32.0f;

struct EluLut {
    float value[kEluLutSteps + 1];
};

consteval EluLut make_elu_lut() {
    double step = 0.0; // expm1(-1/32) by Taylor series
    double term = 1.0;
    for (int n = 1; n < 20; ++n) {
        term *= -1.0 / kEluLutPerUnit / n;
        step += term;
    }
    EluLut lut{};
    double power = 1.0; // exp(-i/32)
    for (int i = 0; i <= kEluLutSteps; ++i) {
        lut.value[i] = static_cast<float>(power - 1.0);
        power *= 1.0 + step;
    }
    return lut;
}

// DRAM_ATTR pins the table to internal SRAM: the compiler otherwise promotes a never-written table to flash
// .rodata, which cost +24k cycles/eval (cache thrash against the weight stream).
DRAM_ATTR constinit EluLut g_elu_lut = make_elu_lut();

} // namespace

static inline __attribute__((always_inline)) float elu_fast(float y) {
    if (y >= 0.0f) return y;
    if (y <= -16.0f) return -1.0f;
    const float x = -y * kEluLutPerUnit;
    const int idx = (int)x;
    const float frac = x - (float)idx;
    const float lower = g_elu_lut.value[idx];
    return lower + (g_elu_lut.value[idx + 1] - lower) * frac;
}

/* Same float activation as bny_policy_reference.cpp (ELU hidden, tanh output). */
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
/* ESP32-S31 PIE dot: 32 MACs per hardware-loop iteration, the next operand load fused into vmulas.ld.ip so MAC
 * latency overlaps the load; then one optional 16-wide block and a scalar tail. Pointers live in x28/x29, the result
 * in x30; nop padding makes the loop body 24 bytes ending on a non-PIE instruction. */
static inline void pie_unaligned_enable(void) {
    /* FreeRTOS enables and saves the PIE registers on first use; only the per-core unaligned-access bits are set here,
     * and other code may clear them, so every eval sets them again. */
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

/* Inlined for the eval row loop (330 rows/eval); a call per row cost several k cycles at -Os. */
static inline __attribute__((always_inline)) int32_t dot_s8_fast(const int8_t* a, const int8_t* b, uint32_t n) {
#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
    return dot_s8_pie_asm(a, b, n);
#else
    return dot_s8_portable(a, b, n);
#endif
}

/* Per-tensor symmetric activation quantization: q = round(x * 127/max|x|), ties to even. Returns the dequant
 * scale max|x|/127 (0 for an all-zero input), or NaN for non-finite input. Plain IEEE float ops only, so host and
 * target quantize bit-identically. */
static float quantize_act_s8(const float* x, uint16_t n, int8_t* q) {
    float amax = 0.0f;
    for (uint16_t i = 0; i < n; i++) {
        float v = fabsf(x[i]);
        if (!isfinite(v)) return NAN;
        if (v > amax) {
            amax = v;
        }
    }
    if (!(amax > 0.0f)) {
        memset(q, 0, n * sizeof(int8_t));
        return 0.0f;
    }
    const float inv = 127.0f / amax;
    if (!isfinite(inv)) return NAN;
    /* |x*inv| <= 127, so adding 1.5*2^23 leaves round(v) + 2^22 in the mantissa: no fcvt and no clamp. */
    for (uint16_t i = 0; i < n; i++) {
        const float f = x[i] * inv + 12582912.0f;
        uint32_t bits;
        memcpy(&bits, &f, sizeof(bits));
        q[i] = (int8_t)((int32_t)(bits & 0x7FFFFFu) - 4194304);
    }
    return amax / 127.0f;
}

static bool eval_valid_pie(const bny_policy_i8_t* net, bny_policy_pie_ctx_t* ctx, const float* obs, float* out_act) {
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

    for (uint8_t li = 0; li < net->num_layers; li++) {
        const bny_layer_i8_t* L = &net->layers[li];
        const uint16_t stride = L->stride ? L->stride : L->in_dim;
        const bool is_last = (li + 1u == net->num_layers);
        const float sx = quantize_act_s8(act_in, L->in_dim, ctx->q);
        if (!isfinite(sx)) return false;
        if (stride > L->in_dim) {
            memset(ctx->q + L->in_dim, 0, stride - L->in_dim); /* padded weight columns are zero */
        }
        for (uint16_t r = 0; r < L->out_dim; r++) {
            const int8_t* wr = L->w + (size_t)r * stride;
            const int32_t dot = dot_s8_fast(ctx->q, wr, stride);
            const float y = (float)dot * (sx * L->scale[r]) + L->bias[r];
            if (!isfinite(y)) return false; // Before ELU lookup or tanh saturation.
            act_out[r] = act_fn_pie(y, is_last);
        }
        float* tmp = act_in;
        act_in = act_out;
        act_out = tmp;
    }
    memcpy(out_act, act_in, net->act_dim * sizeof(float));
    return true;
}

bool bny_policy_eval_pie(const bny_policy_i8_t* net, bny_policy_pie_ctx_t* ctx, const float* obs, float* out_act) {
    if (!net || !ctx || !obs || !out_act || !bny::detail::valid_shape(*net)) return false;
    return eval_valid_pie(net, ctx, obs, out_act);
}

bool bny_policy_step_pie(const bny_policy_i8_t* net,
                         bny_policy_pie_ctx_t* ctx,
                         bny_ctrl_state_t* ctrl,
                         const float* raw_obs,
                         const float q0[BNY_ACT_DIM],
                         float out_q_target[BNY_ACT_DIM]) {
    if (!net || !ctx || !ctrl || !raw_obs || !q0 || !out_q_target) return false;
    if (net->act_dim != BNY_ACT_DIM || net->obs_dim != ctrl->stack.obs_dim || !bny::detail::valid_shape(*net))
        return false;
    const float* obs = bny_obs_stack_push(&ctrl->stack, raw_obs);
    float act_raw[BNY_ACT_DIM];
    if (eval_valid_pie(net, ctx, obs, act_raw) && bny_action_to_target(ctrl, act_raw, q0, out_q_target)) return true;
    bny_ctrl_init(ctrl, ctrl->stack.history, &ctrl->action_map, nullptr);
    return false;
}
