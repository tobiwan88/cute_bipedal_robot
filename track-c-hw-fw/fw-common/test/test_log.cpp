// Deferred-logger test: ring FIFO/drop behavior, compile-time + runtime
// level filtering, deferred formatting of every conversion used on target.
#include "bny_log.hpp"
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

using namespace bny;

#define TLOG(logger, level, tag, fmt, ...)                                                                             \
    logger.log_at<level>(tag, std::source_location::current(), fmt, ##__VA_ARGS__)

struct MemoryBackend {
    std::vector<std::string> lines;
    std::vector<LogRecord> records;

    void emit(const LogRecord& rec) {
        char buf[192];
        format_log_message(rec, buf, sizeof(buf));
        lines.emplace_back(buf);
        records.push_back(rec);
    }
};

static void check_fmt(const LogRecord& rec, const char* expected) {
    char buf[192];
    format_log_message(rec, buf, sizeof(buf));
    assert(std::strcmp(buf, expected) == 0);
}

int main() {
    // FIFO order + record contents (tag, level, source location).
    {
        Logger<8, LogLevel::Debug> log;
        TLOG(log, LogLevel::Info, "imu", "WHO_AM_I=0x%02X", 0x70);
        const int line_before = __LINE__ + 1;
        TLOG(log, LogLevel::Error, "bus", "pin %d failed (%s)", 9, "uart1");
        LogRecord rec;
        assert(log.pop(rec));
        assert(rec.level == LogLevel::Info && std::strcmp(rec.tag, "imu") == 0);
        assert(rec.line > 0 && std::strstr(log_basename(rec.file), "test_log.cpp") != nullptr);
        check_fmt(rec, "WHO_AM_I=0x70");
        assert(log.pop(rec));
        assert(rec.level == LogLevel::Error && rec.line == static_cast<uint32_t>(line_before + 1 - 1));
        check_fmt(rec, "pin 9 failed (uart1)");
        assert(!log.pop(rec));
        assert(log.dropped_count() == 0);
    }

    // Overflow drops (counted), oldest records survive.
    {
        Logger<4, LogLevel::Debug> log;
        for (int i = 0; i < 6; ++i)
            TLOG(log, LogLevel::Info, "t", "v=%d", i);
        assert(log.dropped_count() == 2);
        LogRecord rec;
        int expect = 0;
        while (log.pop(rec)) {
            char expected[16];
            std::snprintf(expected, sizeof(expected), "v=%d", expect++);
            char buf[32];
            format_log_message(rec, buf, sizeof(buf));
            assert(std::strcmp(buf, expected) == 0);
        }
        assert(expect == 4);
    }

    // Compile-time stripping: Debug on an Info-max logger never enqueues
    // (and the call is still type-checked: wrong arg types would not compile).
    {
        Logger<8, LogLevel::Info> log;
        TLOG(log, LogLevel::Debug, "t", "hidden %d %f", 1, 2.5);
        TLOG(log, LogLevel::Info, "t", "shown");
        assert(log.size() == 1);
        LogRecord rec;
        assert(log.pop(rec));
        check_fmt(rec, "shown");
    }

    // Runtime filtering is separate from dropping: filtered != dropped_count.
    {
        Logger<8, LogLevel::Debug> log;
        log.set_runtime_level(LogLevel::Warn);
        TLOG(log, LogLevel::Info, "t", "filtered out");
        TLOG(log, LogLevel::Error, "t", "kept");
        assert(log.size() == 1);
        assert(log.dropped_count() == 0);
        LogRecord rec;
        assert(log.pop(rec) && rec.level == LogLevel::Error);
        log.set_runtime_level(LogLevel::Debug);
        TLOG(log, LogLevel::Debug, "t", "now visible");
        assert(log.pop(rec) && rec.level == LogLevel::Debug);
    }

    // Deferred formatting: every conversion shape used in fw-idf logs.
    {
        Logger<16, LogLevel::Debug> log;
        TLOG(log, LogLevel::Info, "t", "neg %d pos %i uns %u hex %x HEX %X", -42, 7, 4000000000u, 255, 255);
        TLOG(log, LogLevel::Info, "t", "float %.2f plain %f exp %e", 3.14159, 2.5, 12345.0);
        TLOG(log, LogLevel::Info, "t", "width %8.2f left %-5d| char %c pct %%", 3.5, 42, 'x');
        TLOG(log, LogLevel::Info, "t", "size %zu long %ld llong %lld trunc %.3s", (size_t)17, -5L, -9LL, "abcdef");
        TLOG(log, LogLevel::Info, "t", "str %s null %s", "abc", nullptr);
        TLOG(log, LogLevel::Warn, "t", "no args");
        LogRecord rec;
        assert(log.pop(rec));
        check_fmt(rec, "neg -42 pos 7 uns 4000000000 hex ff HEX FF");
        assert(log.pop(rec));
        check_fmt(rec, "float 3.14 plain 2.500000 exp 1.234500e+04");
        assert(log.pop(rec));
        check_fmt(rec, "width     3.50 left 42   | char x pct %");
        assert(log.pop(rec));
        check_fmt(rec, "size 17 long -5 llong -9 trunc abc");
        assert(log.pop(rec));
        check_fmt(rec, "str abc null (null)");
        assert(log.pop(rec));
        check_fmt(rec, "no args");
        assert(!log.pop(rec));
    }

    // drain() through a backend concept instance.
    {
        Logger<8, LogLevel::Debug> log;
        TLOG(log, LogLevel::Info, "imu", "a %d", 1);
        TLOG(log, LogLevel::Info, "imu", "b %d", 2);
        MemoryBackend backend;
        assert(log.drain(backend, 16) == 2);
        assert(backend.lines.size() == 2 && backend.lines[0] == "a 1" && backend.lines[1] == "b 2");
        assert(backend.records[0].tag != nullptr && std::strcmp(backend.records[0].tag, "imu") == 0);
        assert(log.drain(backend, 16) == 0);
    }

    // Source location default argument captures this file/line at the call.
    {
        Logger<4, LogLevel::Debug> log;
        const int here = __LINE__;
        TLOG(log, LogLevel::Info, "t", "loc");
        LogRecord rec;
        assert(log.pop(rec));
        assert(rec.line == static_cast<uint32_t>(here + 1));
        assert(std::strstr(rec.file, "test_log.cpp") != nullptr);
    }

    std::printf("test_log: all passed\n");
    return 0;
}
