#pragma once
// Control loop (R1/D75, was ctrl_task in main.cpp): estimator snapshot -> obs
// -> policy step at 50 Hz, compute-only. The Estimator itself moved to ImuTask
// in R2; this task reads the EstSnapshot seqlock and owns gait phase, step
// EMA and the INT8 policy ctx/policy. No servo writes (hardware gate).
#include "ble_service.hpp"
#include "bny_caps.hpp" // generated: bny_caps::kHasPie selects the one policy ctx below
#include "bny_cmd.hpp"
#include "bny_policy_iface.hpp"
#include "shared_state.hpp"
#include <array>
#include <cstdint>
#include <type_traits>

namespace bnyfw {

class CtrlTask {
   public:
    CtrlTask(bny::CmdState& cmd, SharedState& shared, BleService& ble);
    CtrlTask(const CtrlTask&) = delete;
    CtrlTask(CtrlTask&&) = delete;
    CtrlTask& operator=(const CtrlTask&) = delete;
    CtrlTask& operator=(CtrlTask&&) = delete;

    void start(); // pinned core1, prio 5, stack 8192 (R2 pinning)
    void run();   // ctrl_task loop body (50 Hz)

   private:
    bny::CmdState& cmd_;
    SharedState& shared_;
    BleService& ble_;
    float gait_phase_ = 0.0f;
    float step_avg_us_ = 0.0f;
    // Exactly one policy ctx, selected at compile time by kHasPie (R3); it
    // lives here (not on the task stack) and Policy borrows its address.
    using ActiveCtx = std::conditional_t<bny_caps::kHasPie, bny::PieCtx, bny::I8Ctx>;
    ActiveCtx pctx_{};
    bny::Policy policy_{};
    bool policy_ok_ = false;
    std::array<float, bny::cfg::kActionCount> q0_{};
};

} // namespace bnyfw
