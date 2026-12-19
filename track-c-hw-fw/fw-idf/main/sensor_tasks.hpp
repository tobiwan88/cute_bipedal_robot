#pragma once
// IMU (SPI3 + LSM6DSV16X) and INA226 (I2C) tasks (R1/D75, was
// imu_task/ina_task in main.cpp). Each owns its HAL ctx/hal as members and
// publishes the latest sample into SharedState.
// R2: ImuTask also owns the gravity Estimator — est_update runs there for
// every consumed sample and the result is published as an EstSnapshot
// seqlock to CtrlTask. Both tasks wake on their GPIO interrupt
// (IMU_INT1 GPIO8 / INA_ALERT GPIO3) and fall back to timed polling when the
// interrupt never fires (1 tick / 100 ms); an ISR install failure degrades
// to polling only, never blocks boot.
#include "bny_drivers.hpp"
#include "bny_estimator.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "ina226.h"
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

class InaTask {
   public:
    explicit InaTask(SharedState& shared);
    InaTask(const InaTask&) = delete;
    InaTask(InaTask&&) = delete;
    InaTask& operator=(const InaTask&) = delete;
    InaTask& operator=(InaTask&&) = delete;

    void start(); // pinned core0, prio 3, stack 4096 (R2 pinning)
    void run();   // ina_task loop body (ALERT wake + 100 ms poll fallback)
    static void task_entry(void* arg);

   private:
    static void IRAM_ATTR alert_isr(void* arg);
    bool install_alert_isr();

    SharedState& shared_;
    bnyhw::InaI2cCtx ctx_;
    ina_hal_t hal_{};
    TaskHandle_t task_handle_ = nullptr; // set at run() start; target of xTaskNotifyFromISR
};

} // namespace bnyfw
