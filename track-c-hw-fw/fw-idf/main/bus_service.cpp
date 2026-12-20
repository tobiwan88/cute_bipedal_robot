#include "bus_service.hpp"

#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include <array>
#include <cstdint>

constexpr const char* kTag = "bus";

namespace bnyfw {
namespace {

// Servo ids per bus; fault-bit offset per bus (L -> bits 0..4, R -> bits 5..9).
constexpr std::array<bny::ServoId, bny_pins::kServosPerBus> kServoIds{
    bny::ServoId{1}, bny::ServoId{2}, bny::ServoId{3}, bny::ServoId{4}, bny::ServoId{5}};
constexpr std::array<uint16_t, 2> kFaultBitOffset{0, bny_pins::kServosPerBus};

} // namespace

BusService::BusService(SharedState& shared, Board& board) : shared_(shared), board_(board) {}

void BusService::start() {
    if (!detail::start_pinned_task("bus", &detail::task_trampoline<BusService>, this, 4096, 3, bny_pins::kCoreIo))
        ESP_LOGE(kTag, "task create failed");
}

void BusService::run() {
    if (auto rc = board_.init_servo_buses(); !rc) {
        ESP_LOGE(kTag, "UART init failed (kind %d)", static_cast<int>(rc.error().kind));
        vTaskDelete(nullptr);
        return;
    }
    ESP_LOGI(kTag, "UART1/UART2 up at 1 Mbaud (ping only)");

    auto& buses = board_.servo_buses(); // [0] = L, [1] = R
    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        uint16_t mask = 0;
        int replies[2] = {0, 0};
        for (std::size_t bus_idx = 0; bus_idx < buses.size(); ++bus_idx) {
            for (std::size_t i = 0; i < kServoIds.size(); ++i) {
                if (buses[bus_idx].ping(kServoIds[i])) {
                    ++replies[bus_idx];
                } else {
                    mask = static_cast<uint16_t>(mask | (1u << (kFaultBitOffset[bus_idx] + i)));
                }
            }
        }
        shared_.set_servo_fault_mask(mask);
        ESP_LOGI(kTag, "bus L replies %d/%u", replies[0], static_cast<unsigned>(bny_pins::kServosPerBus));
        ESP_LOGI(kTag, "bus R replies %d/%u", replies[1], static_cast<unsigned>(bny_pins::kServosPerBus));
        (void)xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(1000));
    }
}

} // namespace bnyfw
