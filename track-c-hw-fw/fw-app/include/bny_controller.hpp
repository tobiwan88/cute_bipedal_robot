#pragma once
// One 50 Hz control tick: estimate + effective command -> gait phase -> observation -> policy -> joint targets
// and telemetry. Compute only; nothing here touches a bus.
#include "bny_command.hpp"
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include "bny_policy.hpp"
#include "bny_policy_pie.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <span>
#include <string_view>

namespace bny {

// Computing telemetry costs two atan2; decimated callers skip it on ticks they do not publish.
enum class TelemetryUse { Skip, Publish };

struct ControlTelemetry {
    Mode mode = Mode::Stand;
    Centidegrees pitch{};
    Centidegrees roll{};
    MilliradiansPerSecond yaw_rate{};
    bool fallen = false;

    bool operator==(const ControlTelemetry&) const = default;
};

// Every outcome inhibits physical output. Successful inference yields dry-run targets only.
enum class MotionBlock {
    Command,
    Estop,
    Estimate,
    Fallen,
    Timing,
    Policy,
    MissingFeedback,
    StaleFeedback,
    InvalidFeedback,
    HardwareLock
};

constexpr std::string_view to_string(MotionBlock block) {
    switch (block) {
    case MotionBlock::Command:
        return "command";
    case MotionBlock::Estop:
        return "estop";
    case MotionBlock::Estimate:
        return "estimate";
    case MotionBlock::Fallen:
        return "fallen";
    case MotionBlock::Timing:
        return "timing";
    case MotionBlock::Policy:
        return "policy";
    case MotionBlock::MissingFeedback:
        return "no-feedback";
    case MotionBlock::StaleFeedback:
        return "stale-feedback";
    case MotionBlock::InvalidFeedback:
        return "invalid-feedback";
    case MotionBlock::HardwareLock:
        return "hardware-lock";
    }
    return "unknown";
}

struct ControlResult {
    static constexpr bool output_allowed = false;
    MotionBlock blocked_by = MotionBlock::Command;
    JointAngles q_target{}; // within cfg::kJointLimitRad; the neutral pose while the policy is unavailable
    bool policy_ran = false;
    float gait_frequency_hz = 0.0f;
    Radians gait_phase{};
    ControlTelemetry telemetry{};
};

// Measured joint state; without it the controller assumes the neutral pose at rest (no servo feedback yet).
struct JointFeedback {
    JointAngles position{};
    std::array<RadiansPerSecond, cfg::kActionCount> velocity{};
    std::optional<Milliseconds> sampled_at{};
};

class Controller {
   public:
    // Without a valid network (no generated weights) the controller holds the neutral pose; neutral_pose is q0,
    // also used as the measured pose until servos report.
    Controller(std::optional<PolicyNetwork> net, const JointAngles& neutral_pose);

    [[nodiscard]] bool policy_available() const {
        return net_.has_value();
    }

    [[nodiscard]] ControlResult tick(const EstimateSnapshot& estimate,
                                     const CommandSnapshot& command,
                                     Seconds dt,
                                     const std::optional<JointFeedback>& joints = std::nullopt,
                                     TelemetryUse telemetry_use = TelemetryUse::Publish);

    [[nodiscard]] std::span<const float, cfg::kBaseObservationCount> observation() const {
        return observation_;
    }

    [[nodiscard]] std::span<const float> stacked_observation() const {
        return ctrl_.stack.values();
    }

   private:
    std::optional<PolicyNetwork> net_;
    JointAngles neutral_pose_;
    PolicyJointRadians neutral_radians_{};
    Radians gait_phase_{};
    bool fall_latched_ = false;
    std::optional<Milliseconds> first_fall_;
    PolicyObservation observation_{};
    PolicyState ctrl_{cfg::kDefaultHistoryLength, cfg::kActionMap};
    PieEvaluator pie_;
};

} // namespace bny
