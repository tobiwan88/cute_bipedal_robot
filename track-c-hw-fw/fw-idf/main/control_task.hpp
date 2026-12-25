#pragma once
// 50 Hz loop around bny::Controller: estimate + command in, telemetry out. Compute only: no servo writes
// (hardware gate, SERVO_EN stays low).
#include "bny_command.hpp"
#include "bny_controller.hpp"
#include "diagnostics_task.hpp"
#include "immovable.hpp"
#include "shared_state.hpp"
#include "telemetry_sink.hpp"

namespace bnyfw {

class ControlTask : private Immovable {
   public:
    ControlTask(bny::CommandState& cmd, SharedState& shared, TelemetrySink& telemetry, DiagnosticsTask& diagnostics);

    void start(); // core 1, priority 5
    void run();

   private:
    bny::CommandState& command_;
    SharedState& shared_;
    TelemetrySink& telemetry_;
    DiagnosticsTask& diagnostics_;
    bny::Controller controller_;
};

} // namespace bnyfw
