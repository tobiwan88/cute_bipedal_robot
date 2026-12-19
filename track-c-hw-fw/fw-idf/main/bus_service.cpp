#include "bus_service.hpp"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include <cstdint>

static const char* TAG = "bunny";

namespace bnyfw {

BusService::BusService(SharedState& shared) : shared_(shared) {}

void BusService::start() {
    if (!detail::start_pinned_task("bus", &detail::task_trampoline<BusService>, this, 4096, 3, bny_pins::kCoreIo))
        ESP_LOGE(TAG, "bus: task create failed");
}

// Ping only: NO sync-write, NO torque enable, NO register writes, ever (SERVO_EN
// stays low). 0 replies is the correct signal while servos are unpowered.
void BusService::run() {
    const bool lok = bnyhw::sts_uart_init(
        lhal_, UART_NUM_1, bny_pins::PIN_BUS_L_TX, bny_pins::PIN_BUS_L_RX, bny_pins::PIN_BUS_L_TX_EN_N);
    const bool rok = bnyhw::sts_uart_init(
        rhal_, UART_NUM_2, bny_pins::PIN_BUS_R_TX, bny_pins::PIN_BUS_R_RX, bny_pins::PIN_BUS_R_TX_EN_N);
    if (!lok || !rok) {
        ESP_LOGE(TAG, "bus: UART init failed (L=%d, R=%d)", lok, rok);
        vTaskDelete(nullptr);
        return;
    }
    ESP_LOGI(TAG, "bus: UART1/UART2 up at 1 Mbaud (ping only)");

    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        int lrep = 0, rrep = 0;
        uint16_t mask = 0;
        for (uint8_t id = 1; id <= 5; ++id) {
            if (sts_ping(&lhal_.hal, id) == 0) {
                ++lrep;
            } else {
                mask = (uint16_t)(mask | (1u << (id - 1)));
            }
            if (sts_ping(&rhal_.hal, id) == 0) {
                ++rrep;
            } else {
                mask = (uint16_t)(mask | (1u << (id - 1 + 5)));
            }
        }
        shared_.set_servo_fault_mask(mask);
        ESP_LOGI(TAG, "bus L replies %d/5", lrep);
        ESP_LOGI(TAG, "bus R replies %d/5", rrep);
        (void)xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(1000));
    }
}

} // namespace bnyfw
