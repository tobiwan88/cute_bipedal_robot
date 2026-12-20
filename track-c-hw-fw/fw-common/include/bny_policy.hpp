#pragma once
// INT8 MLP policy: network description, observation history, action filter and the closed-loop step. The
// network is filled by the generated weights header (track-b-sim/export_esp32.py). Zero allocation.
#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <span>

namespace bny {

inline constexpr std::size_t kPolicyObservationCount = 45;
inline constexpr std::size_t kPolicyActionCount = 10;
inline constexpr std::size_t kMaxHistory = 4;
inline constexpr std::size_t kMaxStackedObservationCount = kPolicyObservationCount * kMaxHistory;
inline constexpr std::size_t kMaxLayers = 4;
inline constexpr std::size_t kMaxWidth = 180;
inline constexpr std::size_t kMaxStride = (kMaxWidth + 15) / 16 * 16;
static_assert(kMaxWidth == kMaxStackedObservationCount, "scratch width covers the max stacked observation");

using PolicyObservation = std::array<float, kPolicyObservationCount>;
using PolicyJointRadians = std::array<float, kPolicyActionCount>;

struct PolicyLayer {
    std::uint16_t in_dim;
    std::uint16_t out_dim;
    std::span<const std::int8_t> weights; // row-major symmetric INT8 [out_dim, stride], zero-padded columns
    std::span<const float> scale;         // per-output-row dequant scale
    std::span<const float> bias;
    std::uint16_t stride; // row pitch; 0 = in_dim. The exporter pads to 16 so PIE rows stay 16 B aligned.

    [[nodiscard]] constexpr std::size_t row_pitch() const {
        return stride ? stride : in_dim;
    }
};

struct PolicyNetwork {
    std::uint8_t num_layers;
    std::uint16_t obs_dim;
    std::uint16_t act_dim;
    std::span<const float> in_scale;  // optional column pre-scale (obs_rms invariance), empty if none
    std::span<const float> in_offset; // optional column offset, subtracted before in_scale, empty if none
    std::array<PolicyLayer, kMaxLayers> layers;

    // Dimensions chain, pointers are set and every size fits the scratch buffers.
    [[nodiscard]] bool valid() const;
    // Layer-0 input: (observation - in_offset) * in_scale. The exporter folds W0 * in_offset into the layer-0 bias, so
    // a near-constant column (gravity z ~ -1) no longer sets the per-tensor INT8 activation range.
    void prepare_input(std::span<const float> observation, std::span<float> input) const;
};

// q_target = q0 + scale * filtered action; filtered = filter_new * a + (1 - filter_new) * last.
struct ActionMap {
    std::array<float, kPolicyActionCount> scale{}; // rad per unit action
    float filter_new = 0.0f;                       // weight of the new action in the EMA

    bool operator==(const ActionMap&) const = default;
};

// Newest-first stacked observation matching bunny_env.ObsStack.
class ObservationStack {
   public:
    explicit ObservationStack(unsigned history = 1)
        : history_(static_cast<std::uint8_t>(std::clamp<unsigned>(history, 1, kMaxHistory))) {}

    [[nodiscard]] std::size_t history() const {
        return history_;
    }
    [[nodiscard]] std::size_t size() const {
        return history_ * kPolicyObservationCount;
    }
    [[nodiscard]] bool initialized() const {
        return initialized_;
    }
    [[nodiscard]] std::span<const float> values() const {
        return {buffer_.data(), size()};
    }

    std::span<const float> reset(const PolicyObservation& raw);
    // The first push fills the whole history.
    std::span<const float> push(const PolicyObservation& raw);

    bool operator==(const ObservationStack&) const = default;

   private:
    std::uint8_t history_;
    bool initialized_ = false;
    std::array<float, kMaxStackedObservationCount> buffer_{};
};

struct PolicyState {
    ObservationStack stack;
    std::array<float, kPolicyActionCount> last_action{};
    ActionMap action_map;

    PolicyState() = default;
    PolicyState(unsigned history, const ActionMap& map) : stack(history), action_map(map) {}
    PolicyState(unsigned history, const ActionMap& map, const PolicyObservation& first)
        : stack(history), action_map(map) {
        stack.reset(first);
    }

    // Forgets history and the action filter; keeps the history length and the action map.
    void reset() {
        *this = PolicyState(static_cast<unsigned>(stack.history()), action_map);
    }

    bool operator==(const PolicyState&) const = default;
};

// Clamps the raw action to [-1, 1], filters it into state.last_action and maps it to joint targets. A non-finite
// value leaves the state untouched.
[[nodiscard]] std::optional<PolicyJointRadians>
action_to_target(PolicyState& state, const PolicyJointRadians& action, const PolicyJointRadians& q0);

// One control step: stack push -> evaluate(net, observation, action) -> action_to_target. Invalid dimensions leave
// the state untouched; a numerical fault resets history and the action filter.
template <typename Evaluate>
[[nodiscard]] std::optional<PolicyJointRadians> policy_step(const PolicyNetwork& net,
                                                            PolicyState& state,
                                                            const PolicyObservation& raw_observation,
                                                            const PolicyJointRadians& q0,
                                                            Evaluate&& evaluate) {
    if (net.act_dim != kPolicyActionCount || net.obs_dim != state.stack.size() || !net.valid()) return std::nullopt;
    const auto observation = state.stack.push(raw_observation);
    PolicyJointRadians action{};
    if (evaluate(net, observation, std::span<float>(action))) {
        if (const auto target = action_to_target(state, action, q0)) return target;
    }
    state.reset();
    return std::nullopt;
}

} // namespace bny
