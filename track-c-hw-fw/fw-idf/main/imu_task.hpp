#pragma once
// IMU task: reads the LSM6DSV16X (driver owned by Board), runs the gravity estimator per sample and publishes
// the estimate to CtrlTask. Wakes on IMU_INT1 and polls at the IMU rate when the interrupt never fires.
#include "bny_estimator.hpp"
#include "board.hpp"
#include "diagnostics.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "shared_state.hpp"

namespace bnyfw {

class ImuTask {
   public:
    ImuTask(SharedState& shared, Board& board, Diagnostics& diagnostics);
    ImuTask(const ImuTask&) = delete;
    ImuTask(ImuTask&&) = delete;
    ImuTask& operator=(const ImuTask&) = delete;
    ImuTask& operator=(ImuTask&&) = delete;

    void start(); // core 1, priority 6
    void run();

   private:
    static void IRAM_ATTR int1_isr(void* arg);
    bool install_int1_isr();

    SharedState& shared_;
    Board& board_;
    Diagnostics& diagnostics_;
    bny::Estimator estimator_{};
    TaskHandle_t task_handle_ = nullptr;
};

} // namespace bnyfw
