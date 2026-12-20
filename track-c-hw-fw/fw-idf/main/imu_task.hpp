#pragma once
// IMU task: reads the LSM6DSV16X (driver owned by Board), runs the gravity estimator per sample and publishes
// the estimate to CtrlTask. Wakes on IMU_INT1 and polls at the IMU rate when the interrupt never fires.
#include "bny_estimator.hpp"
#include "board.hpp"
#include "diagnostics.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "immovable.hpp"
#include "shared_state.hpp"

namespace bnyfw {

class ImuTask : private Immovable {
   public:
    ImuTask(SharedState& shared, Board& board, Diagnostics& diagnostics);

    void start(); // core 1, priority 6
    void run();

   private:
    bool install_int1_isr();

    SharedState& shared_;
    Board& board_;
    Diagnostics& diagnostics_;
    bny::Estimator estimator_{};
    TaskHandle_t task_handle_ = nullptr;
};

} // namespace bnyfw
