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
