#include "bny_policy_pie.hpp"
#ifdef ESP_PLATFORM
#include "esp_attr.h"
#else
#define DRAM_ATTR
#endif
#include <algorithm>
#include <bit>
#include <cmath>
#include <cstring>

namespace bny {
namespace {

// ELU negative branch: LUT over y in [-16, 0] at step 1/32 with linear interpolation (max abs error 1.2e-4, below
// the next layer's INT8 step), -1 below. Built at compile time from a double-precision series; libm expm1f costs
// ~260 cycles/call on the S31.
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

[[gnu::always_inline]] inline float elu_fast(float y) {
    if (y >= 0.0f) return y;
    if (y <= -16.0f) return -1.0f;
    const float x = -y * kEluLutPerUnit;
    const auto index = static_cast<std::size_t>(x);
    const float fraction = x - static_cast<float>(index);
    const float lower = g_elu_lut.value[index];
    return lower + (g_elu_lut.value[index + 1] - lower) * fraction;
}

[[gnu::always_inline]] inline float activate(float y, bool last_layer) {
    return last_layer ? std::tanh(y) : elu_fast(y);
}

std::int32_t dot_s8_portable(const std::int8_t* a, const std::int8_t* b, std::uint32_t count) {
    std::int32_t sum = 0;
    for (std::uint32_t i = 0; i < count; ++i)
        sum += static_cast<std::int32_t>(a[i]) * static_cast<std::int32_t>(b[i]);
    return sum;
}

#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
// ESP32-S31 PIE dot: 32 MACs per hardware-loop iteration, the next operand load fused into vmulas.ld.ip so MAC
// latency overlaps the load; then one optional 16-wide block and a scalar tail. Pointers live in x28/x29, the result
// in x30; nop padding makes the loop body 24 bytes ending on a non-PIE instruction.
inline void pie_unaligned_enable() {
    // FreeRTOS enables and saves the PIE registers on first use; only the per-core unaligned-access bits are set
    // here, and other code may clear them, so every eval sets them again.
    asm volatile("esp.movx.r.cfg x29\n\t"
                 "ori x29, x29, 3\n\t"
                 "esp.movx.w.cfg x29\n\t" ::
                     : "x29");
}

std::int32_t dot_s8_pie_asm(const std::int8_t* a, const std::int8_t* b, std::uint32_t n) {
    std::int32_t acc = 0;
    std::uint32_t idx = 0;
    if (n >= 32u) {
        const std::int32_t trips = static_cast<std::int32_t>(n >> 5) - 1; // primed block drains after the loop
        const std::int32_t blk16 = static_cast<std::int32_t>((n >> 4) & 1u);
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
        acc += static_cast<std::int32_t>(a[idx]) * static_cast<std::int32_t>(b[idx]);
    }
    return acc;
}
#endif

// Inlined into the eval row loop (330 rows/eval); a call per row cost several k cycles at -Os.
[[gnu::always_inline]] inline std::int32_t
dot_s8_fast(const std::int8_t* a, const std::int8_t* b, std::uint32_t count) {
#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
    return dot_s8_pie_asm(a, b, count);
#else
    return dot_s8_portable(a, b, count);
#endif
}

// Per-tensor symmetric activation quantization: q = round(x * 127/max|x|), ties to even. Returns the dequant scale
// max|x|/127 (0 for an all-zero input), or NaN for non-finite input. Plain IEEE float ops only, so host and target
// quantize bit-identically.
float quantize_activations(std::span<const float> x, std::span<std::int8_t> q) {
    float amax = 0.0f;
    for (const float value : x) {
        const float magnitude = std::fabs(value);
        if (!std::isfinite(magnitude)) return NAN;
        amax = std::max(amax, magnitude);
    }
    if (!(amax > 0.0f)) {
        std::fill(q.begin(), q.begin() + static_cast<std::ptrdiff_t>(x.size()), std::int8_t{0});
        return 0.0f;
    }
    const float inverse = 127.0f / amax;
    if (!std::isfinite(inverse)) return NAN;
    // |x*inverse| <= 127, so adding 1.5*2^23 leaves round(v) + 2^22 in the mantissa: no fcvt and no clamp.
    for (std::size_t i = 0; i < x.size(); ++i) {
        const float biased = x[i] * inverse + 12582912.0f;
        q[i] = static_cast<std::int8_t>(static_cast<std::int32_t>(std::bit_cast<std::uint32_t>(biased) & 0x7FFFFFu) -
                                        4194304);
    }
    return amax / 127.0f;
}

} // namespace

std::int32_t dot_s8(std::span<const std::int8_t> a, std::span<const std::int8_t> b) {
    return dot_s8_fast(a.data(), b.data(), static_cast<std::uint32_t>(std::min(a.size(), b.size())));
}

bool PieEvaluator::evaluate(const PolicyNetwork& net, std::span<const float> observation, std::span<float> action) {
    if (!net.valid() || observation.size() != net.obs_dim || action.size() < net.act_dim) return false;
#if defined(BNY_POLICY_HAS_PIE) && defined(__riscv)
    pie_unaligned_enable();
#endif
    float* input = activations_[0].data();
    float* output = activations_[1].data();
    std::ranges::copy(observation, input);
    if (!net.in_scale.empty()) { // column pre-scale before quantization
        for (std::size_t i = 0; i < net.obs_dim; ++i)
            input[i] *= net.in_scale[i];
    }
    for (std::size_t layer_index = 0; layer_index < net.num_layers; ++layer_index) {
        const PolicyLayer& layer = net.layers[layer_index];
        const std::size_t pitch = layer.row_pitch();
        const bool last_layer = layer_index + 1 == net.num_layers;
        const float input_scale = quantize_activations({input, layer.in_dim}, quantized_);
        if (!std::isfinite(input_scale)) return false;
        std::fill(quantized_.begin() + layer.in_dim,
                  quantized_.begin() + static_cast<std::ptrdiff_t>(pitch),
                  std::int8_t{0}); // padded weight columns are zero
        for (std::size_t row = 0; row < layer.out_dim; ++row) {
            const std::int32_t dot =
                dot_s8_fast(quantized_.data(), layer.weights.data() + row * pitch, static_cast<std::uint32_t>(pitch));
            const float y = static_cast<float>(dot) * (input_scale * layer.scale[row]) + layer.bias[row];
            if (!std::isfinite(y)) return false; // before the ELU lookup or tanh saturation
            output[row] = activate(y, last_layer);
        }
        std::swap(input, output);
    }
    std::copy_n(input, net.act_dim, action.begin());
    return true;
}

} // namespace bny
