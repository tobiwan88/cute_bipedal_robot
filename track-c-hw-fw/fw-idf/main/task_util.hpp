#pragma once
// Task plumbing shared by the service objects: an entry trampoline (the service's run() is its task body), a
// pinned-create helper, and the millisecond clock. Callers log failures with their own tag and keep booting.
#include "bny_units.hpp"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "tasks.hpp"
#include <cstdint>

namespace bnyfw {

inline bny::MonotonicMicroseconds now_microseconds() {
    return bny::MonotonicMicroseconds{esp_timer_get_time()};
}

inline bny::Milliseconds now_milliseconds() {
    return bny::Milliseconds{static_cast<std::uint64_t>(esp_timer_get_time() / 1000)};
}

namespace detail {

template <typename T> void task_trampoline(void* arg) {
    auto* self = static_cast<T*>(arg);
    if (self) self->run();
}

template <typename T> bool start_task(const TaskSpec& spec, T& self, TaskHandle_t* handle = nullptr) {
    return xTaskCreatePinnedToCore(
               &task_trampoline<T>, spec.name, spec.stack_bytes, &self, spec.priority, handle, spec.core) == pdPASS;
}

} // namespace detail
} // namespace bnyfw
