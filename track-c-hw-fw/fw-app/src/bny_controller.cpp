#include "bny_controller.hpp"
#include "bny_gait.hpp"
#include "bny_obs.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace bny {
namespace {

constexpr float kCentidegreesPerRadian = 18000.0f / std::numbers::pi_v<float>;
constexpr float kFallenGravityZ = -0.5f; // body z-axis tilted past 60 degrees from upright

ControlTelemetry make_telemetry(const EstSnapshot& estimate, Mode mode) {
    const GravityDirection& g = estimate.gravity_direction;
    const float norm_xz = std::hypot(g[0], g[2]);
    const float norm_yz = std::hypot(g[1], g[2]);
    return ControlTelemetry{.mode = mode_to_wire(mode),
                            .pitch =
                                Centidegrees{saturating_int16(std::atan2(-g[0], norm_yz) * kCentidegreesPerRadian)},
                            .roll = Centidegrees{saturating_int16(std::atan2(g[1], norm_xz) * kCentidegreesPerRadian)},
                            .yaw_rate = MilliradiansPerSecond{saturating_int16(estimate.angular_velocity[2] * 1000.0f)},
                            .fallen = estimate.initialized && g[2] > kFallenGravityZ};
}

} // namespace

Controller::Controller(const bny_policy_i8_t* net, const JointAngles& neutral_pose)
    : net_(net), neutral_pose_(neutral_pose) {
    std::ranges::transform(neutral_pose_, neutral_radians_.begin(), &Radians::value);
    bny_ctrl_init(&ctrl_, cfg::kDefaultHistoryLength, &cfg::kActionMap, nullptr);
}

ControlResult Controller::tick(const EstSnapshot& estimate,
                               const Cmd& effective_command,
                               Seconds dt,
                               const JointFeedback* joints,
                               bool include_telemetry) {
    ControlResult result;
    result.gait_frequency_hz = gait_frequency_hz(effective_command);
    if (!(result.gait_frequency_hz > 0.0f)) gait_phase_ = Radians{0.0f}; // the sim restarts the clock when it stops
    result.gait_phase = gait_phase_;

    ObsInputs inputs;
    inputs.gravity_direction = estimate.gravity_direction;
    inputs.angular_velocity = estimate.angular_velocity;
    const bool in_place = effective_command.mode == Mode::Squat || effective_command.mode == Mode::Bounce;
    if (!in_place)
        inputs.velocity_command = {metres_per_second(effective_command.forward_speed),
                                   metres_per_second(effective_command.lateral_speed),
                                   radians_per_second(effective_command.yaw_rate)};
    inputs.joint_position = joints ? joints->position : neutral_pose_;
    if (joints) inputs.joint_velocity = joints->velocity;
    inputs.neutral_joint_position = neutral_pose_;
    std::copy(ctrl_.last_act, ctrl_.last_act + cfg::kActionCount, inputs.last_action.begin());
    inputs.gait_phase = gait_phase_;
    if (effective_command.mode == Mode::Squat) inputs.command_height_offset = Metres{cfg::kSquatHeightMetres};
    if (effective_command.mode == Mode::Bounce) inputs.command_bounce = cfg::kBounceAmplitudeMetres;
    assemble_obs(inputs, observation_);

    const auto target = net_ ? policy_step(*net_, pie_, ctrl_, observation_, neutral_radians_) : std::nullopt;
    result.policy_ran = target.has_value();
    const auto& q_target = target ? *target : neutral_radians_;
    for (std::size_t i = 0; i < q_target.size(); ++i)
        result.q_target[i] = Radians{std::clamp(q_target[i], cfg::kJointLimitRad[i][0], cfg::kJointLimitRad[i][1])};

    gait_phase_ = advance_gait_phase(gait_phase_, result.gait_frequency_hz, dt); // the sim steps the clock after obs
    if (include_telemetry) result.telemetry = make_telemetry(estimate, effective_command.mode);
    return result;
}

} // namespace bny
