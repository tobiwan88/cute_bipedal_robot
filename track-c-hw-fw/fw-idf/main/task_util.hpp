#pragma once
// Task plumbing shared by the service objects: an entry trampoline (the service's run() is its task body), a
// pinned-create helper, and the millisecond clock. Callers log failures with their own tag and keep booting.
#include "bny_units.hpp"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <cstdint>

namespace bnyfw {

inline bny::Milliseconds now_milliseconds() {
    return bny::Milliseconds{static_cast<uint64_t>(esp_timer_get_time() / 1000)};
}

namespace detail {

template <typename T> void task_trampoline(void* arg) {
    auto* self = static_cast<T*>(arg);
    if (self) self->run();
}

inline bool start_pinned_task(const char* name,
                              TaskFunction_t entry,
                              void* arg,
                              uint32_t stack_depth,
                              UBaseType_t priority,
                              int core_id,
                              TaskHandle_t* handle = nullptr) {
    return xTaskCreatePinnedToCore(entry, name, stack_depth, arg, priority, handle, core_id) == pdPASS;
}

} // namespace detail
} // namespace bnyfw
