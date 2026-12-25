#include "bny_observation.hpp"
#include <cmath>

namespace bny {

void assemble_observation(const ObservationInputs& inputs, std::span<float, cfg::kBaseObservationCount> observation) {
    for (std::size_t i = 0; i < inputs.gravity_direction.value.size(); ++i) {
        observation[cfg::kObservationGravityDirectionIndex + i] = inputs.gravity_direction[i];
        observation[cfg::kObservationAngularVelocityIndex + i] = inputs.angular_velocity[i];
    }
    observation[cfg::kObservationVelocityCommandIndex] = inputs.velocity_command.forward.value;
    observation[cfg::kObservationVelocityCommandIndex + 1] = inputs.velocity_command.lateral.value;
    observation[cfg::kObservationVelocityCommandIndex + 2] = inputs.velocity_command.yaw_rate.value;
    for (std::size_t i = 0; i < inputs.joint_position.size(); ++i) {
        observation[cfg::kObservationJointPositionIndex + i] =
            (inputs.joint_position[i] - inputs.neutral_joint_position[i]).value;
        observation[cfg::kObservationJointVelocityIndex + i] = inputs.joint_velocity[i].value;
        observation[cfg::kObservationLastActionIndex + i] = inputs.last_action[i];
    }
    observation[cfg::kObservationGaitPhaseSineIndex] = std::sin(inputs.gait_phase.value);
    observation[cfg::kObservationGaitPhaseCosineIndex] = std::cos(inputs.gait_phase.value);
    observation[cfg::kObservationCommandHeightOffsetIndex] = inputs.command_height_offset.value;
    observation[cfg::kObservationCommandBounceIndex] = inputs.command_bounce.value;
    observation[cfg::kObservationSpareIndex] = 0.0f; // spare slots 43/44
    observation[cfg::kObservationSpareIndex + 1] = 0.0f;
}

} // namespace bny
