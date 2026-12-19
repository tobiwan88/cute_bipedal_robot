#include "control_task.hpp"

#include "bench_task.hpp" // generated_i8_net()/generated_q0_rad() (sole generated-header TU is bench_task.cpp)
#include "bny_caps.hpp"
#include "bny_obs.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include <cmath>
#include <cstdint>

static const char* TAG = "bunny";

namespace bnyfw {
namespace {

uint8_t telem_mode_of(bny::Mode m) {
    switch (m) {
    case bny::Mode::Walk:
        return BNY_MODE_WALK;
    case bny::Mode::Sit:
        return BNY_MODE_SIT;
    case bny::Mode::Estop:
        return BNY_MODE_ESTOP;
    case bny::Mode::Stand:
    case bny::Mode::Squat: // squat is a stance variant, bny_mode has no squat
        return BNY_MODE_STAND;
    }
    return BNY_MODE_STAND;
}

} // namespace

CtrlTask::CtrlTask(bny::CmdState& cmd, SharedState& shared, BleService& ble) : cmd_(cmd), shared_(shared), ble_(ble) {}

void CtrlTask::start() {
    if (xTaskCreatePinnedToCore(&CtrlTask::task_entry, "ctrl", 8192, this, 5, nullptr, bny_pins::kCoreControl) !=
        pdPASS)
        ESP_LOGE(TAG, "ctrl: task create failed");
}

void CtrlTask::task_entry(void* arg) {
    auto* self = static_cast<CtrlTask*>(arg);
    if (self) self->run();
}

// The policy output is computed and discarded: NO torque enable, NO servo
// writes of any kind (hardware gate, SERVO_EN stays low). Telem fields in
// SharedState are updated here; the BLE notify (10 Hz) is the only sender.
void CtrlTask::run() {
    // Neutral q0: generated bench header when present, else cfg neutral
    // (hip_pitch/knee/ankle from kNeutralDeg, yaw/roll zero), per leg.
    // Selection is by bny_caps constexpr; the generated arrays come from
    // bench_task.cpp accessors (the only TU including the generated header).
    if constexpr (bny_caps::kHasI8Weights) {
        const float* gen_q0 = generated_q0_rad();
        if (gen_q0) {
            for (int i = 0; i < bny::cfg::kAct; ++i)
                q0_[i] = gen_q0[i];
        }
        if constexpr (bny_caps::kHasPie) {
            policy_ok_ =
                bny::make_i8_pie_policy(policy_, piectx_, generated_i8_net(), bny::cfg::kHistoryDefault, nullptr);
        } else {
            policy_ok_ = bny::make_i8_policy(policy_, ictx_, generated_i8_net(), bny::cfg::kHistoryDefault, nullptr);
        }
        if (!policy_ok_) {
            ESP_LOGW(TAG, "ctrl: i8 policy init failed (step will stub)");
        }
    } else {
        static const float kQ0[10] = {0.0f,
                                      0.0f,
                                      bny::cfg::kNeutralDeg[0],
                                      bny::cfg::kNeutralDeg[1],
                                      bny::cfg::kNeutralDeg[2],
                                      0.0f,
                                      0.0f,
                                      bny::cfg::kNeutralDeg[0],
                                      bny::cfg::kNeutralDeg[1],
                                      bny::cfg::kNeutralDeg[2]};
        for (int i = 0; i < bny::cfg::kAct; ++i)
            q0_[i] = kQ0[i];
        ESP_LOGW(TAG, "ctrl: no bench weights header, policy stub-log only");
    }

    uint32_t tick = 0;
    int64_t prev_us = esp_timer_get_time();
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        const int64_t iter_us = esp_timer_get_time();
        const float dt_s = (float)(iter_us - prev_us) / 1.0e6f;
        prev_us = iter_us;
        const uint32_t t_ms = now_ms();

        // Estimator snapshot from ImuTask (R2). seq==0 = IMU never answered:
        // substitute the est_init placeholder gravity, same degrade-gracefully
        // behavior as the pre-R2 zero-sample est_update path (gyro stays zero).
        const EstSnapshot snap = shared_.copy_est_snapshot();
        float gravity[3] = {0.0f, 0.0f, -1.0f};
        float gyro[3] = {0.0f, 0.0f, 0.0f};
        if (snap.seq != 0) {
            for (int i = 0; i < 3; ++i) {
                gravity[i] = snap.gravity[i];
                gyro[i] = snap.gyro[i];
            }
        }

        // Gait phase: fixed 2 Hz while walking with nonzero vx/vy, else held.
        const bny::Cmd eff = cmd_.effective(t_ms);
        if (eff.mode == bny::Mode::Walk && (eff.vx_mm_s != 0 || eff.vy_mm_s != 0)) {
            gait_phase_ += 6.28318531f * 2.0f * dt_s;
            if (gait_phase_ > 6.28318531f) gait_phase_ -= 6.28318531f;
        }

        bny::ObsInputs in{};
        for (int i = 0; i < 3; ++i) {
            in.gravity[i] = gravity[i];
            in.gyro[i] = gyro[i];
        }
        for (int i = 0; i < bny::cfg::kAct; ++i) {
            in.q[i] = q0_[i]; // no servo feedback yet: q == q0 neutral
            in.q0[i] = q0_[i];
            in.qd[i] = 0.0f;
            if constexpr (bny_caps::kHasI8Weights) {
                if constexpr (bny_caps::kHasPie) {
                    in.last_act[i] = piectx_.ctrl.last_act[i]; // previous step's filtered action
                } else {
                    in.last_act[i] = ictx_.ctrl.last_act[i];
                }
            }
        }
        in.gait_phase = gait_phase_;

        const int64_t step_t0 = esp_timer_get_time();
        float obs[bny::cfg::kObsBase] = {};
        bny::assemble_obs(in, obs);
        // Assemble first, then let CmdState overwrite vel-cmd + dh slots.
        const bny::Mode mode = cmd_.fill_vel_cmd(t_ms, obs);
        float q_target[bny::cfg::kAct] = {};
        bool step_ok = false;
        if constexpr (bny_caps::kHasI8Weights) {
            if (policy_ok_) {
                step_ok = policy_.step(policy_.ctx, obs, q0_, q_target);
            }
        } // without the bench header the step is a stub (logged once at startup)
        (void)q_target; // computed only, never sent to the servo buses
        (void)step_ok;
        const float step_us = (float)(esp_timer_get_time() - step_t0);
        step_avg_us_ = tick == 0 ? step_us : step_avg_us_ + 0.1f * (step_us - step_avg_us_);

        // Telem fields from this tick (snapshot gravity/gyro, placeholder at seq==0).
        shared_.telem_mode = telem_mode_of(mode);
        const float gnorm_xz = std::sqrt(gravity[0] * gravity[0] + gravity[2] * gravity[2]);
        const float gnorm_yz = std::sqrt(gravity[1] * gravity[1] + gravity[2] * gravity[2]);
        shared_.telem_pitch_cdeg = clamp_i16(std::atan2(-gravity[0], gnorm_yz) * 5729.578f); // rad -> cdeg
        shared_.telem_roll_cdeg = clamp_i16(std::atan2(gravity[1], gnorm_xz) * 5729.578f);
        shared_.telem_yaw_rate_mrad_s = clamp_i16(gyro[2] * 1000.0f);
        shared_.telem_fall_flag = (snap.initialized && gravity[2] > -0.5f) ? 1 : 0;

        ++tick;
        if (tick % 50 == 0) { // 1 Hz at 50 Hz
            ESP_LOGI(TAG, "ctrl step avg %u us, mode=%d", (unsigned)step_avg_us_, (int)mode);
        }
        if (tick % 5 == 0) { // 10 Hz telemetry notify (BLE conn check inside BleService)
            ble_.notify_telem();
        }
        if (xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(20)) == pdFALSE) {
            if (shared_.loop_overruns < 0xFFFF) shared_.loop_overruns = (uint16_t)(shared_.loop_overruns + 1);
        }
    }
}

} // namespace bnyfw
