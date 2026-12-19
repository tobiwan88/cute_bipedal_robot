#pragma once
// Transport-agnostic command state. No fresh command within the watchdog
// window -> zero velocity, hold stance. Single writer via Seqlock.
#include "bny_config.hpp"
#include "bny_link.h"
#include "bny_seqlock.hpp"
#include "bny_units.hpp"
#include <array>
#include <cstdint>
#include <span>

namespace bny {

enum class Mode : uint8_t { Stand = 0, Walk = 1, Squat = 2, Sit = 3, Estop = 4 };

struct Cmd {
    MillimetresPerSecond forward_speed{};
    MillimetresPerSecond lateral_speed{};
    MilliradiansPerSecond yaw_rate{};
    Mode mode = Mode::Stand;
    std::array<Degrees, 2> ear_angles{};
    Milliseconds received_at{};
    bool operator==(const Cmd&) const = default;
};

// Unknown wire values -> Estop (safe). The wire has no Squat: app Squat is
// sent as STAND and recovered on the app side only.
inline Mode mode_from_wire(uint8_t wire) {
    switch (wire) {
    case BNY_MODE_STAND:
        return Mode::Stand;
    case BNY_MODE_WALK:
        return Mode::Walk;
    case BNY_MODE_SIT:
        return Mode::Sit;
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
    case Mode::Estop:
        return BNY_MODE_ESTOP;
    case Mode::Stand:
    case Mode::Squat:
        return BNY_MODE_STAND;
    }
    return BNY_MODE_STAND;
}

class CmdState {
   public:
    void set(const Cmd& command) {
        slot_.publish(command);
    }
    [[nodiscard]] bool seen() const {
        return slot_.version() != 0;
    }
    [[nodiscard]] Cmd snapshot() const {
        return slot_.load();
    }
    [[nodiscard]] bool expired(Milliseconds now) const {
        const auto snapshot = slot_.load_snapshot();
        return expired(snapshot.value, snapshot.version != 0, now);
    }
    // Effective command: expired or Estop -> zero velocities.
    [[nodiscard]] Cmd effective(Milliseconds now) const {
        const auto snapshot = slot_.load_snapshot();
        return effective_of(snapshot.value, snapshot.version != 0, now);
    }
    // Fill velocity-command and height-offset slots from an effective command.
    static Mode fill_velocity_command(const Cmd& effective_command,
                                      std::span<float, cfg::kBaseObservationCount> observation);
    Mode fill_velocity_command(Milliseconds now, std::span<float, cfg::kBaseObservationCount> observation) const {
        return fill_velocity_command(effective(now), observation);
    }

   private:
    static bool expired(const Cmd& command, bool seen, Milliseconds now) {
        return !seen ||
               elapsed_milliseconds(now, command.received_at) > Milliseconds{cfg::kCommandWatchdogTimeoutMilliseconds};
    }
    static Cmd effective_of(const Cmd& command, bool seen, Milliseconds now) {
        Cmd effective_command = command;
        if (expired(command, seen, now) || effective_command.mode == Mode::Estop) {
            effective_command.forward_speed = {};
            effective_command.lateral_speed = {};
            effective_command.yaw_rate = {};
        }
        return effective_command;
    }

    Seqlock<Cmd> slot_;
};

} // namespace bny
