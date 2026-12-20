#pragma once
// Every task's stack, priority and core in one place. Core 0 hosts the main task and the NimBLE host; the
// control-critical tasks (IMU, control) run on core 1.
#include "freertos/FreeRTOS.h"
#include <cstdint>

namespace bnyfw {

struct TaskSpec {
    const char* name;
    std::uint32_t stack_bytes;
    UBaseType_t priority;
    BaseType_t core;
};

namespace tasks {

inline constexpr BaseType_t kCoreIo = 0;
inline constexpr BaseType_t kCoreControl = 1;

inline constexpr TaskSpec kImu{"imu", 4096, 6, kCoreControl};
inline constexpr TaskSpec kControl{"ctrl", 8192, 5, kCoreControl};
inline constexpr TaskSpec kBench{"bench", 16384, 6, kCoreControl};
inline constexpr TaskSpec kFace{"face", 4096, 4, kCoreIo};
inline constexpr TaskSpec kIna{"ina", 4096, 3, kCoreIo};
inline constexpr TaskSpec kBus{"bus", 4096, 3, kCoreIo};
inline constexpr TaskSpec kTelemetry{"telem", 4096, 3, kCoreIo};
inline constexpr TaskSpec kDiagnostics{"diag", 3072, 1, kCoreIo};

} // namespace tasks
} // namespace bnyfw
