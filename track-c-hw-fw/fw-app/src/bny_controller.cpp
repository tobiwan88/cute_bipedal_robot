#include "bny_controller.hpp"
#include "bny_gait.hpp"
#include "bny_observation.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace bny {
namespace {

constexpr float kCentidegreesPerRadian = 18000.0f / std::numbers::pi_v<float>;
constexpr float kFallenGravityZ = -0.5f; // body z-axis tilted past 60 degrees from upright

ControlTelemetry make_telemetry(const EstimateSnapshot& estimate, Mode mode) {
    const GravityDirection& g = estimate.gravity_direction;
    const float norm_xz = std::hypot(g[0], g[2]);
    const float norm_yz = std::hypot(g[1], g[2]);
    return ControlTelemetry{
        .mode = mode,
        .pitch = Centidegrees{saturating_int16(std::atan2(-g[0], norm_yz) * kCentidegreesPerRadian)},
        .roll = Centidegrees{saturating_int16(std::atan2(g[1], norm_xz) * kCentidegreesPerRadian)},
        .yaw_rate = MilliradiansPerSecond{saturating_int16(estimate.angular_velocity[2] * 1000.0f)}};
}

} // namespace

Controller::Controller(std::optional<PolicyNetwork> net, const JointAngles& neutral_pose)
    : net_(net), neutral_pose_(neutral_pose) {
    if (net_ && !net_->valid()) net_.reset();
    if (!cfg::within_joint_limits(neutral_pose_)) {
        net_.reset();
        neutral_pose_ = cfg::kNeutralPose;
    }
    std::ranges::transform(neutral_pose_, neutral_radians_.begin(), &Radians::value);
}

ControlResult Controller::tick(const EstimateSnapshot& estimate,
                               const CommandSnapshot& command,
                               Seconds dt,
                               const std::optional<JointFeedback>& joints,
                               TelemetryUse telemetry_use) {
    ControlResult result;
    const auto& effective_command = command.effective;
    const auto finite = [](float x) { return std::isfinite(x); };
    const bool valid_estimate = estimate.initialized && estimate.sampled_at &&
                                elapsed_milliseconds(command.checked_at, *estimate.sampled_at) <= kMaxEstimateAge &&
                                std::ranges::all_of(estimate.gravity_direction.value, finite) &&
                                std::ranges::all_of(estimate.angular_velocity.value, finite);
    if (telemetry_use == TelemetryUse::Publish) {
        result.telemetry.mode = effective_command.mode;
        if (valid_estimate) result.telemetry = make_telemetry(estimate, effective_command.mode);
    }
    const auto reject = [&](MotionBlock reason) {
        gait_phase_ = {};
        observation_ = {};
        ctrl_.reset();
        return ControlResult{.blocked_by = reason, .q_target = neutral_pose_, .telemetry = result.telemetry};
    };
    // Stop immediately, latch only on a second distinct, consecutive tilted estimate.
    const bool tilted = valid_estimate && estimate.gravity_direction[2] > kFallenGravityZ;
    if (tilted && first_fall_ && *estimate.sampled_at > *first_fall_ &&
        elapsed_milliseconds(*estimate.sampled_at, *first_fall_) <= Milliseconds{2 * kMaxEstimateAge.value})
        fall_latched_ = true;
    first_fall_ = tilted ? estimate.sampled_at : std::nullopt;
    if (telemetry_use == TelemetryUse::Publish) result.telemetry.fallen = tilted || fall_latched_;
    if (effective_command.mode == Mode::Estop) return reject(MotionBlock::Estop); // CommandState keeps it latched
    if (tilted || fall_latched_) return reject(MotionBlock::Fallen);
    if (!command.fresh) return reject(MotionBlock::Command);
    if (!valid_estimate) return reject(MotionBlock::Estimate);
    if (joints &&
        (!joints->sampled_at || elapsed_milliseconds(command.checked_at, *joints->sampled_at) > kMaxEstimateAge))
        return reject(MotionBlock::StaleFeedback);
    if (joints && (!cfg::within_joint_limits(joints->position) ||
                   !std::ranges::all_of(joints->velocity, [](RadiansPerSecond v) { return std::isfinite(v.value); })))
        return reject(MotionBlock::InvalidFeedback);
    constexpr float max_dt = 2.0f / cfg::kPolicyHz; // a missed full cycle breaks continuity
    if (!(dt.value > 0.0f && dt.value <= max_dt)) return reject(MotionBlock::Timing);
    if (!net_) return reject(MotionBlock::Policy);

    result.gait_frequency_hz = gait_frequency_hz(effective_command);
    if (!(result.gait_frequency_hz > 0.0f)) gait_phase_ = Radians{0.0f}; // the sim restarts the clock when it stops
    result.gait_phase = gait_phase_;

    ObservationInputs inputs;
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
    std::ranges::copy(ctrl_.last_action, inputs.last_action.begin());
    inputs.gait_phase = gait_phase_;
    if (effective_command.mode == Mode::Squat) inputs.command_height_offset = Metres{cfg::kSquatHeightMetres};
    if (effective_command.mode == Mode::Bounce) inputs.command_bounce = Metres{cfg::kBounceAmplitudeMetres};
    assemble_observation(inputs, observation_);

    if (!std::ranges::all_of(observation_, finite)) return reject(MotionBlock::Policy);
    const auto target = pie_.step(*net_, ctrl_, observation_, neutral_radians_);
    if (!target) return reject(MotionBlock::Policy);
    for (std::size_t i = 0; i < target->size(); ++i)
        result.q_target[i] = Radians{std::clamp((*target)[i], cfg::kJointLimitRad[i][0], cfg::kJointLimitRad[i][1])};

    gait_phase_ = advance_gait_phase(gait_phase_, result.gait_frequency_hz, dt);
    if (!finite(gait_phase_.value)) return reject(MotionBlock::Policy);
    result.policy_ran = true;
    result.blocked_by = joints ? MotionBlock::HardwareLock : MotionBlock::MissingFeedback;
    return result;
}

} // namespace bny
