#pragma once
// Shared cross-task state (was file-static globals in main.cpp, R1/D75).
// Ownership is by task, enforced by the API surface: the imu/ina mailboxes have
// one writer each (ImuTask/InaTask) and are copied under mux_; the estimator
// snapshot is a single-writer Seqlock (ImuTask -> CtrlTask); each scalar group
// below has exactly one setter used by its owner task (bus fault mask =
// BusService, ctrl telem/overruns = CtrlTask) and atomics instead of volatile.
// BLE connection state is NOT here: BleService owns it (see ble_service.hpp).
#include "bny_estimator.hpp"
#include "bny_link.h"
#include "bny_seqlock.hpp"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "ina226.h"
#include "lsm6dsv16x.h"
#include <atomic>
#include <cstdint>

namespace bnyfw {

// Estimator output snapshot (R2): written only by ImuTask after every consumed
// IMU sample, read by CtrlTask. Carried under a seqlock (see SharedState docs).
struct EstSnapshot {
    bny::Vec3 gravity{0.0f, 0.0f, -1.0f}; // unit sim-convention gravity (est_init placeholder until seq > 0)
    bny::Vec3 gyro{};
    bny::Vec3 acc{};
    uint32_t seq = 0; // publish count; 0 = no sample consumed yet (IMU never answered)
    bool initialized = false;
};

// Small helpers shared by the fw-idf tasks (were file-static in main.cpp).
inline uint32_t now_ms() {
    return (uint32_t)(esp_timer_get_time() / 1000);
}

inline int16_t clamp_i16(float v) {
    if (v > 32767.0f) return 32767;
    if (v < -32768.0f) return -32768;
    return (int16_t)v;
}

class SharedState {
   public:
    SharedState() = default;
    SharedState(const SharedState&) = delete;
    SharedState(SharedState&&) = delete;
    SharedState& operator=(const SharedState&) = delete;
    SharedState& operator=(SharedState&&) = delete;

    // Mailbox publish (writer task only) / copy-out (any reader task).
    void publish_imu(const lsm_state_t& s);
    [[nodiscard]] lsm_state_t copy_imu() const;
    void publish_ina(const ina_state_t& s);
    [[nodiscard]] ina_state_t copy_ina() const;

    // Estimator snapshot seqlock (R2; single writer = ImuTask only):
    // init publishes the seq=0 placeholder fields; publish bumps seq by one
    // per consumed IMU sample. Readers get one consistent snapshot.
    void init_est_snapshot(const bny::Vec3& gravity, bool initialized);
    void publish_est_snapshot(const bny::Vec3& gravity, const bny::Vec3& gyro, const bny::Vec3& acc, bool initialized);
    [[nodiscard]] EstSnapshot copy_est_snapshot() const;

    // Servo fault mask: sole writer BusService (bus L ids 1..5 -> bits 0..4, bus R -> bits 5..9).
    void set_servo_fault_mask(uint16_t mask) {
        servo_fault_mask_.store(mask, std::memory_order_relaxed);
    }
    [[nodiscard]] uint16_t servo_fault_mask() const {
        return servo_fault_mask_.load(std::memory_order_relaxed);
    }

    // CtrlTask telemetry scalars + overrun counter: sole writer CtrlTask,
    // read by build_telem() on the BLE host task.
    void set_ctrl_telem(uint8_t mode, int16_t pitch_cdeg, int16_t roll_cdeg, int16_t yaw_rate_mrad_s, uint8_t fall) {
        telem_mode_.store(mode, std::memory_order_relaxed);
        telem_pitch_cdeg_.store(pitch_cdeg, std::memory_order_relaxed);
        telem_roll_cdeg_.store(roll_cdeg, std::memory_order_relaxed);
        telem_yaw_rate_mrad_s_.store(yaw_rate_mrad_s, std::memory_order_relaxed);
        telem_fall_flag_.store(fall, std::memory_order_relaxed);
    }
    void inc_loop_overrun() {
        uint32_t cur = loop_overruns_.load(std::memory_order_relaxed);
        while (cur < 0xFFFF && !loop_overruns_.compare_exchange_weak(cur, cur + 1, std::memory_order_relaxed)) {
        }
    }

    // Telemetry frame from the scalar fields + INA mailbox (same fields as pre-split).
    [[nodiscard]] bny_telem_t build_telem() const;

   private:
    mutable portMUX_TYPE mux_ = portMUX_INITIALIZER_UNLOCKED;
    lsm_state_t imu_{}; // writer: imu task only; ok=false until the first good SPI read
    ina_state_t ina_{}; // writer: ina task only; ok=false until the first good I2C read

    bny::Seqlock<EstSnapshot> est_slot_; // writer: imu task only
    uint32_t est_seq_ = 0;               // publish counter, writer task only (same sole writer)

    std::atomic<uint16_t> servo_fault_mask_{0x3FF};
    std::atomic<uint32_t> loop_overruns_{0};
    std::atomic<uint8_t> telem_mode_{BNY_MODE_STAND};
    std::atomic<int16_t> telem_pitch_cdeg_{0};
    std::atomic<int16_t> telem_roll_cdeg_{0};
    std::atomic<int16_t> telem_yaw_rate_mrad_s_{0};
    std::atomic<uint8_t> telem_fall_flag_{0};
};

} // namespace bnyfw
