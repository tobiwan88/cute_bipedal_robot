#include "shared_state.hpp"

#include "freertos/task.h"

namespace bnyfw {

void SharedState::publish_imu(const lsm_state_t& s) {
    taskENTER_CRITICAL(&mux_);
    imu_ = s;
    taskEXIT_CRITICAL(&mux_);
}

lsm_state_t SharedState::copy_imu() const {
    lsm_state_t s{};
    taskENTER_CRITICAL(&mux_);
    s = imu_;
    taskEXIT_CRITICAL(&mux_);
    return s;
}

void SharedState::publish_ina(const ina_state_t& s) {
    taskENTER_CRITICAL(&mux_);
    ina_ = s;
    taskEXIT_CRITICAL(&mux_);
}

ina_state_t SharedState::copy_ina() const {
    ina_state_t s{};
    taskENTER_CRITICAL(&mux_);
    s = ina_;
    taskEXIT_CRITICAL(&mux_);
    return s;
}

void SharedState::init_est_snapshot(const float gravity[3], bool initialized) {
    est_version_.fetch_add(1, std::memory_order_acq_rel); // -> odd: write in progress
    for (int i = 0; i < 3; ++i) {
        est_.gravity[i] = gravity[i]; // seq stays 0: no sample consumed yet
        est_.gyro[i] = 0.0f;
        est_.acc[i] = 0.0f;
    }
    est_.seq = 0;
    est_.initialized = initialized;
    est_version_.fetch_add(1, std::memory_order_release); // -> even: snapshot visible
}

void SharedState::publish_est_snapshot(const float gravity[3],
                                       const float gyro[3],
                                       const float acc[3],
                                       bool initialized) {
    est_version_.fetch_add(1, std::memory_order_acq_rel); // -> odd: write in progress
    for (int i = 0; i < 3; ++i) {
        est_.gravity[i] = gravity[i];
        est_.gyro[i] = gyro[i];
        est_.acc[i] = acc[i];
    }
    est_.seq += 1;
    est_.initialized = initialized;
    est_version_.fetch_add(1, std::memory_order_release); // -> even: snapshot visible
}

EstSnapshot SharedState::copy_est_snapshot() const {
    EstSnapshot snap{};
    uint32_t version = 0;
    do {
        version = est_version_.load(std::memory_order_acquire);
        if (version & 1u) continue; // writer mid-publish: spin (writes are brief, 1 kHz max)
        snap = est_;
        std::atomic_thread_fence(std::memory_order_acquire); // field loads stay before the recheck
    } while (est_version_.load(std::memory_order_acquire) != version);
    return snap;
}

bny_telem_t SharedState::build_telem() {
    bny_telem_t t{};
    t.pitch_cdeg = telem_pitch_cdeg;
    t.roll_cdeg = telem_roll_cdeg;
    t.yaw_rate_mrad_s = telem_yaw_rate_mrad_s;
    const ina_state_t ina = copy_ina();
    if (ina.ok) { // battery/current stay 0 until the INA226 answers
        const float mv = ina.bus_v * 1000.0f;
        t.battery_mv = (uint16_t)(mv > 65535.0f ? 65535.0f : (mv < 0.0f ? 0.0f : mv));
        t.current_ma = clamp_i16(ina.current_a * 1000.0f);
    }
    t.fall_flag = telem_fall_flag;
    t.robot_state = telem_mode;
    t.max_servo_temp_c = 0; // ping-only bus task: no temperature reads yet
    t.servo_fault_mask = servo_fault_mask;
    t.uptime_ms = now_ms();
    t.loop_overruns = loop_overruns;
    return t;
}

} // namespace bnyfw
