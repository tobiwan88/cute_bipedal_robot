#pragma once
// Deferred logging core, modeled on the Zephyr logging subsystem and
// stripped to what this firmware needs:
//
//   * Modules are plain string tags ("imu", "bus", ...) passed per call —
//     no registration macros, no module state.
//   * Levels Error<Warn<Info<Debug with two filters: a compile-time
//     maximum (template parameter; if constexpr strips the call entirely
//     while still syntax-checking it) and a runtime level (atomic).
//   * Deferred formatting: a log call only copies the (format, tag, file,
//     line) pointers plus up to 4 arguments as raw 64-bit slots into a
//     static ring. No snprintf, no float formatting, no allocation on the
//     caller's path — safe (drop-counted) from task and ISR context alike.
//     A low-priority drain (LogTask on target, explicit drain() in tests)
//     pops records and hands them to a backend that formats off the
//     critical path.
//   * Backends are a concept (emit(const LogRecord&)): ESP-IDF console on
//     target, a memory/string backend in host tests; a UART/BLE backend is
//     just another type satisfying the concept.
//
// Multi-producer safety: push/pop serialize on a bounded spinlock that is
// only ever try-acquired by producers — contention drops the record
// (counted via dropped_count()) instead of blocking or corrupting the ring.
// String arguments must outlive the record (string literals do); the format
// string likewise (literals/static storage only).
#include <array>
#include <atomic>
#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <source_location>
#include <string_view>
#include <type_traits>

namespace bny {

enum class LogLevel : std::uint8_t { Error = 0, Warn = 1, Info = 2, Debug = 3 };

constexpr int level_value(LogLevel level) {
    return static_cast<int>(level);
}
constexpr char level_char(LogLevel level) {
    return level == LogLevel::Error ? 'E' : level == LogLevel::Warn ? 'W' : level == LogLevel::Info ? 'I' : 'D';
}

struct LogRecord {
    static constexpr std::size_t kMaxArgs = 6;

    const char* format = "";
    const char* tag = "";
    const char* file = ""; // std::source_location::file_name() of the call site
    uint32_t line = 0;
    LogLevel level = LogLevel::Info;
    uint8_t argc = 0;
    std::array<uint64_t, kMaxArgs> args{}; // ints sign-extended, floats as double bits, ptrs as uintptr

    bool operator==(const LogRecord&) const = default;
};

template <typename T>
concept LogBackend = requires(T& backend, const LogRecord& record) { backend.emit(record); };

namespace detail {

constexpr uint64_t to_bits(std::nullptr_t) {
    return 0;
}

template <typename T> constexpr uint64_t to_bits(T value) {
    using U = std::decay_t<T>;
    if constexpr (std::is_same_v<U, std::string_view>) {
        return to_bits(value.data());
    } else if constexpr (std::is_pointer_v<U>) {
        return static_cast<uint64_t>(reinterpret_cast<uintptr_t>(value));
    } else if constexpr (std::is_floating_point_v<U>) {
        return std::bit_cast<uint64_t>(static_cast<double>(value));
    } else if constexpr (std::is_integral_v<U>) {
        return static_cast<uint64_t>(static_cast<int64_t>(value)); // sign-extend
    } else {
        static_assert(std::is_pointer_v<U> || std::is_integral_v<U> || std::is_floating_point_v<U>,
                      "bny log: argument must be integral, floating-point, a pointer, or string_view");
        return 0;
    }
}

// Bounded spinlock: try-acquire for producers (drop on contention, so an ISR
// producer can never deadlock against the task it interrupted), blocking
// acquire only for the (task-context) drain side.
class SpinLock {
   public:
    bool try_lock() {
        return !locked_.exchange(true, std::memory_order_acquire);
    }
    void lock() {
        while (!try_lock()) {
        }
    }
    void unlock() {
        locked_.store(false, std::memory_order_release);
    }

   private:
    std::atomic<bool> locked_{false};
};

struct SpinGuard {
    explicit SpinGuard(SpinLock& lock) : lock_(lock) {
        lock_.lock();
    }
    ~SpinGuard() {
        lock_.unlock();
    }
    SpinGuard(const SpinGuard&) = delete;
    SpinGuard& operator=(const SpinGuard&) = delete;

   private:
    SpinLock& lock_;
};

} // namespace detail

template <size_t Capacity = 64, LogLevel CompileMax = LogLevel::Info> class Logger {
   public:
    static_assert(Capacity >= 2, "bny log: ring needs at least 2 slots");

    Logger() = default;
    Logger(const Logger&) = delete;
    Logger& operator=(const Logger&) = delete;

    // Runtime level filter (values above it are dropped before enqueue).
    void set_runtime_level(LogLevel level) {
        runtime_level_.store(level, std::memory_order_relaxed);
    }
    [[nodiscard]] LogLevel runtime_level() const {
        return runtime_level_.load(std::memory_order_relaxed);
    }

    [[nodiscard]] uint32_t dropped_count() const {
        return dropped_.load(std::memory_order_relaxed);
    }
    [[nodiscard]] size_t size() const {
        return count_.load(std::memory_order_relaxed);
    }

    // Callers pass std::source_location::current() explicitly (the BNY_LOG*
    // macros do): a default argument would expand inside this header, and a
    // defaulted parameter after a parameter pack cannot be deduced reliably.
    template <LogLevel Level, typename... Args>
    void log_at(const char* tag, std::source_location loc, const char* format, Args... args) {
        if constexpr (level_value(Level) <= level_value(CompileMax)) {
            static_assert(sizeof...(Args) <= LogRecord::kMaxArgs,
                          "bny log: at most 6 arguments per record (split the call)");
            if (level_value(Level) > level_value(runtime_level_.load(std::memory_order_relaxed))) return;
            LogRecord record;
            record.format = format;
            record.tag = tag;
            record.file = loc.file_name();
            record.line = loc.line();
            record.level = Level;
            record.argc = static_cast<uint8_t>(sizeof...(Args));
            std::size_t i = 0;
            ((record.args[i++] = detail::to_bits(args)), ...);
            push(record);
        } else {
            // Below the compile-time floor: arguments are still fully
            // type-checked above, the statement costs nothing.
            (void)sizeof...(args);
        }
    }

    // Pop the oldest record (drain side). Returns false when empty.
    bool pop(LogRecord& out) {
        detail::SpinGuard guard(lock_);
        if (count_.load(std::memory_order_relaxed) == 0) return false;
        out = ring_[tail_];
        tail_ = (tail_ + 1) % Capacity;
        count_.fetch_sub(1, std::memory_order_relaxed);
        return true;
    }

    // Format+emit up to max_records records via backend; returns the count emitted.
    template <LogBackend Backend> size_t drain(Backend& backend, size_t max_records) {
        size_t emitted = 0;
        LogRecord record;
        while (emitted < max_records && pop(record)) {
            backend.emit(record);
            ++emitted;
        }
        return emitted;
    }

   private:
    void push(const LogRecord& record) {
        if (!lock_.try_lock()) { // contended (likely ISR vs drain): drop, never block
            dropped_.fetch_add(1, std::memory_order_relaxed);
            return;
        }
        if (count_.load(std::memory_order_relaxed) >= Capacity) {
            dropped_.fetch_add(1, std::memory_order_relaxed);
            lock_.unlock();
            return;
        }
        ring_[head_] = record;
        head_ = (head_ + 1) % Capacity;
        count_.fetch_add(1, std::memory_order_relaxed);
        lock_.unlock();
    }

    std::array<LogRecord, Capacity> ring_{};
    std::size_t head_ = 0; // guarded by lock_
    std::size_t tail_ = 0; // guarded by lock_
    detail::SpinLock lock_;
    std::atomic<size_t> count_{0};
    std::atomic<uint32_t> dropped_{0};
    std::atomic<LogLevel> runtime_level_{CompileMax};
};

// The one process-wide logger (fw-idf drains it via LogTask to the ESP
// console backend; host code/tests can own separate Logger instances).
inline Logger<64, LogLevel::Info> g_logger;

// --- Deferred formatting -----------------------------------------------------
// Backend-side only (drain context): renders rec.format + rec.args into out
// (NUL-terminated, returns length). Supports the printf subset used in this
// codebase: flags/width/precision are forwarded to snprintf per conversion
// with the length normalized (ints as long long, floats as double), so
// "%02X", "%8.2f", "%-5d" all behave as in printf. Unknown conversions are
// emitted literally. No heap, no std::format.
inline size_t format_log_message(const LogRecord& rec, char* out, size_t cap) {
    if (cap == 0) return 0;
    size_t pos = 0;
    const auto append_byte = [&](char c) {
        if (pos + 1 < cap) out[pos++] = c;
    };
    const auto append_span = [&](const char* s, size_t n) {
        for (size_t i = 0; i < n; ++i)
            append_byte(s[i]);
    };

    size_t argi = 0;
    for (const char* p = rec.format; *p != '\0'; ++p) {
        if (*p != '%') {
            append_byte(*p);
            continue;
        }
        ++p;
        if (*p == '%') {
            append_byte('%');
            continue;
        }
        if (*p == '\0') {
            append_byte('%');
            break;
        }
        // Parse flags/width/precision/length, remember the span for rebuild.
        const char* spec_begin = p - 1;
        while (*p == '-' || *p == '+' || *p == ' ' || *p == '#' || *p == '0' || *p == '\'')
            ++p;
        while (*p >= '0' && *p <= '9')
            ++p;
        if (*p == '.') {
            ++p;
            while (*p >= '0' && *p <= '9')
                ++p;
        }
        const char* spec_mid = p; // length modifiers start here (dropped/normalized below)
        while (*p == 'h' || *p == 'l' || *p == 'j' || *p == 'z' || *p == 't' || *p == 'L')
            ++p;
        const char conv = *p;
        const bool known = conv == 'd' || conv == 'i' || conv == 'u' || conv == 'x' || conv == 'X' || conv == 'f' ||
                           conv == 'F' || conv == 'e' || conv == 'E' || conv == 'g' || conv == 'G' || conv == 's' ||
                           conv == 'c' || conv == 'p';
        if (!known || argi >= rec.argc) {
            append_span(spec_begin, static_cast<size_t>(p - spec_begin) + 1);
            if (known) ++argi; // keep later substitutions aligned
            continue;
        }
        const uint64_t bits = rec.args[argi++];
        char spec[24];
        size_t sp = 0;
        spec[sp++] = '%';
        for (const char* q = spec_begin + 1; q < spec_mid && sp + 4 < sizeof(spec); ++q)
            spec[sp++] = *q;
        char convbuf[64];
        int n = 0;
        if (conv == 'd' || conv == 'i') {
            spec[sp++] = 'l';
            spec[sp++] = 'l';
            spec[sp++] = conv;
            spec[sp] = '\0';
            n = std::snprintf(convbuf, sizeof(convbuf), spec, static_cast<long long>(static_cast<int64_t>(bits)));
        } else if (conv == 'u' || conv == 'x' || conv == 'X') {
            spec[sp++] = 'l';
            spec[sp++] = 'l';
            spec[sp++] = conv;
            spec[sp] = '\0';
            n = std::snprintf(convbuf, sizeof(convbuf), spec, static_cast<unsigned long long>(bits));
        } else if (conv == 's') {
            spec[sp++] = conv;
            spec[sp] = '\0';
            const char* str = reinterpret_cast<const char*>(static_cast<uintptr_t>(bits));
            n = std::snprintf(convbuf, sizeof(convbuf), spec, str != nullptr ? str : "(null)");
        } else if (conv == 'c') {
            spec[sp++] = conv;
            spec[sp] = '\0';
            n = std::snprintf(convbuf, sizeof(convbuf), spec, static_cast<int>(bits & 0xFFu));
        } else if (conv == 'p') {
            spec[sp++] = conv;
            spec[sp] = '\0';
            n = std::snprintf(convbuf, sizeof(convbuf), spec, reinterpret_cast<void*>(static_cast<uintptr_t>(bits)));
        } else { // f/F/e/E/g/G: the argument was stored as double bits
            spec[sp++] = conv;
            spec[sp] = '\0';
            n = std::snprintf(convbuf, sizeof(convbuf), spec, std::bit_cast<double>(bits));
        }
        if (n > 0)
            append_span(convbuf,
                        static_cast<size_t>(n) < sizeof(convbuf) ? static_cast<size_t>(n) : sizeof(convbuf) - 1);
    }
    out[pos] = '\0';
    return pos;
}

// Last path component of a __FILE__/source_location path ("a/b/c.cpp" -> "c.cpp").
inline const char* log_basename(const char* path) {
    const char* base = path;
    for (const char* p = path; *p != '\0'; ++p) {
        if (*p == '/' || *p == '\\') base = p + 1;
    }
    return base;
}

} // namespace bny

// Zephyr-style module macros on the process-wide logger. Level and runtime
// filtering happen inside Logger::log; with the default g_logger (Info max)
// BNY_LOGD statements vanish at compile time but stay type-checked.
#define BNY_LOGE(tag, fmt, ...)                                                                                        \
    ::bny::g_logger.log_at<::bny::LogLevel::Error>(tag, std::source_location::current(), fmt, ##__VA_ARGS__)
#define BNY_LOGW(tag, fmt, ...)                                                                                        \
    ::bny::g_logger.log_at<::bny::LogLevel::Warn>(tag, std::source_location::current(), fmt, ##__VA_ARGS__)
#define BNY_LOGI(tag, fmt, ...)                                                                                        \
    ::bny::g_logger.log_at<::bny::LogLevel::Info>(tag, std::source_location::current(), fmt, ##__VA_ARGS__)
#define BNY_LOGD(tag, fmt, ...)                                                                                        \
    ::bny::g_logger.log_at<::bny::LogLevel::Debug>(tag, std::source_location::current(), fmt, ##__VA_ARGS__)
