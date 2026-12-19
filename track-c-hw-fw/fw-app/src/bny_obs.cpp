#include "bny_obs.hpp"
#include <cmath>

namespace bny {

void assemble_obs(const ObsInputs& inputs, std::span<float, cfg::kBaseObservationCount> observation) {
    for (int i = 0; i < 3; ++i) {
        observation[kObservationGravityDirectionIndex + i] = inputs.gravity_direction[(size_t)i];
        observation[kObservationAngularVelocityIndex + i] = inputs.angular_velocity[(size_t)i];
        observation[cfg::kObservationVelocityCommandIndex + i] = inputs.velocity_command[(size_t)i];
    }
    for (int i = 0; i < cfg::kActionCount; ++i) {
        observation[cfg::kObservationJointPositionIndex + i] =
            (inputs.joint_position[(size_t)i] - inputs.neutral_joint_position[(size_t)i]).value;
        observation[cfg::kObservationJointVelocityIndex + i] = inputs.joint_velocity[(size_t)i].value;
        observation[cfg::kObservationLastActionIndex + i] = inputs.last_action[(size_t)i];
    }
    observation[kObservationGaitPhaseSineIndex] = std::sin(inputs.gait_phase.value);
    observation[kObservationGaitPhaseCosineIndex] = std::cos(inputs.gait_phase.value);
    observation[cfg::kObservationCommandHeightOffsetIndex] = inputs.command_height_offset.value;
    observation[kObservationCommandBounceIndex] = inputs.command_bounce;
    observation[cfg::kBaseObservationCount - 2] = 0.0f; // spare slots 43/44
    observation[cfg::kBaseObservationCount - 1] = 0.0f;
}

} // namespace bny
