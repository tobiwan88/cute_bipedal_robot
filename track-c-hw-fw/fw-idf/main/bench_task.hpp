#pragma once
// Policy bench task (R1/D75, was bench_task in main.cpp): C INT8 vs PIE INT8 vs
// TFLite Micro on the real S31, compute-only. bench_task.cpp is the ONLY TU
// allowed to include the gitignored generated weight/model headers (R5 will
// isolate the bench further); production TUs select via bny_caps constexprs.
#include "bny_policy.h"
#include <cstdint>

namespace bnyfw {

class BenchTask {
   public:
    BenchTask() = default;
    BenchTask(const BenchTask&) = delete;
    BenchTask(BenchTask&&) = delete;
    BenchTask& operator=(const BenchTask&) = delete;
    BenchTask& operator=(BenchTask&&) = delete;

    void start(); // pinned core1 (control core), prio 6, stack 16384 (R3: clean bench timing)
    void run();   // bench_task body (300 timed steps per backend, then self-delete)
    static void task_entry(void* arg);
};

// Generated-weight accessors, defined in bench_task.cpp (the sole TU that
// includes bny_policy_weights.h). CtrlTask uses these instead of including
// the generated header or feature ifdefs. nullptr when the header was
// absent at build time (bny_caps::kHasI8Weights == false in that case).
[[nodiscard]] const bny_policy_i8_t* generated_i8_net();
[[nodiscard]] const float* generated_q0_rad(); // BNY_Q0_RAD when present, else nullptr

} // namespace bnyfw
