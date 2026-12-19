#pragma once
// Shared cross-task state. One writer task per mailbox (see the setters
// below); BLE connection state lives in BleService, not here. Every
// multi-field snapshot travels inside a type (EstSnapshot, InaSample,
// CtrlTelem) under a Seqlock — no loose scalar parameters whose order a
// caller could silently swap.
#include "bny_estimator.hpp"
#include "bny_link.h"
#include "bny_seqlock.hpp"
#include "bny_units.hpp"
#include "esp_timer.h"
#include "ina226.hpp"
#include <array>
#include <atomic>
#include <cstdint>

namespace bnyfw {

// Estimator output snapshot: written only by ImuTask after every consumed
// IMU sample, read by CtrlTask. Carried under a seqlock (see SharedState).
struct EstSnapshot {
    bny::GravityDirection gravity_direction{std::array<float, 3>{0.0f, 0.0f, -1.0f}}; // placeholder until seq > 0
    bny::AngularVelocity angular_velocity{};
    bny::Acceleration acceleration{};
    uint32_t seq = 0; // publish transaction; 0 = no sample consumed yet (IMU never answered)
    bool initialized = false;

    bool operator==(const EstSnapshot&) const = default;
};

// Control-loop telemetry scalars as one typed bundle (sole writer CtrlTask,
// read by build_telem() on the BLE host task).
struct CtrlTelem {
    uint8_t mode = BNY_MODE_STAND;
    bny::Centidegrees pitch_cdeg{};
    bny::Centidegrees roll_cdeg{};
    bny::MilliradiansPerSecond yaw_rate{};
    bool fallen = false;

    bool operator==(const CtrlTelem&) const = default;
};

inline bny::Milliseconds now_milliseconds() {
    return bny::Milliseconds{static_cast<uint32_t>(esp_timer_get_time() / 1000)};
}

class SharedState {
   public:
    SharedState() = default;
    SharedState(const SharedState&) = delete;
    SharedState(SharedState&&) = delete;
    SharedState& operator=(const SharedState&) = delete;
    SharedState& operator=(SharedState&&) = delete;

    // INA226 mailbox: sole writer InaTask, readers any task.
    void publish_ina(const bny::InaSample& s) {
        ina_slot_.publish(s);
    }
    [[nodiscard]] bny::InaSample copy_ina() const {
        return ina_slot_.load();
    }

    // Estimator snapshot seqlock (single writer = ImuTask only): init
    // publishes the seq=0 placeholder fields; publish stamps the next seq.
    void init_est_snapshot() {
        est_slot_.publish(EstSnapshot{}); // seq stays 0: placeholder fields, no sample consumed yet
    }
    void publish_est_snapshot(EstSnapshot snap) {
        snap.seq = ++est_seq_;
        est_slot_.publish(snap);
    }
    [[nodiscard]] EstSnapshot copy_est_snapshot() const {
        return est_slot_.load();
    }

    // Servo fault mask: sole writer BusService (bus L ids 1..5 -> bits 0..4, bus R -> bits 5..9).
    void set_servo_fault_mask(uint16_t mask) {
        servo_fault_mask_.store(mask, std::memory_order_relaxed);
    }
    [[nodiscard]] uint16_t servo_fault_mask() const {
        return servo_fault_mask_.load(std::memory_order_relaxed);
    }

    void set_ctrl_telem(const CtrlTelem& telem) {
        telem_pitch_cdeg_.store(telem.pitch_cdeg.value, std::memory_order_relaxed);
        telem_roll_cdeg_.store(telem.roll_cdeg.value, std::memory_order_relaxed);
        telem_yaw_rate_.store(telem.yaw_rate.value, std::memory_order_relaxed);
        telem_fall_flag_.store(telem.fallen ? 1 : 0, std::memory_order_relaxed);
        telem_mode_.store(telem.mode, std::memory_order_relaxed); // last: bundle validity marker
    }
    void inc_loop_overrun() {
        uint32_t cur = loop_overruns_.load(std::memory_order_relaxed);
        while (cur < 0xFFFF && !loop_overruns_.compare_exchange_weak(cur, cur + 1, std::memory_order_relaxed)) {
        }
    }

    // Telemetry frame from the scalar fields + INA mailbox.
    [[nodiscard]] bny_telem_t build_telem() const;

   private:
    bny::Seqlock<bny::InaSample> ina_slot_; // writer: ina task only

    bny::Seqlock<EstSnapshot> est_slot_; // writer: imu task only
    uint32_t est_seq_ = 0;               // publish counter, writer task only (same sole writer)

    std::atomic<uint16_t> servo_fault_mask_{0x3FF};
    std::atomic<uint32_t> loop_overruns_{0};
    std::atomic<uint8_t> telem_mode_{BNY_MODE_STAND};
    std::atomic<int16_t> telem_pitch_cdeg_{0};
    std::atomic<int16_t> telem_roll_cdeg_{0};
    std::atomic<int16_t> telem_yaw_rate_{0};
    std::atomic<uint8_t> telem_fall_flag_{0};
};

} // namespace bnyfw
