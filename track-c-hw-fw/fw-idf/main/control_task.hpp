#pragma once
// Control loop: estimator snapshot -> obs -> policy step at 50 Hz,
// compute-only. The Estimator itself lives in ImuTask; this task reads the
// EstSnapshot seqlock and owns gait phase, step EMA and the INT8 policy
// ctx/policy. No servo writes (hardware gate). Telemetry goes out through
// the TelemetrySink interface (BleService in app_main) — no BLE headers here.
#include "bny_caps.hpp" // generated: bny_caps::kHasPie selects the one policy ctx below
#include "bny_cmd.hpp"
#include "bny_policy_iface.hpp"
#include "bny_units.hpp"
#include "shared_state.hpp"
#include "telemetry_sink.hpp"
#include <array>
#include <cstdint>
#include <type_traits>

namespace bnyfw {

class CtrlTask {
   public:
    CtrlTask(bny::CmdState& cmd, SharedState& shared, TelemetrySink& telem);
    CtrlTask(const CtrlTask&) = delete;
    CtrlTask(CtrlTask&&) = delete;
    CtrlTask& operator=(const CtrlTask&) = delete;
    CtrlTask& operator=(CtrlTask&&) = delete;

    void start(); // pinned core1, prio 5, stack 8192 (R2 pinning)
    void run();   // 50 Hz loop body

   private:
    bny::CmdState& cmd_;
    SharedState& shared_;
    TelemetrySink& telem_;
    bny::Radians gait_phase_{};
    float step_avg_us_ = 0.0f;
    // Exactly one policy ctx, selected at compile time by kHasPie (R3); it
    // lives here (not on the task stack) and Policy borrows its address.
    using ActiveCtx = std::conditional_t<bny_caps::kHasPie, bny::PieCtx, bny::I8Ctx>;
    ActiveCtx pctx_{};
    bny::Policy policy_{};
    bool policy_ok_ = false;
    std::array<float, bny::cfg::kActionCount> q0_{}; // rad, erased only at the policy boundary
};

} // namespace bnyfw
