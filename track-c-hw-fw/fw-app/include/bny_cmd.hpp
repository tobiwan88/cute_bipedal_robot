#pragma once
// Latest command from the BLE client. No fresh command within the watchdog window -> zero velocity.
#include "bny_config_gen.hpp"
#include "bny_link.h"
#include "bny_mailbox.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstdint>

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

class CmdState {
   public:
    void set(const Cmd& command) {
        slot_.publish(command);
    }
    [[nodiscard]] bool expired(Milliseconds now) const {
        const auto snapshot = slot_.load_snapshot();
        return expired(snapshot.value, snapshot.version != 0, now);
    }
    // Effective command: expired or Estop -> zero velocities; an expired Bounce falls back to Stand.
    [[nodiscard]] Cmd effective(Milliseconds now) const {
        const auto snapshot = slot_.load_snapshot();
        return effective_of(snapshot.value, snapshot.version != 0, now);
    }

   private:
    static bool expired(const Cmd& command, bool seen, Milliseconds now) {
        return !seen ||
               elapsed_milliseconds(now, command.received_at) > Milliseconds{cfg::kCommandWatchdogTimeoutMilliseconds};
    }
    static Cmd effective_of(const Cmd& command, bool seen, Milliseconds now) {
        Cmd effective_command = command;
        const bool silent = expired(command, seen, now);
        if (silent && effective_command.mode == Mode::Bounce) effective_command.mode = Mode::Stand;
        if (silent || effective_command.mode == Mode::Estop) {
            effective_command.forward_speed = {};
            effective_command.lateral_speed = {};
            effective_command.yaw_rate = {};
        }
        return effective_command;
    }

    Mailbox<Cmd> slot_;
};

} // namespace bny
