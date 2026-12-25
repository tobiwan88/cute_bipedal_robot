#include "imu_task.hpp"

#include "bny_timing.hpp"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "sensor_isr.hpp"
#include "task_util.hpp"
#include <cstdint>

namespace bnyfw {
namespace {

constexpr const char* kTag = "imu";

constexpr TickType_t kPollTimeoutTicks = pdMS_TO_TICKS(1000 / bny::kLsmOutputDataRateHz);
static_assert(kPollTimeoutTicks >= 1, "FreeRTOS tick (CONFIG_FREERTOS_HZ) is too slow for the IMU rate");

} // namespace

ImuTask::ImuTask(SharedState& shared, Board& board, DiagnosticsTask& diagnostics)
    : shared_(shared), board_(board), diagnostics_(diagnostics) {}

void ImuTask::start() {
    if (!detail::start_task(tasks::kImu, *this)) ESP_LOGE(kTag, "task create failed");
}

bool ImuTask::install_int1_isr() {
    task_handle_ = xTaskGetCurrentTaskHandle();
    return detail::install_gpio_event_isr(
        pins::kImuInt1, GPIO_INTR_POSEDGE, &detail::wake_task_isr, &task_handle_, detail::PullUp::Disabled);
}

void ImuTask::run() {
    if (auto rc = board_.init_imu(); !rc) {
        ESP_LOGE(kTag, "SPI3 init failed (%s)", bny::to_string(rc.error().kind).data());
        vTaskDelete(nullptr);
        return;
    }
    auto& imu = board_.imu();
    if (auto id = imu.who_am_i()) {
        ESP_LOGI(kTag, "WHO_AM_I=0x%02X (expect 0x%02X LSM6DSV16X)", *id, bny::kLsmWhoAmIId);
    } else {
        ESP_LOGW(kTag, "WHO_AM_I read failed (expected while mainboard unpowered)");
    }
    if (auto init = imu.init(); !init) {
        ESP_LOGE(kTag, "imu init failed %s, reboot after checking power", bny::to_string(init.error().kind).data());
        vTaskDelete(nullptr);
        return;
    }

    // A latched data-ready line raises no new edge while still high, so the wait also polls at the IMU rate.
    if (install_int1_isr()) {
        ESP_LOGI(kTag, "INT1 GPIO%d ISR installed (event wake, poll fallback)", pins::pin_number(pins::kImuInt1));
    } else {
        ESP_LOGW(kTag, "INT1 GPIO%d ISR install failed, polling fallback", pins::pin_number(pins::kImuInt1));
    }

    bny::LoopTiming timing(bny::Microseconds{1'000'000 / bny::kLsmOutputDataRateHz});
    bny::ImuCounts counts;
    std::uint32_t notifications = 0;
    bny::SampleClock clock;
    for (;;) {
        const auto now = now_microseconds();
        const auto report = timing.begin(now);
        const auto sample = imu.read();
        if (sample) {
            if (const auto interval = clock.accept(now)) {
                estimator_.update(sample->acceleration, sample->angular_velocity, interval->dt);
                shared_.publish_estimate(bny::EstimateSnapshot{.gravity_direction = estimator_.gravity(),
                                                               .angular_velocity = sample->angular_velocity,
                                                               .initialized = estimator_.initialized(),
                                                               .sampled_at = interval->earliest});
            } else {
                estimator_ = bny::GravityEstimator{};
                shared_.publish_estimate({});
            }
        }
        if (report) {
            diagnostics_.post(ImuReport{*report, counts});
            counts = {};
        }
        counts.record(bny::imu_read_status(sample), notifications);
        notifications = ulTaskNotifyTake(pdTRUE, kPollTimeoutTicks);
    }
}

} // namespace bnyfw
