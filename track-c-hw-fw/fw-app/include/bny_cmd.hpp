#pragma once
// Latest command from the BLE client. No fresh command within the watchdog window -> zero velocity.
#include "bny_config_gen.hpp"
#include "bny_link.h"
#include "bny_units.hpp"
#include <array>
#include <cstdint>
#include <mutex>
#include <optional>

namespace bny {

enum class Mode : uint8_t {
    Stand = BNY_MODE_STAND,
    Walk = BNY_MODE_WALK,
    Sit = BNY_MODE_SIT,
    Estop = BNY_MODE_ESTOP,
    Squat = BNY_MODE_SQUAT,
    Bounce = BNY_MODE_BOUNCE,
};

struct Cmd {
    MillimetresPerSecond forward_speed{};
    MillimetresPerSecond lateral_speed{};
    MilliradiansPerSecond yaw_rate{};
    Mode mode = Mode::Stand;
    std::array<Degrees, 2> ear_angles{};
    Milliseconds received_at{};
    bool operator==(const Cmd&) const = default;
};

constexpr Mode mode_from_wire(uint8_t wire) {
    return wire <= BNY_MODE_BOUNCE ? static_cast<Mode>(wire) : Mode::Estop;
}

constexpr uint8_t mode_to_wire(Mode mode) {
    return static_cast<uint8_t>(mode <= Mode::Bounce ? mode : Mode::Estop);
}

struct CmdSnapshot {
    Cmd effective{};
    Milliseconds checked_at{};
    bool fresh = false;
};

class CmdState {
   public:
    void set(const Cmd& command) {
        const std::lock_guard lock(mutex_);
        // Latch even a stop followed by a walk between control ticks. Only reboot clears it.
        if (latest_ && latest_->mode == Mode::Estop) return;
        latest_ = command;
        if (command.mode > Mode::Bounce) latest_->mode = Mode::Estop;
    }
    [[nodiscard]] bool expired(Milliseconds now) const {
        return !snapshot(now).fresh;
    }
    [[nodiscard]] Cmd effective(Milliseconds now) const {
        return snapshot(now).effective;
    }
    [[nodiscard]] CmdSnapshot snapshot(Milliseconds now) const {
        return snapshot_with_clock([now] { return now; });
    }
    template <typename Clock> [[nodiscard]] CmdSnapshot snapshot_with_clock(Clock clock) const {
        const std::lock_guard lock(mutex_);
        const Milliseconds now = clock();
        Cmd effective_command = latest_.value_or(Cmd{});
        const bool silent = !latest_ || elapsed_milliseconds(now, effective_command.received_at) >
                                            Milliseconds{cfg::kCommandWatchdogTimeoutMilliseconds};
        // The face and mode telemetry still use the effective command while inference is blocked.
        if (silent && effective_command.mode == Mode::Bounce) effective_command.mode = Mode::Stand;
        if (silent || effective_command.mode == Mode::Estop) {
            effective_command.forward_speed = {};
            effective_command.lateral_speed = {};
            effective_command.yaw_rate = {};
        }
        return {effective_command, now, !silent};
    }

   private:
    mutable std::mutex mutex_;
    std::optional<Cmd> latest_;
};

} // namespace bny
