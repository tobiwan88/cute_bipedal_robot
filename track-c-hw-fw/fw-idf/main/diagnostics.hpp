#pragma once
// Periodic loop statistics, formatted and logged from a low-priority task so the control and IMU loops never
// wait on the console.
#include "bny_controller.hpp"
#include "bny_timing.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include <variant>

namespace bnyfw {

struct CtrlReport {
    bny::TimingWindow timing;
    unsigned overruns;
    bool policy_ran;
    bny::MotionBlock blocked_by;
};

struct ImuReport {
    bny::TimingWindow timing;
    bny::ImuCounts counts;
};

class Diagnostics {
   public:
    Diagnostics() = default;
    Diagnostics(const Diagnostics&) = delete;
    Diagnostics(Diagnostics&&) = delete;
    Diagnostics& operator=(const Diagnostics&) = delete;
    Diagnostics& operator=(Diagnostics&&) = delete;

    void start(); // core 0, priority 1
    void run();
    // Never blocks; a report is dropped when the logger is behind.
    void post(const CtrlReport& report) {
        enqueue(Report{report});
    }
    void post(const ImuReport& report) {
        enqueue(Report{report});
    }

   private:
    using Report = std::variant<CtrlReport, ImuReport>;
    void enqueue(const Report& report);

    QueueHandle_t queue_ = nullptr;
};

} // namespace bnyfw
