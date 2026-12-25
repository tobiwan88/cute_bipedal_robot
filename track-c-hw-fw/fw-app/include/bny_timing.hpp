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
    DurationMicroseconds max_jitter{};
    DurationMicroseconds total_busy{};
    DurationMicroseconds max_busy{};

    [[nodiscard]] DurationMicroseconds avg_busy() const {
        return DurationMicroseconds{count ? total_busy.value / count : 0};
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
        if ((now - window_start_).value >= 1'000'000) {
            report = std::exchange(window_, {});
            window_start_ = now;
        }
        if (previous_) {
            const DurationMicroseconds jitter{std::abs((now - *previous_).value - period_us_)};
            window_.max_jitter = std::max(window_.max_jitter, jitter);
        }
        previous_ = now;
        ++window_.count;
        return report;
    }

    void finish(MonotonicMicroseconds now) {
        if (!previous_) return;
        const auto busy = now - *previous_;
        window_.total_busy.value += busy.value;
        window_.max_busy = std::max(window_.max_busy, busy);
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
