#pragma once
// Policy bench task (R1/D75, isolated in the bny_bench component by R5):
// C INT8 vs PIE INT8 vs TFLite Micro on the real S31, compute-only. Backends
// are selected on bny_weights accessor results (nullptr = not generated);
// this TU includes no generated header and no feature conditional.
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
    void run();   // task entry: run_once() (RAII frees its buffers), then self-delete

   private:
    void run_once(); // bench body (300 timed steps per backend)
};

} // namespace bnyfw
