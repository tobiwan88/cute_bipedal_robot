#pragma once
// Latest command from the BLE client. No fresh command within the watchdog window -> zero velocity.
#include "bny_config_gen.hpp"
#include "bny_link.h"
#include "bny_mailbox.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstdint>

namespace bny {

enum class Mode : uint8_t { Stand = 0, Walk = 1, Squat = 2, Sit = 3, Estop = 4, Bounce = 5 };

struct Cmd {
    MillimetresPerSecond forward_speed{};
    MillimetresPerSecond lateral_speed{};
    MilliradiansPerSecond yaw_rate{};
    Mode mode = Mode::Stand;
    std::array<Degrees, 2> ear_angles{};
    Milliseconds received_at{};
    bool operator==(const Cmd&) const = default;
};

// Unknown wire values -> Estop.
inline Mode mode_from_wire(uint8_t wire) {
    switch (wire) {
    case BNY_MODE_STAND:
        return Mode::Stand;
    case BNY_MODE_WALK:
        return Mode::Walk;
    case BNY_MODE_SIT:
        return Mode::Sit;
    case BNY_MODE_SQUAT:
        return Mode::Squat;
    case BNY_MODE_BOUNCE:
        return Mode::Bounce;
    default:
        return Mode::Estop;
    }
}

inline uint8_t mode_to_wire(Mode mode) {
    switch (mode) {
    case Mode::Walk:
        return BNY_MODE_WALK;
    case Mode::Sit:
        return BNY_MODE_SIT;
    case Mode::Squat:
        return BNY_MODE_SQUAT;
    case Mode::Bounce:
        return BNY_MODE_BOUNCE;
    case Mode::Estop:
        return BNY_MODE_ESTOP;
    case Mode::Stand:
        return BNY_MODE_STAND;
    }
    return BNY_MODE_STAND;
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
