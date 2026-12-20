#pragma once
// Latest command from the BLE client. No fresh command within the watchdog window -> zero velocity.
#include "bny_config_gen.hpp"
#include "bny_link.h"
#include "bny_units.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <mutex>
#include <optional>

namespace bny {

enum class Mode : std::uint8_t {
    Stand = BNY_MODE_STAND,
    Walk = BNY_MODE_WALK,
    Sit = BNY_MODE_SIT,
    Estop = BNY_MODE_ESTOP,
    Squat = BNY_MODE_SQUAT,
    Bounce = BNY_MODE_BOUNCE,
};

struct Command {
    MillimetresPerSecond forward_speed{};
    MillimetresPerSecond lateral_speed{};
    MilliradiansPerSecond yaw_rate{};
    Mode mode = Mode::Stand;
    std::array<Degrees, 2> ear_angles{};
    Milliseconds received_at{};
    bool operator==(const Command&) const = default;
};

constexpr Mode mode_from_wire(std::uint8_t wire) {
    return wire <= BNY_MODE_BOUNCE ? static_cast<Mode>(wire) : Mode::Estop;
}

constexpr std::uint8_t mode_to_wire(Mode mode) {
    return static_cast<std::uint8_t>(mode <= Mode::Bounce ? mode : Mode::Estop);
}

inline constexpr std::int8_t kEarLimitDegrees = 40;

constexpr Degrees clamp_ear(std::int8_t wire) {
    return Degrees{std::clamp<std::int8_t>(wire, -kEarLimitDegrees, kEarLimitDegrees)};
}

constexpr Command cmd_from_wire(const bny_cmd_t& wire, Milliseconds received_at) {
    return {.forward_speed = MillimetresPerSecond{wire.vx_mm_s},
            .lateral_speed = MillimetresPerSecond{wire.vy_mm_s},
            .yaw_rate = MilliradiansPerSecond{wire.yaw_mrad_s},
            .mode = mode_from_wire(wire.mode),
            .ear_angles = {clamp_ear(wire.ear_deg[0]), clamp_ear(wire.ear_deg[1])},
            .received_at = received_at};
}

struct CommandSnapshot {
    Command effective{};
    Milliseconds checked_at{};
    bool fresh = false;
};

class CommandState {
   public:
    void set(const Command& command) {
        const std::lock_guard lock(mutex_);
        // Latch even a stop followed by a walk between control ticks. Only reboot clears it.
        if (latest_ && latest_->mode == Mode::Estop) return;
        latest_ = command;
        if (command.mode > Mode::Bounce) latest_->mode = Mode::Estop;
    }
    [[nodiscard]] bool expired(Milliseconds now) const {
        return !snapshot(now).fresh;
    }
    [[nodiscard]] Command effective(Milliseconds now) const {
        return snapshot(now).effective;
    }
    [[nodiscard]] CommandSnapshot snapshot(Milliseconds now) const {
        return snapshot_with_clock([now] { return now; });
    }
    template <typename Clock> [[nodiscard]] CommandSnapshot snapshot_with_clock(Clock clock) const {
        const std::lock_guard lock(mutex_);
        const Milliseconds now = clock();
        Command effective_command = latest_.value_or(Command{});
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
    std::optional<Command> latest_;
};

} // namespace bny
