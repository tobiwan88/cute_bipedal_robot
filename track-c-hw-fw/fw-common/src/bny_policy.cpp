#include "bny_policy.hpp"
#include <algorithm>
#include <cmath>

namespace bny {

bool PolicyNetwork::valid() const {
    if (!num_layers || num_layers > kMaxLayers || !obs_dim || obs_dim > kMaxWidth || act_dim > kPolicyActionCount)
        return false;
    std::size_t width = obs_dim;
    for (const PolicyLayer& layer : std::span(layers).first(num_layers)) {
        if (layer.in_dim != width || !layer.out_dim || layer.out_dim > kMaxWidth ||
            (layer.stride && layer.stride < width) || layer.stride > kMaxStride ||
            layer.weights.size() < layer.out_dim * layer.row_pitch() || layer.scale.size() < layer.out_dim ||
            layer.bias.size() < layer.out_dim)
            return false;
        width = layer.out_dim;
    }
    return width == act_dim && (in_scale.empty() || in_scale.size() >= obs_dim) &&
           (in_offset.empty() || in_offset.size() >= obs_dim);
}

void PolicyNetwork::prepare_input(std::span<const float> observation, std::span<float> input) const {
    for (std::size_t i = 0; i < obs_dim; ++i) {
        const float centered = in_offset.empty() ? observation[i] : observation[i] - in_offset[i];
        input[i] = in_scale.empty() ? centered : centered * in_scale[i];
    }
}

std::span<const float> ObservationStack::reset(const PolicyObservation& raw) {
    initialized_ = true;
    for (std::size_t h = 0; h < history_; ++h)
        std::ranges::copy(raw, buffer_.begin() + static_cast<std::ptrdiff_t>(h * kPolicyObservationCount));
    return values();
}

std::span<const float> ObservationStack::push(const PolicyObservation& raw) {
    if (!initialized_) return reset(raw);
    std::shift_right(buffer_.begin(), buffer_.begin() + static_cast<std::ptrdiff_t>(size()), kPolicyObservationCount);
    std::ranges::copy(raw, buffer_.begin());
    return values();
}

std::optional<PolicyJointRadians>
action_to_target(PolicyState& state, const PolicyJointRadians& action, const PolicyJointRadians& q0) {
    const float keep = 1.0f - state.action_map.filter_new;
    PolicyJointRadians filtered{};
    PolicyJointRadians targets{};
    for (std::size_t j = 0; j < kPolicyActionCount; ++j) {
        if (!std::isfinite(action[j])) return std::nullopt;
        filtered[j] = state.action_map.filter_new * std::clamp(action[j], -1.0f, 1.0f) + keep * state.last_action[j];
        targets[j] = q0[j] + state.action_map.scale[j] * filtered[j];
        if (!std::isfinite(filtered[j]) || !std::isfinite(targets[j])) return std::nullopt;
    }
    state.last_action = filtered;
    return targets;
}

} // namespace bny
