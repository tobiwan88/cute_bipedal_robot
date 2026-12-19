#include "shared_state.hpp"

namespace bnyfw {

bny_telem_t SharedState::build_telem() const {
    bny_telem_t t{};
    t.pitch_cdeg = telem_pitch_cdeg_.load(std::memory_order_relaxed);
    t.roll_cdeg = telem_roll_cdeg_.load(std::memory_order_relaxed);
    t.yaw_rate_mrad_s = telem_yaw_rate_.load(std::memory_order_relaxed);
    const auto ina_snap = ina_slot_.load_snapshot();
    const bny::InaSample& ina = ina_snap.value;
    const float mv = ina.bus_voltage.value * 1000.0f;
    if (ina_snap.version != 0) { // battery/current stay 0 until the first INA226 sample is published
        t.battery_mv = static_cast<uint16_t>(mv > 65535.0f ? 65535.0f : mv);
        t.current_ma = bny::saturating_int16(ina.current.value * 1000.0f);
    }
    t.fall_flag = telem_fall_flag_.load(std::memory_order_relaxed);
    t.robot_state = telem_mode_.load(std::memory_order_relaxed);
    t.max_servo_temp_c = 0; // ping-only bus task: no temperature reads yet
    t.servo_fault_mask = servo_fault_mask();
    t.uptime_ms = now_milliseconds().value;
    const uint32_t overruns = loop_overruns_.load(std::memory_order_relaxed);
    t.loop_overruns = static_cast<uint16_t>(overruns > 0xFFFF ? 0xFFFF : overruns);
    return t;
}

} // namespace bnyfw
