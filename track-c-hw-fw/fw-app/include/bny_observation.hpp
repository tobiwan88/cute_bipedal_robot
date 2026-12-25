#pragma once
// 45-dim base observation assembly. Layout: see bny_config.hpp. The one place where typed physical inputs are
// erased into the dimensionless float observation the policy consumes.
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include "bny_units.hpp"
#include <array>
#include <span>

namespace bny {

struct VelocityCommand {
    MetresPerSecond forward{};
    MetresPerSecond lateral{};
    RadiansPerSecond yaw_rate{};
};

struct ObservationInputs {
    GravityDirection gravity_direction{};
    AngularVelocity angular_velocity{};
    VelocityCommand velocity_command{};
    JointAngles joint_position{};
    JointAngles neutral_joint_position{};
    std::array<RadiansPerSecond, cfg::kActionCount> joint_velocity{};
    std::array<float, cfg::kActionCount> last_action{}; // dimensionless policy output
    Radians gait_phase{};
    Metres command_height_offset{};
    Metres command_bounce{};
};

// Writes every entry; joint_position - neutral_joint_position is computed here.
void assemble_observation(const ObservationInputs& inputs, std::span<float, cfg::kBaseObservationCount> observation);

} // namespace bny
