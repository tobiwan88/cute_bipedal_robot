#pragma once
// Log drain task (the Zephyr processing thread, minimized): pops deferred
// records from bny::g_logger and formats them via EspLogBackend to the
// console. Lowest IO priority; producers (tasks/ISR) never format or block
// on output. Also reports ring drops as a synthetic record so loss is
// visible instead of silent.
#include "esp_log_backend.hpp"

namespace bnyfw {

class LogService {
   public:
    LogService() = default;
    LogService(const LogService&) = delete;
    LogService(LogService&&) = delete;
    LogService& operator=(const LogService&) = delete;
    LogService& operator=(LogService&&) = delete;

    void start(); // pinned core0, prio 2, stack 3072
    void run();   // drain loop

   private:
    EspLogBackend backend_;
    uint32_t last_dropped_ = 0;
};

} // namespace bnyfw
