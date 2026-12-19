#pragma once
// Boot-time timing bench for the control path (policy runners, controller tick, face render, CPU load).
// Compiled only with CONFIG_BNY_BOOT_BENCH; runs once on the control core above the control task, then deletes itself.

namespace bnyfw {

void boot_bench_start();

} // namespace bnyfw
