#pragma once
// ESP-IDF console backend for the bny deferred logger: formats records in
// drain context and forwards them through esp_log_write (whose own level
// filtering is set to Error only for vendor tags — see app_main — so our
// records pass through untouched). This is the ONLY place that talks to
// ESP_LOG; everything else enqueues into bny::g_logger.
#include "bny_log.hpp"
#include <array>
#include <cstddef>

namespace bnyfw {

class EspLogBackend {
   public:
    void emit(const bny::LogRecord& record);
};

static_assert(bny::LogBackend<EspLogBackend>);

} // namespace bnyfw
