#include "bny_timing.hpp"
#include <cassert>
#include <cstdint>

static_assert(bny::elapsed_cycles(100, 120) == 20);
static_assert(bny::elapsed_cycles(UINT32_MAX - 9, 10) == 20);

static_assert(!bny::cycle_count_fits(100, 0));
static_assert(bny::cycle_count_fits(UINT32_MAX / 320 - 1, 320));
static_assert(!bny::cycle_count_fits(UINT32_MAX / 320, 320));

int main() {
    bny::LoopTiming control(bny::Microseconds{20'000});
    const auto at = [](std::int64_t us) { return bny::MonotonicMicroseconds{us}; };
    control.finish(at(0));
    constexpr std::int64_t start = 6'000'000'000;
    for (int i = 0; i < 50; ++i) {
        const auto now = start + i * 20'000 + (i == 2 ? 150 : 0);
        assert(!control.begin(at(now)));
        control.finish(at(now + (i == 4 ? 600 : 100)));
    }
    const auto report = control.begin(at(start + 1'000'500));
    assert(report && report->count == 50 && report->avg_busy() == bny::DurationMicroseconds{110});
    assert(report->max_busy == bny::DurationMicroseconds{600} && report->max_jitter == bny::DurationMicroseconds{150});
    control.finish(at(start + 1'000'800));
    // Retain the interval across a window boundary. A stall triggers just one report.
    const auto next = control.begin(at(start + 5'000'000));
    assert(next && next->count == 1 && next->max_jitter == bny::DurationMicroseconds{500});
    assert(next->avg_busy() == bny::DurationMicroseconds{300} && next->max_busy == bny::DurationMicroseconds{300});
    assert(!control.begin(at(start + 5'020'000)));

    bny::LoopTiming imu(bny::Microseconds{1000});
    bny::ImuCounts counts;
    for (int i = 0; i < 1000; ++i) {
        assert(!imu.begin(at(i * 1000)));
        counts.record(bny::ImuRead::Error, i == 0 ? 4 : 0);
    }
    const auto failed = imu.begin(at(1'000'000));
    assert(failed && failed->count == counts.read_failures && failed->max_jitter == bny::DurationMicroseconds{0});
    assert(counts.coalesced_notifications == 3);
    const bny::BusResult<int> pending = std::unexpected(bny::bus_failure(bny::BusError::NotReady));
    const bny::BusResult<int> failed_read = std::unexpected(bny::bus_failure(bny::BusError::ShortTransfer));
    assert(bny::imu_read_status(failed_read) == bny::ImuRead::Error);
    counts.record(bny::imu_read_status(pending), 0);
    assert(counts.not_ready == 1);
    assert(counts.samples == 0 && counts.read_failures == 1000);
    counts.record(bny::imu_read_status(bny::BusResult<int>{42}), 1);
    assert(counts.samples == 1);
    assert(counts.read_failures == 1000 && counts.coalesced_notifications == 3);
}
