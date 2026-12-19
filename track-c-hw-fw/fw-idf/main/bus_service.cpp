#include "bus_service.hpp"

#include "bny_log.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include <array>
#include <cstdint>

static const char* TAG = "bus"; // log module tag

namespace bnyfw {
namespace {

// Servo ids per bus; fault-bit offset per bus (L -> bits 0..4, R -> bits 5..9).
constexpr std::array<bny::ServoId, 5> kServoIds{
    bny::ServoId{1}, bny::ServoId{2}, bny::ServoId{3}, bny::ServoId{4}, bny::ServoId{5}};
constexpr std::array<uint16_t, 2> kFaultBitOffset{0, 5};

} // namespace

BusService::BusService(SharedState& shared, Board& board) : shared_(shared), board_(board) {}

void BusService::start() {
    if (!detail::start_pinned_task("bus", &detail::task_trampoline<BusService>, this, 4096, 3, bny_pins::kCoreIo))
        BNY_LOGE(TAG, "task create failed");
}

void BusService::run() {
    if (auto rc = board_.init_servo_buses(); !rc) {
        BNY_LOGE(TAG, "UART init failed (kind %d)", (int)rc.error().kind);
        vTaskDelete(nullptr);
        return;
    }
    BNY_LOGI(TAG, "UART1/UART2 up at 1 Mbaud (ping only)");

    auto& buses = board_.servo_buses(); // [0] = L, [1] = R (pins.hpp kServoBuses)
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
        BNY_LOGI(TAG, "bus L replies %d/5", replies[0]);
        BNY_LOGI(TAG, "bus R replies %d/5", replies[1]);
        (void)xTaskDelayUntil(&last_wake, pdMS_TO_TICKS(1000));
    }
}

} // namespace bnyfw
