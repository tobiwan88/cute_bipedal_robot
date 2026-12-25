#include "shared_state.hpp"
#include "task_util.hpp"
#include <algorithm>
#include <cstdint>

namespace bnyfw {

bny_telem_t SharedState::build_telemetry() const {
    bny_telem_t t{};
    const bny::ControlTelemetry control = control_slot_.load();
    t.pitch_cdeg = control.pitch.value;
    t.roll_cdeg = control.roll.value;
    t.yaw_rate_mrad_s = control.yaw_rate.value;
    t.fall_flag = control.fallen ? 1 : 0;
    t.robot_state = bny::mode_to_wire(control.mode);
    const auto ina = ina_slot_.load_snapshot();
    if (ina.version != 0) { // battery and current stay 0 until the first INA226 sample
        t.battery_mv = static_cast<std::uint16_t>(std::clamp(ina.value.bus_voltage.value * 1000.0f, 0.0f, 65535.0f));
        t.current_ma = bny::saturating_int16(ina.value.current.value * 1000.0f);
    }
    t.max_servo_temp_c = 0; // the bus task only pings; no temperature reads yet
    t.servo_fault_mask = servo_fault_mask_.load(std::memory_order_relaxed);
    t.uptime_ms = static_cast<std::uint32_t>(now_milliseconds().value);
    t.loop_overruns =
        static_cast<std::uint16_t>(std::min<std::uint32_t>(loop_overruns_.load(std::memory_order_relaxed), 0xFFFF));
    return t;
}

} // namespace bnyfw
