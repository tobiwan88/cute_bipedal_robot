#pragma once
// INA226 task: publishes battery voltage and current (driver owned by Board). Wakes on INA_ALERT and polls
// every 100 ms when the alert never fires.
#include "board.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "immovable.hpp"
#include "shared_state.hpp"

namespace bnyfw {

class InaTask : private Immovable {
   public:
    InaTask(SharedState& shared, Board& board);

    void start(); // core 0, priority 3
    void run();

   private:
    bool install_alert_isr();

    SharedState& shared_;
    Board& board_;
    TaskHandle_t task_handle_ = nullptr;
};

} // namespace bnyfw
