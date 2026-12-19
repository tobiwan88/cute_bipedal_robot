#include "control_task.hpp"

#include "bny_caps.hpp"
#include "bny_log.hpp"
#include "bny_obs.hpp"
#include "bny_weights.hpp" // bny_weights_i8()/bny_weights_q0() (nullptr when no generated weights)
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <numbers>

static const char* TAG = "ctrl"; // log module tag

namespace bnyfw {
namespace {

constexpr float kTwoPi = 2.0f * std::numbers::pi_v<float>;
constexpr float kRadToCdeg = 18000.0f / std::numbers::pi_v<float>;        // rad -> centidegrees
constexpr uint32_t kCtrlPeriodMs = 1000u / (uint32_t)bny::cfg::kPolicyHz; // 50 Hz loop = 20 ms

} // namespace

CtrlTask::CtrlTask(bny::CmdState& cmd, SharedState& shared, TelemetrySink& telem)
    : cmd_(cmd), shared_(shared), telem_(telem) {}

void CtrlTask::start() {
    if (!detail::start_pinned_task("ctrl", &detail::task_trampoline<CtrlTask>, this, 8192, 5, bny_pins::kCoreControl))
        BNY_LOGE(TAG, "task create failed");
}

// The policy output is computed and discarded: NO torque enable, NO servo
// writes of any kind (hardware gate, SERVO_EN stays low). Telem fields in
// SharedState are updated here; the BLE notify (10 Hz) is the only sender.
void CtrlTask::run() {
    // Neutral q0: generated weights when present (bny_weights accessors,
    // nullptr when the generated header was absent at build time), else cfg
    // neutral (hip_pitch/knee/ankle from kNeutralDeg, yaw/roll zero), per leg.
    // PIE-vs-C backend selection is the single ActiveCtx type (kHasPie, R3).
    const bny_policy_i8_t* net = bny_weights_i8();
    if (net) {
        if (const float* gen_q0 = bny_weights_q0()) std::copy_n(gen_q0, bny::cfg::kActionCount, q0_.begin());
        policy_ok_ = bny::make_policy(policy_, pctx_, net, bny::cfg::kDefaultHistoryLength, nullptr);
        if (!policy_ok_) {
            BNY_LOGW(TAG, "i8 policy init failed (step will stub)");
        }
    } else {
        for (int leg = 0; leg < 2; ++leg) {
            const int base = leg * 5; // hip_yaw, hip_roll, hip_pitch, knee, ankle
            q0_[(size_t)base + 2] = bny::cfg::kNeutralDeg[0];
            q0_[(size_t)base + 3] = bny::cfg::kNeutralDeg[1];
            q0_[(size_t)base + 4] = bny::cfg::kNeutralDeg[2];
        }
        BNY_LOGW(TAG, "no generated weights, policy stub-log only");
    }

    uint32_t tick = 0;
    int64_t prev_us = esp_timer_get_time();
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        const int64_t iter_us = esp_timer_get_time();
        const bny::Seconds dt_s{static_cast<float>(iter_us - prev_us) / 1.0e6f};
        prev_us = iter_us;

        // Estimator snapshot from ImuTask (R2). seq==0 = IMU never answered;
        // the snapshot then still carries the est_init placeholder gravity and
        // zero gyro, so it is used as-is (same degrade-gracefully behavior as
        // the pre-R2 zero-sample est_update path).
        const EstSnapshot snap = shared_.copy_est_snapshot();

        // One effective-command snapshot per tick: gait phase, obs vel slots
        // and telem mode all derive from this same Cmd.
        const bny::Cmd eff = cmd_.effective(now_milliseconds());
        // Gait phase: fixed 2 Hz while walking with nonzero vx/vy, else held.
        if (eff.mode == bny::Mode::Walk && (!eff.forward_speed.is_zero() || !eff.lateral_speed.is_zero())) {
            gait_phase_ = gait_phase_ + bny::Radians{kTwoPi * 2.0f * dt_s.value};
            if (gait_phase_.value > kTwoPi) gait_phase_ = bny::Radians{gait_phase_.value - kTwoPi};
        }

        bny::ObsInputs in{};
        in.gravity_direction = snap.gravity_direction;
        in.angular_velocity = snap.angular_velocity;
        for (int i = 0; i < bny::cfg::kActionCount; ++i) {
            in.joint_position[(size_t)i] = bny::Radians{q0_[(size_t)i]}; // no servo feedback yet: q == q0 neutral
            in.neutral_joint_position[(size_t)i] = bny::Radians{q0_[(size_t)i]};
            in.joint_velocity[(size_t)i] = bny::RadiansPerSecond{0.0f};
            in.last_action[(size_t)i] = pctx_.ctrl.last_act[i]; // previous step's filtered action (0 until net binds)
        }
        in.gait_phase = gait_phase_;

        const int64_t step_t0 = esp_timer_get_time();
        std::array<float, bny::cfg::kBaseObservationCount> obs{};
        bny::assemble_obs(in, obs);
        // Assemble first, then overwrite vel-cmd + dh slots from the same snapshot.
        const bny::Mode mode = bny::CmdState::fill_velocity_command(eff, obs);
        std::array<float, bny::cfg::kActionCount> q_target{};
        bool step_ok = false;
        if (policy_ok_) {
            step_ok = policy_.step(obs, q0_, q_target);
        } // without generated weights policy_ok_ stays false: step is a stub (logged once at startup)
        (void)q_target; // computed only, never sent to the servo buses
        (void)step_ok;
        const float step_us = static_cast<float>(esp_timer_get_time() - step_t0);
        step_avg_us_ = tick == 0 ? step_us : step_avg_us_ + 0.1f * (step_us - step_avg_us_);

        // Telem fields from this tick (snapshot gravity/gyro, placeholder at seq==0).
        const bny::GravityDirection& gravity = snap.gravity_direction;
        const float gnorm_xz = std::sqrt(gravity[0] * gravity[0] + gravity[2] * gravity[2]);
        const float gnorm_yz = std::sqrt(gravity[1] * gravity[1] + gravity[2] * gravity[2]);
        shared_.set_ctrl_telem(CtrlTelem{
            .mode = bny::mode_to_wire(mode),
            .pitch_cdeg = bny::Centidegrees{bny::saturating_int16(std::atan2(-gravity[0], gnorm_yz) * kRadToCdeg)},
            .roll_cdeg = bny::Centidegrees{bny::saturating_int16(std::atan2(gravity[1], gnorm_xz) * kRadToCdeg)},
            .yaw_rate = bny::MilliradiansPerSecond{bny::saturating_int16(snap.angular_velocity[2] * 1000.0f)},
            .fallen = snap.initialized && gravity[2] > -0.5f});

        ++tick;
        if (tick % (uint32_t)bny::cfg::kPolicyHz == 0) { // 1 Hz log at the policy rate
            BNY_LOGI(TAG, "ctrl step avg %u us, mode=%d", (unsigned)step_avg_us_, (int)mode);
        }
        if (tick % (uint32_t)(bny::cfg::kPolicyHz / 10) == 0) { // 10 Hz telemetry notify (conn check in BleService)
            telem_.notify_telem();
        }
        if (xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(kCtrlPeriodMs)) == pdFALSE) {
            shared_.inc_loop_overrun();
        }
    }
}

} // namespace bnyfw
