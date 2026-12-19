#pragma once
// Control loop (R1/D75, was ctrl_task in main.cpp): estimator -> obs ->
// policy step at 50 Hz, compute-only. Owns the Estimator, gait phase, step
// EMA and the INT8 policy ctx/policy. No servo writes (hardware gate).
#include "ble_service.hpp"
#include "bny_cmd.hpp"
#include "bny_estimator.hpp"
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

    void run(); // ctrl_task loop body (50 Hz)
    static void task_entry(void* arg);

   private:
    bny::CmdState& cmd_;
    SharedState& shared_;
    BleService& ble_;
    bny::Estimator est_{};
    float gait_phase_ = 0.0f;
    float step_avg_us_ = 0.0f;
    // Policy context lives here (not on the task stack): I8Ctx holds the obs stack.
    bny::I8Ctx ictx_{};
    bny::Policy policy_{};
    bool policy_ok_ = false;
    float q0_[bny::cfg::kAct] = {};
};

} // namespace bnyfw
