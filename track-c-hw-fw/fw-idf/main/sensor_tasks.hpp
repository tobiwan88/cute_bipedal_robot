#pragma once
// IMU (SPI3 + LSM6DSV16X) and INA226 (I2C) polling tasks (R1/D75, was
// imu_task/ina_task in main.cpp). Each owns its HAL ctx/hal as members and
// publishes the latest sample into SharedState; loop bodies are unchanged.
#include "bny_drivers.hpp"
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

    void run(); // imu_task loop body (1 ms nominal, clamped to 1 tick — unchanged)
    static void task_entry(void* arg);

   private:
    SharedState& shared_;
    bnyhw::LsmSpiCtx ctx_;
    lsm_hal_t hal_{};
};

class InaTask {
   public:
    explicit InaTask(SharedState& shared);
    InaTask(const InaTask&) = delete;
    InaTask(InaTask&&) = delete;
    InaTask& operator=(const InaTask&) = delete;
    InaTask& operator=(InaTask&&) = delete;

    void run(); // ina_task loop body (100 ms)
    static void task_entry(void* arg);

   private:
    SharedState& shared_;
    bnyhw::InaI2cCtx ctx_;
    ina_hal_t hal_{};
};

} // namespace bnyfw
