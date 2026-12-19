#include "esp_log_backend.hpp"

#include "esp_log.h"
#include <cstdio>

namespace bnyfw {
namespace {

esp_log_level_t to_esp_level(bny::LogLevel level) {
    switch (level) {
    case bny::LogLevel::Error:
        return ESP_LOG_ERROR;
    case bny::LogLevel::Warn:
        return ESP_LOG_WARN;
    case bny::LogLevel::Debug:
        return ESP_LOG_DEBUG;
    case bny::LogLevel::Info:
    default:
        return ESP_LOG_INFO;
    }
}

} // namespace

void EspLogBackend::emit(const bny::LogRecord& record) {
    char buf[224];
    const size_t len = bny::format_log_message(record, buf, sizeof(buf));
    // Suffix "[file:line]" (basename only — full paths are host noise and
    // ESP-IDF hides them anyway) bounded to the remaining buffer space.
    std::snprintf(buf + len, sizeof(buf) - len, " [%s:%u]", bny::log_basename(record.file), (unsigned)record.line);
    esp_log_write(to_esp_level(record.level), record.tag, "%s", buf);
}

} // namespace bnyfw
