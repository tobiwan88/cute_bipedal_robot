#pragma once
// Transport-agnostic command state (BLE/WiFi bind to this; control loop reads effective()).
// Safety rule (requirements timing_ms.cmd_watchdog): no fresh command -> zero velocity, hold mode stance.
#include "bny_config.hpp"
#include <cstdint>

namespace bny {

enum class Mode : uint8_t { Stand = 0, Walk = 1, Squat = 2, Sit = 3, Estop = 4 };

struct Cmd {
    int16_t vx_mm_s = 0;
    int16_t vy_mm_s = 0;
    int16_t yaw_mrad_s = 0;
    Mode mode = Mode::Stand;
    int8_t ear_deg[2] = {0, 0};
    uint32_t stamp_ms = 0;
};

class CmdState {
   public:
    void set(const Cmd& c) {
        cmd_ = c;
        seen_ = true;
    }
    [[nodiscard]] bool seen() const {
        return seen_;
    }
    [[nodiscard]] bool expired(uint32_t now_ms) const {
        return !seen_ || (uint32_t)(now_ms - cmd_.stamp_ms) > cfg::kCmdWatchdogMs;
    }
    // Effective command for the control loop: expired or Estop -> zero velocities.
    [[nodiscard]] Cmd effective(uint32_t now_ms) const {
        Cmd c = cmd_;
        if (expired(now_ms) || c.mode == Mode::Estop) {
            c.vx_mm_s = 0;
            c.vy_mm_s = 0;
            c.yaw_mrad_s = 0;
        }
        return c;
    }
    // Write vel cmd (m/s, rad/s) + squat dh into a 45-dim base obs. Returns effective mode.
    Mode fill_vel_cmd(uint32_t now_ms, float* obs45) const;

   private:
    Cmd cmd_{};
    bool seen_ = false;
};

} // namespace bny
