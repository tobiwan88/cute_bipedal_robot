#pragma once
// One 50 Hz control tick: estimate + effective command -> gait phase -> observation -> policy -> joint targets
// and telemetry. Compute only; nothing here touches a bus.
#include "bny_cmd.hpp"
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include "bny_policy.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstdint>
#include <optional>
#include <span>

namespace bny {

struct ControlTelemetry {
    uint8_t mode = BNY_MODE_STAND;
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

constexpr const char* block_name(MotionBlock block) {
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
    // net may be null (no generated weights); neutral_pose is q0, also used as the measured pose until servos report.
    Controller(const bny_policy_i8_t* net, const JointAngles& neutral_pose);

    [[nodiscard]] ControlResult tick(const EstSnapshot& estimate,
                                     const CmdSnapshot& command,
                                     Seconds dt,
                                     const JointFeedback* joints = nullptr,
                                     bool include_telemetry = true);

    [[nodiscard]] std::span<const float, cfg::kBaseObservationCount> observation() const {
        return observation_;
    }

    [[nodiscard]] std::span<const float> stacked_observation() const {
        return {ctrl_.stack.buf, ctrl_.stack.obs_dim};
    }

   private:
    const bny_policy_i8_t* net_;
    JointAngles neutral_pose_;
    PolicyJointRadians neutral_radians_{};
    Radians gait_phase_{};
    bool estop_latched_ = false;
    bool fall_latched_ = false;
    std::optional<Milliseconds> first_fall_;
    PolicyObservation observation_{};
    bny_ctrl_state_t ctrl_{};
    bny_policy_pie_ctx_t pie_{};
};

} // namespace bny
