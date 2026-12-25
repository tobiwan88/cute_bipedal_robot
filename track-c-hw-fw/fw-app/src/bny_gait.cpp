#include "bny_gait.hpp"
#include "bny_config.hpp"
#include <algorithm>
#include <cmath>
#include <numbers>

namespace bny {
namespace {

constexpr float kTwoPi = 2.0f * std::numbers::pi_v<float>;

float schedule_frequency_hz(const cfg::GaitSchedule& schedule, float speed_m_s) {
    const float step_length =
        std::clamp(schedule.step_length_base_m + schedule.step_length_gain * (speed_m_s - schedule.speed_reference_m_s),
                   schedule.step_length_base_m,
                   schedule.step_length_max_m);
    return std::clamp(speed_m_s / (2.0f * step_length), schedule.frequency_min_hz, schedule.frequency_max_hz);
}

} // namespace

float gait_frequency_hz(const Command& command) {
    if (command.mode == Mode::Bounce) return cfg::kGaitBounceFrequencyHz;
    if (command.mode != Mode::Walk) return 0.0f;
    const float speed =
        std::hypot(metres_per_second(command.forward_speed).value, metres_per_second(command.lateral_speed).value);
    if (speed > cfg::kGaitRunAboveMetresPerSecond) return schedule_frequency_hz(cfg::kRunGait, speed);
    if (speed > cfg::kGaitMovingAboveMetresPerSecond) return schedule_frequency_hz(cfg::kWalkGait, speed);
    if (!command.yaw_rate.is_zero()) return cfg::kGaitTurnFrequencyHz;
    return 0.0f;
}

Radians advance_gait_phase(Radians phase, float frequency_hz, Seconds dt) {
    if (!(frequency_hz > 0.0f)) return Radians{0.0f};
    return Radians{std::fmod(phase.value + kTwoPi * frequency_hz * dt.value, kTwoPi)};
}

} // namespace bny
