#pragma once
// Control loop (R1/D75, was ctrl_task in main.cpp): estimator snapshot -> obs
// -> policy step at 50 Hz, compute-only. The Estimator itself moved to ImuTask
// in R2; this task reads the EstSnapshot seqlock and owns gait phase, step
// EMA and the INT8 policy ctx/policy. No servo writes (hardware gate).
#include "ble_service.hpp"
#include "bny_cmd.hpp"
#include "bny_policy_iface.hpp"
#include "shared_state.hpp"
#include <cstdint>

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
    static void task_entry(void* arg);

   private:
    bny::CmdState& cmd_;
    SharedState& shared_;
    BleService& ble_;
    float gait_phase_ = 0.0f;
    float step_avg_us_ = 0.0f;
    // Policy context lives here (not on the task stack): I8Ctx/PieCtx hold the obs stack.
    bny::I8Ctx ictx_{};
    bny::PieCtx piectx_{}; // used when bny_caps::kHasPie (R3); both ctxs are small statics here
    bny::Policy policy_{};
    bool policy_ok_ = false;
    float q0_[bny::cfg::kAct] = {};
};

} // namespace bnyfw
