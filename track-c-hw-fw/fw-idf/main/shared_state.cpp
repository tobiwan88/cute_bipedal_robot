#include "shared_state.hpp"

#include "freertos/task.h"

namespace bnyfw {
namespace {

// RAII portMUX guard for the short mailbox critical sections.
struct CriticalSection {
    explicit CriticalSection(portMUX_TYPE& mux) : mux_(mux) {
        taskENTER_CRITICAL(&mux_);
    }
    ~CriticalSection() {
        taskEXIT_CRITICAL(&mux_);
    }
    CriticalSection(const CriticalSection&) = delete;
    CriticalSection& operator=(const CriticalSection&) = delete;

   private:
    portMUX_TYPE& mux_;
};

} // namespace

void SharedState::publish_imu(const lsm_state_t& s) {
    const CriticalSection lock(mux_);
    imu_ = s;
}

lsm_state_t SharedState::copy_imu() const {
    lsm_state_t s{};
    {
        const CriticalSection lock(mux_);
        s = imu_;
    }
    return s;
}

void SharedState::publish_ina(const ina_state_t& s) {
    const CriticalSection lock(mux_);
    ina_ = s;
}

ina_state_t SharedState::copy_ina() const {
    ina_state_t s{};
    {
        const CriticalSection lock(mux_);
        s = ina_;
    }
    return s;
}

void SharedState::init_est_snapshot(const bny::Vec3& gravity_direction, bool initialized) {
    est_seq_ = 0;
    EstSnapshot snap{}; // seq stays 0: no sample consumed yet
    snap.gravity_direction = gravity_direction;
    snap.initialized = initialized;
    est_slot_.publish(snap);
}

void SharedState::publish_est_snapshot(const bny::Vec3& gravity_direction,
                                       const bny::Vec3& angular_velocity,
                                       const bny::Vec3& acceleration,
                                       bool initialized) {
    EstSnapshot snap{};
    snap.gravity_direction = gravity_direction;
    snap.angular_velocity = angular_velocity;
    snap.acceleration = acceleration;
    snap.seq = ++est_seq_;
    snap.initialized = initialized;
    est_slot_.publish(snap);
}

EstSnapshot SharedState::copy_est_snapshot() const {
    return est_slot_.load();
}

bny_telem_t SharedState::build_telem() const {
    bny_telem_t t{};
    t.pitch_cdeg = telem_pitch_cdeg_.load(std::memory_order_relaxed);
    t.roll_cdeg = telem_roll_cdeg_.load(std::memory_order_relaxed);
    t.yaw_rate_mrad_s = telem_yaw_rate_mrad_s_.load(std::memory_order_relaxed);
    const ina_state_t ina = copy_ina();
    if (ina.ok) { // battery/current stay 0 until the INA226 answers
        const float mv = ina.bus_v * 1000.0f;
        t.battery_mv = (uint16_t)(mv > 65535.0f ? 65535.0f : (mv < 0.0f ? 0.0f : mv));
        t.current_ma = clamp_i16(ina.current_a * 1000.0f);
    }
    t.fall_flag = telem_fall_flag_.load(std::memory_order_relaxed);
    t.robot_state = telem_mode_.load(std::memory_order_relaxed);
    t.max_servo_temp_c = 0; // ping-only bus task: no temperature reads yet
    t.servo_fault_mask = servo_fault_mask();
    t.uptime_ms = now_ms();
    const uint32_t overruns = loop_overruns_.load(std::memory_order_relaxed);
    t.loop_overruns = (uint16_t)(overruns > 0xFFFF ? 0xFFFF : overruns);
    return t;
}

} // namespace bnyfw
