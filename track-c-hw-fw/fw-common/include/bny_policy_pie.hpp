#pragma once
// INT8 policy evaluation with per-layer activation quantization: each layer input is quantized to per-tensor
// symmetric INT8, the dot runs in exact INT32 (PIE s8.xacc when BNY_POLICY_HAS_PIE, portable otherwise), then
// dequantized in float before ELU/tanh.
#include "bny_policy.hpp"

namespace bny {

// Exact INT32 dot of two s8 rows; integer MAC is associative, so the PIE and portable versions are identical.
[[nodiscard]] std::int32_t dot_s8(const std::int8_t* a, const std::int8_t* b, std::uint32_t count);

class PieEvaluator {
   public:
    [[nodiscard]] bool evaluate(const PolicyNetwork& net, std::span<const float> observation, std::span<float> action);

    [[nodiscard]] std::optional<PolicyJointRadians> step(const PolicyNetwork& net,
                                                         PolicyState& state,
                                                         const PolicyObservation& raw_observation,
                                                         const PolicyJointRadians& q0) {
        return policy_step(net,
                           state,
                           raw_observation,
                           q0,
                           [this](const PolicyNetwork& network,
                                  std::span<const float> observation,
                                  std::span<float> action) { return evaluate(network, observation, action); });
    }

   private:
    std::array<std::array<float, kMaxWidth>, 2> activations_{}; // ping-pong, one row per layer
    std::array<std::int8_t, kMaxStride> quantized_{};           // quantized input of the current layer
};

} // namespace bny
