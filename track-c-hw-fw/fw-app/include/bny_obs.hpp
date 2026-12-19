#pragma once
// 45-dim base observation assembly (pure function). Layout: see bny_config.hpp.
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include <array>
#include <span>

namespace bny {

inline constexpr int kObservationGravityDirectionIndex = 0;
inline constexpr int kObservationAngularVelocityIndex = 3;
inline constexpr int kObservationGaitPhaseSineIndex = 39;
inline constexpr int kObservationGaitPhaseCosineIndex = 40;
inline constexpr int kObservationCommandBounceIndex = 42;

struct ObsInputs {
    Vec3 gravity_direction{};
    Vec3 angular_velocity{};
    Vec3 velocity_command{};
    std::array<float, cfg::kActionCount> joint_position{};
    std::array<float, cfg::kActionCount> neutral_joint_position{};
    std::array<float, cfg::kActionCount> joint_velocity{};
    std::array<float, cfg::kActionCount> last_action{};
    float gait_phase = 0.0f;
    float command_height_offset = 0.0f;
    float command_bounce = 0.0f;
};

// Writes all entries; joint_position - neutral_joint_position computed here.
void assemble_obs(const ObsInputs& inputs, std::span<float, cfg::kBaseObservationCount> observation);

} // namespace bny
