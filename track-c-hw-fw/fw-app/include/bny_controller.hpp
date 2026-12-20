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

struct ControlResult {
    JointAngles q_target{};  // within cfg::kJointLimitRad; the neutral pose while the policy is unavailable
    bool policy_ran = false; // false: no weights, or the net rejected the observation
    float gait_frequency_hz = 0.0f;
    Radians gait_phase{};
    ControlTelemetry telemetry{};
};

// Measured joint state; without it the controller assumes the neutral pose at rest (no servo feedback yet).
struct JointFeedback {
    JointAngles position{};
    std::array<RadiansPerSecond, cfg::kActionCount> velocity{};
};

class Controller {
   public:
    // net may be null (no generated weights); neutral_pose is q0, also used as the measured pose until servos report.
    Controller(const bny_policy_i8_t* net, const JointAngles& neutral_pose);

    [[nodiscard]] ControlResult tick(const EstSnapshot& estimate,
                                     const Cmd& effective_command,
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
    PolicyObservation observation_{};
    bny_ctrl_state_t ctrl_{};
    bny_policy_pie_ctx_t pie_{};
};

} // namespace bny
