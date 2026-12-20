#include "bny_policy.hpp"
#include "bny_policy_pie.hpp"
#include "bny_policy_reference.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <functional>
#include <vector>

using namespace bny;

namespace {

constexpr std::size_t kStacked = 135;
constexpr unsigned kHistory = 3;

struct Rng {
    std::uint32_t state;
    float unit() { // uniform [-1, 1]
        state = state * 1664525u + 1013904223u;
        return static_cast<float>(state >> 8) / 16777216.0f * 2.0f - 1.0f;
    }
};

struct Quantized {
    std::vector<std::int8_t> weights;
    std::vector<float> scale;
};

Quantized quantize_rows(const std::vector<float>& weights, std::size_t out_dim, std::size_t in_dim) {
    Quantized result{std::vector<std::int8_t>(out_dim * in_dim), std::vector<float>(out_dim)};
    for (std::size_t row = 0; row < out_dim; ++row) {
        const auto first = weights.begin() + static_cast<std::ptrdiff_t>(row * in_dim);
        float amax = 0.0f;
        for (auto it = first; it != first + static_cast<std::ptrdiff_t>(in_dim); ++it)
            amax = std::max(amax, std::fabs(*it));
        const float scale = amax > 1e-8f ? amax / 127.0f : 1.0f;
        result.scale[row] = scale;
        for (std::size_t col = 0; col < in_dim; ++col)
            result.weights[row * in_dim + col] = static_cast<std::int8_t>(
                std::clamp(std::lround(first[static_cast<std::ptrdiff_t>(col)] / scale), -127L, 127L));
    }
    return result;
}

// Synthetic [135, 128, 128, 64, 10] network.
struct SyntheticNet {
    std::array<Quantized, 4> layers;
    std::array<std::vector<float>, 4> bias;
    PolicyNetwork net{};

    SyntheticNet() {
        constexpr std::array<std::size_t, 5> dims{kStacked, 128, 128, 64, 10};
        constexpr std::array<float, 4> gains{0.08f, 0.08f, 0.10f, 0.12f};
        Rng rng{42};
        net.num_layers = 4;
        net.obs_dim = kStacked;
        net.act_dim = 10;
        for (std::size_t layer = 0; layer < 4; ++layer) {
            std::vector<float> weights(dims[layer + 1] * dims[layer]);
            for (float& w : weights)
                w = gains[layer] * rng.unit();
            layers[layer] = quantize_rows(weights, dims[layer + 1], dims[layer]);
            bias[layer].assign(dims[layer + 1], 0.0f);
            for (std::size_t i = 0; i < bias[layer].size(); ++i)
                bias[layer][i] = 0.01f * static_cast<float>(static_cast<int>(i % 5) - 2);
            net.layers[layer] = {static_cast<std::uint16_t>(dims[layer]),
                                 static_cast<std::uint16_t>(dims[layer + 1]),
                                 layers[layer].weights,
                                 layers[layer].scale,
                                 bias[layer],
                                 0};
        }
    }
};

PolicyObservation filled(float base) {
    PolicyObservation observation;
    for (std::size_t i = 0; i < observation.size(); ++i)
        observation[i] = base + 0.01f * static_cast<float>(i);
    return observation;
}

bool near(float a, float b, float tolerance = 1e-6f) {
    return std::fabs(a - b) < tolerance;
}

constexpr ActionMap kMap{{0.25f, 0.25f, 0.72f, 1.12f, 0.62f, 0.25f, 0.25f, 0.72f, 1.12f, 0.62f}, 0.75f};
constexpr PolicyJointRadians kQ0{0.0f, 0.0f, -0.35f, 0.70f, -0.35f, 0.0f, 0.0f, -0.35f, 0.70f, -0.35f};

void test_stack_order() {
    ObservationStack stack(kHistory);
    assert(stack.history() == kHistory && stack.size() == kStacked);
    const auto o0 = filled(1.0f), o1 = filled(2.0f), o2 = filled(3.0f);
    auto values = stack.reset(o0);
    assert(near(values[0], 1.0f) && near(values[45], 1.0f) && near(values[90], 1.0f));
    values = stack.push(o1);
    assert(near(values[0], 2.0f) && near(values[45], 1.0f) && near(values[90], 1.0f));
    values = stack.push(o2);
    assert(near(values[0], 3.0f) && near(values[45], 2.0f) && near(values[90], 1.0f));
}

void test_reference_bounded(const SyntheticNet& synthetic) {
    Rng rng{1};
    std::array<float, kStacked> input{};
    std::array<float, 10> output{};
    for (int t = 0; t < 20; ++t) {
        std::ranges::generate(input, [&] { return rng.unit(); });
        assert(evaluate_reference(synthetic.net, input, output));
        assert(std::ranges::all_of(output, [](float a) { return std::fabs(a) <= 1.0f; }));
    }
}

void test_closed_loop_step(const SyntheticNet& synthetic) {
    const auto o0 = filled(1.0f), o1 = filled(2.0f);
    PolicyState state(kHistory, kMap, o0);
    const auto target = reference_step(synthetic.net, state, o1, kQ0);
    assert(target);
    std::array<float, 10> action{};
    assert(evaluate_reference(synthetic.net, state.stack.values(), action));
    for (std::size_t j = 0; j < 10; ++j) {
        const float expected = 0.75f * action[j];
        assert(near(state.last_action[j], expected));
        assert(near((*target)[j], kQ0[j] + kMap.scale[j] * expected));
    }
}

template <typename Step> void test_step_contract(const SyntheticNet& synthetic, Step step) {
    const auto o0 = filled(1.0f), o1 = filled(2.0f), o2 = filled(3.0f);
    PolicyState state(kHistory, kMap);
    const auto before = state;
    for (const int delta : {-1, 1}) {
        auto net = synthetic.net;
        net.act_dim = net.layers[3].out_dim = static_cast<std::uint16_t>(synthetic.net.act_dim + delta);
        assert(!step(net, state, o2));
        net = synthetic.net;
        net.obs_dim = net.layers[0].in_dim = static_cast<std::uint16_t>(synthetic.net.obs_dim + delta);
        assert(!step(net, state, o2));
        assert(state == before);
    }
    auto broken = synthetic.net;
    ++broken.layers[1].in_dim;
    assert(!step(broken, state, o2));
    assert(state == before);

    assert(step(synthetic.net, state, o0));
    for (std::size_t h = 0; h < state.stack.history(); ++h)
        assert(
            std::ranges::equal(state.stack.values().subspan(h * kPolicyObservationCount, kPolicyObservationCount), o0));
    PolicyState primed(kHistory, kMap, o0);
    assert(step(synthetic.net, primed, o1));
    assert(std::ranges::equal(primed.stack.values().first(kPolicyObservationCount), o1));
    assert(std::ranges::equal(primed.stack.values().subspan(kPolicyObservationCount, kPolicyObservationCount), o0));

    // A nonfinite observation must never become a plausible action or partially update the filter.
    PolicyState faulted(kHistory, kMap, o0);
    faulted.last_action[0] = 0.5f;
    auto bad = o1;
    bad[0] = NAN;
    assert(!step(synthetic.net, faulted, bad));
    assert(!faulted.stack.initialized() && faulted.last_action[0] == 0.0f);
    assert(step(synthetic.net, faulted, o1));
}

void test_max_width_layer() {
    std::vector<std::int8_t> padded(kMaxStride * kPolicyActionCount);
    std::array<float, kPolicyActionCount> values{};
    PolicyNetwork net{};
    net.num_layers = 1;
    net.obs_dim = kMaxStackedObservationCount;
    net.act_dim = kPolicyActionCount;
    net.layers[0] = {net.obs_dim, net.act_dim, padded, values, values, kMaxStride};
    PolicyState state(kMaxHistory, kMap);
    PieEvaluator pie;
    const auto o0 = filled(1.0f);
    assert(policy_step(net, state, o0, kQ0, evaluate_reference));
    assert(pie.step(net, state, o0, kQ0));
    ++net.layers[0].stride;
    assert(!policy_step(net, state, o0, kQ0, evaluate_reference));
    assert(!pie.step(net, state, o0, kQ0));
}

void test_dot_identity() {
    constexpr std::array<std::uint32_t, 15> lengths{0, 1, 15, 16, 17, 31, 32, 33, 63, 64, 65, 127, 128, 135, 180};
    Rng rng{987654321u};
    for (const auto length : lengths) {
        std::array<std::int8_t, 180> a{}, b{};
        for (std::size_t i = 0; i < a.size(); ++i) {
            a[i] = static_cast<std::int8_t>(std::lround(rng.unit() * 127.0f));
            b[i] = static_cast<std::int8_t>(std::lround(rng.unit() * 127.0f));
        }
        std::int32_t naive = 0;
        for (std::uint32_t i = 0; i < length; ++i)
            naive += static_cast<std::int32_t>(a[i]) * static_cast<std::int32_t>(b[i]);
        assert(dot_s8(std::span(a).first(length), b) == naive);
    }
}

void test_padded_stride(const SyntheticNet& synthetic) {
    std::vector<std::int8_t> padded(128 * 144);
    for (std::size_t row = 0; row < 128; ++row)
        std::ranges::copy_n(synthetic.layers[0].weights.begin() + static_cast<std::ptrdiff_t>(row * 135),
                            135,
                            padded.begin() + static_cast<std::ptrdiff_t>(row * 144));
    auto net = synthetic.net;
    net.layers[0].weights = padded;
    net.layers[0].stride = 144;
    PieEvaluator pie;
    Rng rng{2};
    std::array<float, kStacked> input{};
    for (int t = 0; t < 20; ++t) {
        std::ranges::generate(input, [&] { return rng.unit(); });
        std::array<float, 10> padded_reference{}, plain_reference{}, padded_pie{}, plain_pie{};
        assert(evaluate_reference(net, input, padded_reference));
        assert(evaluate_reference(synthetic.net, input, plain_reference));
        assert(pie.evaluate(net, input, padded_pie));
        assert(pie.evaluate(synthetic.net, input, plain_pie));
        for (std::size_t j = 0; j < 10; ++j) {
            assert(near(padded_reference[j], plain_reference[j], 1e-7f));
            assert(near(padded_pie[j], plain_pie[j], 1e-7f));
        }
    }
}

// A sim stand observation tiled x3, then 1000 pseudo-random observations; gate max|dq| <= 0.10 rad.
void test_pie_parity(const SyntheticNet& synthetic) {
    const PolicyObservation stand = {-0.010163635f,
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
    PieEvaluator pie;
    PolicyState reference_state(kHistory, kMap, stand), pie_state(kHistory, kMap, stand);
    float step_dq = 0.0f;
    for (int t = 0; t < 5; ++t) {
        const auto reference = reference_step(synthetic.net, reference_state, stand, kQ0);
        const auto fast = pie.step(synthetic.net, pie_state, stand, kQ0);
        assert(reference && fast);
        for (std::size_t j = 0; j < 10; ++j)
            step_dq = std::max(step_dq, std::fabs((*reference)[j] - (*fast)[j]));
    }
    std::printf("pie fixture: step max|dq|=%.5f rad\n", static_cast<double>(step_dq));

    Rng rng{12345};
    std::array<float, kStacked> input{};
    std::array<float, 10> reference{}, fast{};
    float eval_da = 0.0f;
    for (int t = 0; t < 1000; ++t) {
        std::ranges::generate(input, [&] { return rng.unit(); });
        for (std::size_t h = 0; h < kHistory; ++h)
            input[h * kPolicyObservationCount + 39] = std::fabs(input[h * kPolicyObservationCount + 39]);
        assert(evaluate_reference(synthetic.net, input, reference));
        assert(pie.evaluate(synthetic.net, input, fast));
        for (std::size_t j = 0; j < 10; ++j) {
            assert(std::isfinite(fast[j]) && std::fabs(fast[j]) <= 1.0f);
            eval_da = std::max(eval_da, std::fabs(reference[j] - fast[j]));
        }
    }
    std::printf("pie random1000: eval max|da|=%.5f\n", static_cast<double>(eval_da));
    assert(step_dq <= 0.10f);
}

// in_offset with the exporter's bias fold (b0 + W0 * offset) keeps the float network and takes the near-constant
// gravity z column out of the layer-0 INT8 activation range, so PIE tracks the reference more closely.
void test_input_offset(const SyntheticNet& synthetic) {
    std::array<float, kStacked> offset{};
    for (std::size_t h = 0; h < kHistory; ++h)
        offset[h * kPolicyObservationCount + 2] = -1.0f;
    const PolicyLayer& first = synthetic.net.layers[0];
    std::vector<float> bias(first.bias.begin(), first.bias.end());
    for (std::size_t row = 0; row < first.out_dim; ++row)
        for (std::size_t column = 0; column < first.in_dim; ++column)
            bias[row] +=
                first.scale[row] * static_cast<float>(first.weights[row * first.row_pitch() + column]) * offset[column];
    auto net = synthetic.net;
    net.in_offset = offset;
    net.layers[0].bias = bias;
    PieEvaluator pie;
    Rng rng{3};
    std::array<float, kStacked> raw{};
    float plain_error = 0.0f;
    float offset_error = 0.0f;
    for (int t = 0; t < 200; ++t) {
        std::ranges::generate(raw, [&] { return 0.5f * rng.unit(); });
        std::ranges::transform(raw, offset, raw.begin(), std::plus{});
        std::array<float, 10> plain_reference{}, offset_reference{}, plain_pie{}, offset_pie{};
        assert(evaluate_reference(synthetic.net, raw, plain_reference));
        assert(evaluate_reference(net, raw, offset_reference));
        assert(pie.evaluate(synthetic.net, raw, plain_pie));
        assert(pie.evaluate(net, raw, offset_pie));
        for (std::size_t j = 0; j < 10; ++j) {
            assert(near(plain_reference[j], offset_reference[j], 1e-4f));
            plain_error += std::fabs(plain_pie[j] - plain_reference[j]);
            offset_error += std::fabs(offset_pie[j] - plain_reference[j]);
        }
    }
    std::printf("pie offset: sum|da| %.4f without, %.4f with gravity offset\n",
                static_cast<double>(plain_error),
                static_cast<double>(offset_error));
    assert(offset_error < plain_error);
    net.in_offset = std::span(offset).first(kStacked - 1);
    assert(!net.valid());
}

void test_nonfinite_action() {
    PolicyState state(kHistory, ActionMap{kMap.scale, 1.0f});
    PolicyJointRadians actions{};
    actions[0] = 1.0f;
    actions.back() = INFINITY;
    assert(!action_to_target(state, actions, kQ0));
    assert(state.last_action[0] == 0.0f);
    actions.back() = 0.0f;
    state.action_map.scale[0] = INFINITY;
    assert(!action_to_target(state, actions, kQ0));
    assert(state.last_action[0] == 0.0f);
}

} // namespace

int main() {
    const SyntheticNet synthetic;
    PieEvaluator pie;
    test_stack_order();
    test_reference_bounded(synthetic);
    test_closed_loop_step(synthetic);
    test_step_contract(synthetic,
                       [](const PolicyNetwork& net, PolicyState& state, const PolicyObservation& observation) {
                           return reference_step(net, state, observation, kQ0);
                       });
    test_step_contract(synthetic,
                       [&](const PolicyNetwork& net, PolicyState& state, const PolicyObservation& observation) {
                           return pie.step(net, state, observation, kQ0);
                       });
    test_max_width_layer();
    test_dot_identity();
    test_padded_stride(synthetic);
    test_pie_parity(synthetic);
    test_input_offset(synthetic);
    test_nonfinite_action();
    std::printf("test_policy: all passed\n");
    return 0;
}
