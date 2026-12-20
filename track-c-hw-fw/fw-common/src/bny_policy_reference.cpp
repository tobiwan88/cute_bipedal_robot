#include "bny_policy_reference.hpp"
#include <cmath>
#include <cstring>

namespace bny {
namespace {

float activate(float y, bool last_layer) {
    if (last_layer) return std::tanh(y);
    return y >= 0.0f ? y : std::expm1(y);
}

} // namespace

bool evaluate_reference(const PolicyNetwork& net, std::span<const float> observation, std::span<float> action) {
    if (!net.valid() || observation.size() != net.obs_dim || action.size() < net.act_dim) return false;
    std::array<float, kMaxWidth> buffer_a{};
    std::array<float, kMaxWidth> buffer_b{};
    std::ranges::copy(observation, buffer_a.begin());
    if (!net.in_scale.empty()) {
        for (std::size_t i = 0; i < net.obs_dim; ++i)
            buffer_a[i] *= net.in_scale[i];
    }
    float* input = buffer_a.data();
    float* output = buffer_b.data();
    for (std::size_t layer_index = 0; layer_index < net.num_layers; ++layer_index) {
        const PolicyLayer& layer = net.layers[layer_index];
        const bool last_layer = layer_index + 1 == net.num_layers;
        for (std::size_t row = 0; row < layer.out_dim; ++row) {
            const auto weights = layer.weights.subspan(row * layer.row_pitch());
            float sum = 0.0f;
            for (std::size_t column = 0; column < layer.in_dim; ++column)
                sum += input[column] * static_cast<float>(weights[column]);
            const float y = sum * layer.scale[row] + layer.bias[row];
            if (!std::isfinite(y)) return false;
            output[row] = activate(y, last_layer);
        }
        std::swap(input, output);
    }
    std::copy_n(input, net.act_dim, action.begin());
    return true;
}

} // namespace bny
