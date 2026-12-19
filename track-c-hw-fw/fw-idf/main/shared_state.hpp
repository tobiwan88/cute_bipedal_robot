#pragma once
// State shared between tasks: one writer per mailbox, snapshots travel as whole typed values.
#include "bny_controller.hpp"
#include "bny_estimator.hpp"
#include "bny_link.h"
#include "bny_mailbox.hpp"
#include "ina226.hpp"
#include <atomic>
#include <cstdint>

namespace bnyfw {

class SharedState {
   public:
    SharedState() = default;
    SharedState(const SharedState&) = delete;
    SharedState(SharedState&&) = delete;
    SharedState& operator=(const SharedState&) = delete;
    SharedState& operator=(SharedState&&) = delete;

    // Writer: InaTask.
    void publish_ina(const bny::InaSample& sample) {
        ina_slot_.publish(sample);
    }
    // Writer: ImuTask. Readers see the level placeholder until the first publish.
    void publish_estimate(const bny::EstSnapshot& estimate) {
        estimate_slot_.publish(estimate);
    }
    [[nodiscard]] bny::EstSnapshot estimate() const {
        return estimate_slot_.load();
    }
    // Writer: CtrlTask.
    void publish_control_telemetry(const bny::ControlTelemetry& telemetry) {
        control_slot_.publish(telemetry);
    }
    // Writer: BusService (bus L ids 1..5 -> bits 0..4, bus R -> bits 5..9).
    void set_servo_fault_mask(uint16_t mask) {
        servo_fault_mask_.store(mask, std::memory_order_relaxed);
    }
    // Writer: CtrlTask.
    void inc_loop_overrun() {
        loop_overruns_.fetch_add(1, std::memory_order_relaxed);
    }

    [[nodiscard]] bny_telem_t build_telem() const;

   private:
    bny::Mailbox<bny::InaSample> ina_slot_;
    bny::Mailbox<bny::EstSnapshot> estimate_slot_;
    bny::Mailbox<bny::ControlTelemetry> control_slot_;
    std::atomic<uint16_t> servo_fault_mask_{0x3FF}; // all faulted until BusService reports
    std::atomic<uint32_t> loop_overruns_{0};
};

} // namespace bnyfw
