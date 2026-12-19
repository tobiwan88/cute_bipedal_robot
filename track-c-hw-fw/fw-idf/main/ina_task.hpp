#pragma once
// INA226 task: I2C current/voltage sensing (R1/D75 modules, R6 split from
// sensor_tasks). Owns its HAL ctx/hal and publishes the latest sample into
// SharedState. Wakes on INA_ALERT (GPIO3) and falls back to 100 ms polling when
// the interrupt never fires; an ISR install failure degrades to polling only,
// never blocks boot.
#include "bny_drivers.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "ina226.h"
#include "shared_state.hpp"

namespace bnyfw {

class InaTask {
   public:
    explicit InaTask(SharedState& shared);
    InaTask(const InaTask&) = delete;
    InaTask(InaTask&&) = delete;
    InaTask& operator=(const InaTask&) = delete;
    InaTask& operator=(InaTask&&) = delete;

    void start(); // pinned core0, prio 3, stack 4096 (R2 pinning)
    void run();   // ina_task loop body (ALERT wake + 100 ms poll fallback)

   private:
    static void IRAM_ATTR alert_isr(void* arg);
    bool install_alert_isr();

    SharedState& shared_;
    bnyhw::InaHal ina_;                  // owns its ctx; hal.ctx points at ina_.ctx
    TaskHandle_t task_handle_ = nullptr; // set at run() start; target of xTaskNotifyFromISR
};

} // namespace bnyfw
