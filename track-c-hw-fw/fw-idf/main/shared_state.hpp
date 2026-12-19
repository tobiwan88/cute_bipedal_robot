#pragma once
// Shared cross-task state (was file-static globals in main.cpp, R1/D75).
// Mailboxes: imu_ written by imu_task only, ina_ by ina_task only; readers copy
// under mux_ (short critical sections, no locking cost at loop rates).
// The uint16/uint8 scalar fields below are single-writer (noted per member);
// for those, plain volatile is enough, exactly as before the split.
// Owner tasks are the sole writers: ImuTask/InaTask (mailboxes), BusService
// (servo_fault_mask), CtrlTask (loop_overruns + telem_*), BleService callbacks
// on the NimBLE host task (conn_handle; telem_val_handle is assigned by NimBLE
// at GATT registration and only read afterwards).
#include "bny_link.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "host/ble_hs.h"
#include "ina226.h"
#include "lsm6dsv16x.h"
#include <atomic>
#include <cstdint>

namespace bnyfw {

// Estimator output snapshot (R2): written only by ImuTask after every consumed
// IMU sample, read by CtrlTask. Carried under a seqlock (see SharedState docs).
struct EstSnapshot {
    float gravity[3] = {0.0f, 0.0f, -1.0f}; // unit sim-convention gravity (est_init placeholder until seq > 0)
    float gyro[3] = {};
    float acc[3] = {};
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
    // writer marks est_version_ odd with fetch_add(acq_rel) — the acquire half
    // keeps earlier stores from moving after it, the release half keeps the
    // field stores below from moving before it — then stores the fields, then
    // fetch_add(release) back to even, publishing the whole snapshot. Readers
    // load the version with acquire, spin while odd, copy the fields, fence
    // (acquire), and re-load: unchanged + even means a consistent snapshot.
    // init_est_snapshot stores the seq=0 placeholder fields (no seq bump);
    // publish_est_snapshot bumps seq by one per consumed IMU sample.
    void init_est_snapshot(const float gravity[3], bool initialized);
    void publish_est_snapshot(const float gravity[3], const float gyro[3], const float acc[3], bool initialized);
    [[nodiscard]] EstSnapshot copy_est_snapshot() const;

    // Telemetry frame from the scalar fields + INA mailbox (same fields as pre-split).
    [[nodiscard]] bny_telem_t build_telem();

    volatile uint16_t servo_fault_mask = 0x3FF;   // writer: bus task; bus L ids 1..5 -> bits 0..4, bus R -> bits 5..9
    volatile uint16_t loop_overruns = 0;          // writer: ctrl task only, saturates
    volatile uint8_t telem_mode = BNY_MODE_STAND; // writer: ctrl task only
    volatile int16_t telem_pitch_cdeg = 0;        // writer: ctrl task only
    volatile int16_t telem_roll_cdeg = 0;         // writer: ctrl task only
    volatile int16_t telem_yaw_rate_mrad_s = 0;   // writer: ctrl task only
    volatile uint8_t telem_fall_flag = 0;         // writer: ctrl task only

    uint16_t conn_handle = BLE_HS_CONN_HANDLE_NONE; // writer: NimBLE host-task callbacks; read by ctrl notify
    uint16_t telem_val_handle = 0; // assigned by NimBLE at GATT registration; & taken by the chr def in BleService

   private:
    mutable portMUX_TYPE mux_ = portMUX_INITIALIZER_UNLOCKED;
    lsm_state_t imu_{};                            // writer: imu task only; ok=false until the first good SPI read
    ina_state_t ina_{};                            // writer: ina task only; ok=false until the first good I2C read
    mutable std::atomic<uint32_t> est_version_{0}; // seqlock: odd = snapshot write in progress
    EstSnapshot est_{};                            // writer: imu task only (via the seqlock above)
};

} // namespace bnyfw
