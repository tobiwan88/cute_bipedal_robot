#pragma once
// INA226 task: publishes battery voltage and current (driver owned by Board). Wakes on INA_ALERT and polls
// every 100 ms when the alert never fires.
#include "board.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "shared_state.hpp"

namespace bnyfw {

class InaTask {
   public:
    InaTask(SharedState& shared, Board& board);
    InaTask(const InaTask&) = delete;
    InaTask(InaTask&&) = delete;
    InaTask& operator=(const InaTask&) = delete;
    InaTask& operator=(InaTask&&) = delete;

    void start(); // core 0, priority 3
    void run();

   private:
    static void IRAM_ATTR alert_isr(void* arg);
    bool install_alert_isr();

    SharedState& shared_;
    Board& board_;
    TaskHandle_t task_handle_ = nullptr; // target of xTaskNotifyFromISR
};

} // namespace bnyfw
