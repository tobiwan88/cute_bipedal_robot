#pragma once
// Boot-time policy bench entry (R5): app_main calls this unconditionally.
// The component CMake links the real bench (C INT8 vs PIE INT8 vs TFLM) only
// when a generated weights/model header exists at configure time, else a stub
// TU that logs one line. Generated arrays are reached via bny_weights only.

namespace bnyfw {

void bny_bench_start();

} // namespace bnyfw
