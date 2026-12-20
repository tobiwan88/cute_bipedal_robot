#pragma once
#include "bny_bus.hpp"
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <optional>
#include <utility>

namespace bny {

// Unsigned subtraction handles rollover for batches shorter than one counter revolution.
constexpr std::uint32_t elapsed_cycles(std::uint32_t start, std::uint32_t end) {
    return end - start;
}

constexpr bool cycle_count_fits(std::int64_t elapsed_us, std::uint32_t cpu_mhz) {
    // The timer rounds to microseconds. Reserve the partial microsecond at the boundary.
    return cpu_mhz && elapsed_us >= 0 && elapsed_us < UINT32_MAX / cpu_mhz;
}

struct TimingWindow {
    std::uint32_t count = 0;
    std::int64_t max_jitter_us = 0;
    std::int64_t total_busy_us = 0;
    std::int64_t max_busy_us = 0;

    [[nodiscard]] std::int64_t avg_busy_us() const {
        return count ? total_busy_us / count : 0;
    }
};

// One writer per task. Close the previous window before recording this start,
// so logging the report is charged to the new window. Never replay missed reports.
class LoopTiming {
   public:
    explicit LoopTiming(Microseconds period) : period_us_(period.value) {}

    [[nodiscard]] std::optional<TimingWindow> begin(MonotonicMicroseconds now) {
        std::optional<TimingWindow> report;
        if (!window_.count) window_start_ = now;
        if (elapsed_microseconds(now, window_start_) >= 1'000'000) {
            report = std::exchange(window_, {});
            window_start_ = now;
        }
        if (previous_) {
            const auto jitter = std::abs(elapsed_microseconds(now, *previous_) - period_us_);
            window_.max_jitter_us = std::max(window_.max_jitter_us, jitter);
        }
        previous_ = now;
        ++window_.count;
        return report;
    }

    void finish(MonotonicMicroseconds now) {
        if (!previous_) return;
        const auto busy = elapsed_microseconds(now, *previous_);
        window_.total_busy_us += busy;
        window_.max_busy_us = std::max(window_.max_busy_us, busy);
    }

   private:
    std::int64_t period_us_;
    MonotonicMicroseconds window_start_{};
    std::optional<MonotonicMicroseconds> previous_;
    TimingWindow window_;
};

enum class ImuRead { Sample, NotReady, Error };

template <typename T> constexpr ImuRead imu_read_status(const BusResult<T>& sample) {
    if (sample) return ImuRead::Sample;
    return sample.error().kind == BusError::NotReady ? ImuRead::NotReady : ImuRead::Error;
}

struct ImuCounts {
    std::uint32_t samples = 0;
    std::uint32_t not_ready = 0;
    std::uint32_t read_failures = 0;
    std::uint32_t coalesced_notifications = 0;

    void record(ImuRead status, std::uint32_t notifications) {
        if (status == ImuRead::Sample) ++samples;
        if (status == ImuRead::NotReady) ++not_ready;
        if (status == ImuRead::Error) ++read_failures;
        if (notifications > 1) coalesced_notifications += notifications - 1;
    }
};

} // namespace bny
