#include "bny_cmd.hpp"

namespace bny {

Mode CmdState::fill_velocity_command(const Cmd& effective_command,
                                     std::span<float, cfg::kBaseObservationCount> observation) {
    const int velocity = cfg::kObservationVelocityCommandIndex;
    observation[(size_t)velocity + 0] = metres_per_second(effective_command.forward_speed);
    observation[(size_t)velocity + 1] = metres_per_second(effective_command.lateral_speed);
    observation[(size_t)velocity + 2] = radians_per_second(effective_command.yaw_rate);
    observation[cfg::kObservationCommandHeightOffsetIndex] =
        (effective_command.mode == Mode::Squat) ? cfg::kSquatHeightOffset : 0.0f; // metres, erased into obs
    return effective_command.mode;
}

} // namespace bny
