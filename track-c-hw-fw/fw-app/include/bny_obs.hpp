#pragma once
// 45-dim base observation assembly. Layout: see bny_config.hpp. The one place where typed physical inputs are
// erased into the dimensionless float observation the policy consumes.
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include "bny_units.hpp"
#include <array>
#include <span>

namespace bny {

inline constexpr int kObservationGravityDirectionIndex = 0;
inline constexpr int kObservationAngularVelocityIndex = 3;
inline constexpr int kObservationGaitPhaseSineIndex = 39;
inline constexpr int kObservationGaitPhaseCosineIndex = 40;
inline constexpr int kObservationCommandBounceIndex = 42;

struct ObsInputs {
    GravityDirection gravity_direction{};
    AngularVelocity angular_velocity{};
    // Mixed units (m/s, m/s, rad/s), erased by the caller.
    std::array<float, 3> velocity_command{};
    JointAngles joint_position{};
    JointAngles neutral_joint_position{};
    std::array<RadiansPerSecond, cfg::kActionCount> joint_velocity{};
    std::array<float, cfg::kActionCount> last_action{}; // dimensionless policy output
    Radians gait_phase{};
    Metres command_height_offset{};
    float command_bounce = 0.0f; // dimensionless
};

// Writes every entry; joint_position - neutral_joint_position is computed here.
void assemble_obs(const ObsInputs& inputs, std::span<float, cfg::kBaseObservationCount> observation);

} // namespace bny
