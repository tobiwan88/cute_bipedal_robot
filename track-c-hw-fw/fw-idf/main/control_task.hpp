#pragma once
// 50 Hz loop around bny::Controller: estimate + command in, telemetry out. Compute only: no servo writes
// (hardware gate, SERVO_EN stays low).
#include "bny_cmd.hpp"
#include "bny_controller.hpp"
#include "shared_state.hpp"
#include "telemetry_sink.hpp"

namespace bnyfw {

class CtrlTask {
   public:
    CtrlTask(bny::CmdState& cmd, SharedState& shared, TelemetrySink& telem);
    CtrlTask(const CtrlTask&) = delete;
    CtrlTask(CtrlTask&&) = delete;
    CtrlTask& operator=(const CtrlTask&) = delete;
    CtrlTask& operator=(CtrlTask&&) = delete;

    void start(); // core 1, priority 5
    void run();

   private:
    bny::CmdState& cmd_;
    SharedState& shared_;
    TelemetrySink& telem_;
    bny::Controller controller_;
};

} // namespace bnyfw
