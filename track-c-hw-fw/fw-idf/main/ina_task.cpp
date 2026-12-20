#include "ina_task.hpp"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"
#include "task_util.hpp"

constexpr const char* kTag = "ina226";

namespace bnyfw {

InaTask::InaTask(SharedState& shared, Board& board) : shared_(shared), board_(board) {}

void InaTask::start() {
    if (!detail::start_pinned_task("ina", &detail::task_trampoline<InaTask>, this, 4096, 3, bny_pins::kCoreIo))
        ESP_LOGE(kTag, "task create failed");
}

bool InaTask::install_alert_isr() {
    task_handle_ = xTaskGetCurrentTaskHandle();
    // ALERT is active-low; the internal pull-up keeps the line high while the board is unpowered.
    return detail::install_gpio_event_isr(
        bny_pins::PIN_INA_ALERT, GPIO_INTR_NEGEDGE, &detail::wake_task_isr, &task_handle_, true);
}

void InaTask::run() {
    if (auto rc = board_.init_ina(); !rc) {
        ESP_LOGE(kTag, "I2C init failed (kind %d)", static_cast<int>(rc.error().kind));
        vTaskDelete(nullptr);
        return;
    }
    auto& ina = board_.ina();
    if (auto rc = ina.init()) { // checks mfr/die IDs, writes cal + config
        ESP_LOGI(kTag, "ina_init ok");
    } else {
        ESP_LOGW(kTag,
                 "ina_init failed kind=%d (expected until mainboard powered, continuing)",
                 static_cast<int>(rc.error().kind));
    }

    if (install_alert_isr()) {
        ESP_LOGI(kTag,
                 "ALERT GPIO%d ISR installed (event wake, 100 ms poll fallback)",
                 static_cast<int>(bny_pins::PIN_INA_ALERT));
    } else {
        ESP_LOGW(kTag, "ALERT GPIO%d ISR install failed, polling fallback", static_cast<int>(bny_pins::PIN_INA_ALERT));
    }

    for (;;) {
        if (auto sample = ina.read()) shared_.publish_ina(*sample);
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(100));
    }
}

} // namespace bnyfw
