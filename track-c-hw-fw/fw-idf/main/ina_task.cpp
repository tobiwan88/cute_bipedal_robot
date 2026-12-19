#include "ina_task.hpp"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"
#include "task_util.hpp"

static const char* TAG = "bunny";

namespace bnyfw {

InaTask::InaTask(SharedState& shared, Board& board) : shared_(shared), board_(board) {}

void InaTask::start() {
    if (!detail::start_pinned_task("ina", &detail::task_trampoline<InaTask>, this, 4096, 3, bny_pins::kCoreIo))
        ESP_LOGE(TAG, "ina226: task create failed");
}

void InaTask::alert_isr(void* arg) {
    auto* self = static_cast<InaTask*>(arg);
    if (!self || !self->task_handle_) return;
    BaseType_t woken = pdFALSE;
    xTaskNotifyFromISR(self->task_handle_, 0, eNoAction, &woken);
    if (woken == pdTRUE) portYIELD_FROM_ISR();
}

bool InaTask::install_alert_isr() {
    task_handle_ = xTaskGetCurrentTaskHandle();
    // ALERT is active-low (board pull-up on the net; internal pull-up enabled too
    // so the line idles high while the board is unpowered). No register writes.
    return detail::install_gpio_event_isr(bny_pins::PIN_INA_ALERT, GPIO_INTR_NEGEDGE, &InaTask::alert_isr, this, true);
}

void InaTask::run() {
    if (auto rc = board_.init_ina(); !rc) {
        ESP_LOGE(TAG, "ina226: I2C init failed (kind %d)", (int)rc.error().kind);
        vTaskDelete(nullptr);
        return;
    }
    auto& ina = board_.ina();
    if (auto rc = ina.init()) { // checks mfr/die IDs, writes cal + config
        ESP_LOGI(TAG, "ina226: ina_init ok");
    } else {
        ESP_LOGW(TAG,
                 "ina226: ina_init failed kind=%d (expected until mainboard powered, continuing)",
                 (int)rc.error().kind);
    }

    if (install_alert_isr()) {
        ESP_LOGI(TAG, "ina226: ALERT GPIO3 ISR installed (event wake, 100 ms poll fallback)");
    } else {
        ESP_LOGW(TAG, "ina226: ALERT GPIO3 ISR install failed, polling fallback");
    }

    for (;;) {
        if (auto sample = ina.read()) shared_.publish_ina(*sample);
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(100)); // ALERT wake, or 100 ms poll (unchanged cadence)
    }
}

} // namespace bnyfw
