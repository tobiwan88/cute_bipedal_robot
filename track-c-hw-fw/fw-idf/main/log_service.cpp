#include "log_service.hpp"

#include "bny_log.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include <array>

namespace bnyfw {

void LogService::start() {
    (void)detail::start_pinned_task("log", &detail::task_trampoline<LogService>, this, 3072, 2, bny_pins::kCoreIo);
    // Failure is not fatal: records keep ringing (and count drops) until a
    // later drain; there is no useful fallback output path at this level.
}

void LogService::run() {
    for (;;) {
        bny::g_logger.drain(backend_, 32);

        const uint32_t dropped = bny::g_logger.dropped_count();
        if (dropped != last_dropped_) {
            const uint32_t delta = dropped - last_dropped_;
            last_dropped_ = dropped;
            bny::LogRecord rec;
            rec.format = "logger: %u record(s) dropped (ring full)";
            rec.tag = "log";
            rec.level = bny::LogLevel::Warn;
            rec.argc = 1;
            rec.args[0] = delta;
            backend_.emit(rec);
        }

        // Producers never notify (enqueue must stay lock-light); poll at
        // 20 ms — logger latency is irrelevant next to the 10 Hz telem push.
        (void)ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(20));
    }
}

} // namespace bnyfw
