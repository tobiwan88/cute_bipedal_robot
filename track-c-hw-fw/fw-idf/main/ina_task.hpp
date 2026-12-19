#pragma once
// INA226 task: I2C current/voltage sensing (bus/driver owned by Board).
// Publishes the latest sample into SharedState. Wakes on INA_ALERT (GPIO3)
// and falls back to 100 ms polling when the interrupt never fires; an ISR
// install failure degrades to polling only, never blocks boot.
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

    void start(); // pinned core0, prio 3, stack 4096 (R2 pinning)
    void run();   // ALERT wake + 100 ms poll fallback loop

   private:
    static void IRAM_ATTR alert_isr(void* arg);
    bool install_alert_isr();

    SharedState& shared_;
    Board& board_;
    TaskHandle_t task_handle_ = nullptr; // set at run() start; target of xTaskNotifyFromISR
};

} // namespace bnyfw
