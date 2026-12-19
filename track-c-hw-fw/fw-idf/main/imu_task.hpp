#pragma once
// IMU task: LSM6DSV16X over SPI3 (R1/D75 modules, R6 split from sensor_tasks).
// Owns its HAL ctx/hal and the gravity Estimator (R2): est_update runs here for
// every consumed sample and the result is published as an EstSnapshot seqlock
// to CtrlTask. Wakes on IMU_INT1 (GPIO8) and falls back to timed polling when
// the interrupt never fires (1 tick); an ISR install failure degrades to
// polling only, never blocks boot.
#include "bny_drivers.hpp"
#include "bny_estimator.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lsm6dsv16x.h"
#include "shared_state.hpp"

namespace bnyfw {

class ImuTask {
   public:
    explicit ImuTask(SharedState& shared);
    ImuTask(const ImuTask&) = delete;
    ImuTask(ImuTask&&) = delete;
    ImuTask& operator=(const ImuTask&) = delete;
    ImuTask& operator=(ImuTask&&) = delete;

    void start(); // pinned core1, prio 6, stack 4096 (R2 pinning)
    void run();   // imu_task loop body (event wake + 1-tick poll fallback)
    static void task_entry(void* arg);

   private:
    static void IRAM_ATTR int1_isr(void* arg);
    bool install_int1_isr();

    SharedState& shared_;
    bnyhw::LsmSpiCtx ctx_;
    lsm_hal_t hal_{};
    bny::Estimator est_{};               // sole owner (R2): updated per consumed sample, never in ctrl
    TaskHandle_t task_handle_ = nullptr; // set at run() start; target of xTaskNotifyFromISR
};

} // namespace bnyfw
