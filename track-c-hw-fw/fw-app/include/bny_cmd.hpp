#pragma once
// Transport-agnostic command state (BLE/WiFi bind to this; control loop reads effective()).
// Safety rule (requirements timing_ms.cmd_watchdog): no fresh command -> zero velocity, hold mode stance.
// Cross-task access goes through the shared Seqlock (bny_seqlock.hpp): a single
// writer (the BLE host task's access callback) publishes whole Cmd values; a
// nonzero publish version also encodes "a command was seen". Readers always get
// one consistent snapshot (cmd + seen from the same publish).
#include "bny_config.hpp"
#include "bny_link.h"
#include "bny_seqlock.hpp"
#include <cstdint>
#include <span>

namespace bny {

enum class Mode : uint8_t { Stand = 0, Walk = 1, Squat = 2, Sit = 3, Estop = 4 };

struct Cmd {
    int16_t vx_mm_s = 0;
    int16_t vy_mm_s = 0;
    int16_t yaw_mrad_s = 0;
    Mode mode = Mode::Stand;
    int8_t ear_deg[2] = {0, 0};
    uint32_t stamp_ms = 0;
    bool operator==(const Cmd&) const = default;
};

// Wire mode (bny_mode in bny_link.h) -> app Mode. Unknown wire values -> Estop
// (safe). The wire has no Squat: wire SIT is app Sit, app Squat is a stance
// variant sent as STAND and recovered from the app side only.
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

inline uint8_t mode_to_wire(Mode m) {
    switch (m) {
    case Mode::Walk:
        return BNY_MODE_WALK;
    case Mode::Sit:
        return BNY_MODE_SIT;
    case Mode::Estop:
        return BNY_MODE_ESTOP;
    case Mode::Stand:
    case Mode::Squat: // squat is a stance variant, bny_mode has no squat
        return BNY_MODE_STAND;
    }
    return BNY_MODE_STAND;
}

class CmdState {
   public:
    void set(const Cmd& c) {
        slot_.publish(c);
    }
    [[nodiscard]] bool seen() const {
        return slot_.version() != 0;
    }
    // Consistent copy of the stored command (zero Cmd until the first set()).
    [[nodiscard]] Cmd snapshot() const {
        return slot_.load();
    }
    [[nodiscard]] bool expired(uint32_t now_ms) const {
        const auto s = slot_.load_snapshot();
        return expired(s.value, s.version != 0, now_ms);
    }
    // Effective command for the control loop: expired or Estop -> zero velocities.
    [[nodiscard]] Cmd effective(uint32_t now_ms) const {
        const auto s = slot_.load_snapshot();
        return effective_of(s.value, s.version != 0, now_ms);
    }
    // Write vel cmd (m/s, rad/s) + squat dh into a 45-dim base obs from an
    // already-effective command (one snapshot per control tick). Returns its mode.
    static Mode fill_vel_cmd(const Cmd& eff, std::span<float, cfg::kObsBase> obs45);
    // Same, taking the current snapshot internally (standalone callers/tests).
    Mode fill_vel_cmd(uint32_t now_ms, std::span<float, cfg::kObsBase> obs45) const {
        return fill_vel_cmd(effective(now_ms), obs45);
    }

   private:
    static bool expired(const Cmd& c, bool seen, uint32_t now_ms) {
        return !seen || (uint32_t)(now_ms - c.stamp_ms) > cfg::kCmdWatchdogMs;
    }
    static Cmd effective_of(const Cmd& c, bool seen, uint32_t now_ms) {
        Cmd out = c;
        if (expired(c, seen, now_ms) || out.mode == Mode::Estop) {
            out.vx_mm_s = 0;
            out.vy_mm_s = 0;
            out.yaw_mrad_s = 0;
        }
        return out;
    }

    Seqlock<Cmd> slot_; // writer: sole set() caller only
};

} // namespace bny
