#pragma once
// Shared task plumbing for the fw-idf service objects (was repeated in each
// service): a generic entry trampoline (the service's run() is its task body)
// and one pinned-create helper. Returns false on failure; callers log with
// their own tag and keep booting (a missing non-critical task must not abort).
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include <cstdint>

namespace bnyfw::detail {

template <typename T> void task_trampoline(void* arg) {
    auto* self = static_cast<T*>(arg);
    if (self) self->run();
}

inline bool start_pinned_task(
    const char* name, TaskFunction_t entry, void* arg, uint32_t stack_depth, UBaseType_t priority, int core_id) {
    return xTaskCreatePinnedToCore(entry, name, stack_depth, arg, priority, nullptr, core_id) == pdPASS;
}

} // namespace bnyfw::detail
