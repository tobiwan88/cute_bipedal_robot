#pragma once
// Transport-agnostic command state (BLE/WiFi bind to this; control loop reads effective()).
// Safety rule (requirements timing_ms.cmd_watchdog): no fresh command -> zero velocity, hold mode stance.
// Cross-task access goes through a seqlock (R2): a single writer (the BLE host
// task's access callback) marks seq_ odd with fetch_add(acq_rel), stores the
// cmd fields, then fetch_add(release) back to even — a nonzero even seq_
// therefore also encodes "a command was seen". Readers load seq_ with acquire,
// spin while odd, copy the fields, fence (acquire), and re-load; commit to the
// copy only when the version is unchanged. Concurrent writers are NOT safe
// (parity would corrupt); set() has exactly one caller task by design.
// The std::atomic member deletes copy/move: hold one instance, pass by ref.
#include "bny_config.hpp"
#include <atomic>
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
        seq_.fetch_add(1, std::memory_order_acq_rel); // -> odd: write in progress
        cmd_ = c;
        seq_.fetch_add(1, std::memory_order_release); // -> even (nonzero): seen + visible
    }
    [[nodiscard]] bool seen() const {
        uint32_t seq = seq_.load(std::memory_order_acquire);
        while (seq & 1u)
            seq = seq_.load(std::memory_order_acquire);
        return seq != 0;
    }
    // Consistent copy of the stored command (zero Cmd until the first set()).
    [[nodiscard]] Cmd snapshot() const {
        return load().cmd;
    }
    [[nodiscard]] bool expired(uint32_t now_ms) const {
        const Snapshot s = load();
        return expired(s, now_ms);
    }
    // Effective command for the control loop: expired or Estop -> zero velocities.
    [[nodiscard]] Cmd effective(uint32_t now_ms) const {
        const Snapshot s = load();
        Cmd c = s.cmd;
        if (expired(s, now_ms) || c.mode == Mode::Estop) {
            c.vx_mm_s = 0;
            c.vy_mm_s = 0;
            c.yaw_mrad_s = 0;
        }
        return c;
    }
    // Write vel cmd (m/s, rad/s) + squat dh into a 45-dim base obs. Returns effective mode.
    Mode fill_vel_cmd(uint32_t now_ms, float* obs45) const;

   private:
    struct Snapshot {
        Cmd cmd;
        bool seen = false;
    };
    [[nodiscard]] Snapshot load() const {
        Snapshot s{};
        uint32_t seq = 0;
        do {
            seq = seq_.load(std::memory_order_acquire);
            if (seq & 1u) continue; // writer mid-publish: spin
            s.cmd = cmd_;
            s.seen = seq != 0;
            std::atomic_thread_fence(std::memory_order_acquire); // field loads stay before the recheck
        } while (seq_.load(std::memory_order_acquire) != seq);
        return s;
    }
    static bool expired(const Snapshot& s, uint32_t now_ms) {
        return !s.seen || (uint32_t)(now_ms - s.cmd.stamp_ms) > cfg::kCmdWatchdogMs;
    }

    mutable std::atomic<uint32_t> seq_{0}; // seqlock version; odd = write in progress, nonzero even = seen
    Cmd cmd_{};                            // writer: sole set() caller only
};

} // namespace bny
