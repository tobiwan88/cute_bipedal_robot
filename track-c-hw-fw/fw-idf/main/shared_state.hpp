#pragma once
// State shared between tasks: one writer per mailbox, snapshots travel as whole typed values.
#include "bny_controller.hpp"
#include "bny_estimator.hpp"
#include "bny_link.h"
#include "bny_mailbox.hpp"
#include "immovable.hpp"
#include "ina226.hpp"
#include "pins.hpp"
#include <atomic>
#include <cstdint>

namespace bnyfw {

class SharedState : private Immovable {
   public:
    SharedState() = default;

    // Writer: InaTask.
    void publish_ina(const bny::InaSample& sample) {
        ina_slot_.publish(sample);
    }
    // Writer: ImuTask. Readers see the level placeholder until the first publish.
    void publish_estimate(const bny::EstimateSnapshot& estimate) {
        estimate_slot_.publish(estimate);
    }
    [[nodiscard]] bny::EstimateSnapshot estimate() const {
        return estimate_slot_.load();
    }
    // Writer: ControlTask.
    void publish_control_telemetry(const bny::ControlTelemetry& telemetry) {
        control_slot_.publish(telemetry);
    }
    // Writer: BusTask (bus L ids 1..5 -> bits 0..4, bus R -> bits 5..9).
    void set_servo_fault_mask(std::uint16_t mask) {
        servo_fault_mask_.store(mask, std::memory_order_relaxed);
    }
    // Writer: ControlTask.
    void increment_loop_overrun() {
        loop_overruns_.fetch_add(1, std::memory_order_relaxed);
    }

    [[nodiscard]] bny_telem_t build_telemetry() const;

   private:
    bny::Mailbox<bny::InaSample> ina_slot_;
    bny::Mailbox<bny::EstimateSnapshot> estimate_slot_;
    bny::Mailbox<bny::ControlTelemetry> control_slot_;
    std::atomic<std::uint16_t> servo_fault_mask_{(1u << pins::kServoCount) - 1}; // all faulted until BusTask reports
    std::atomic<std::uint32_t> loop_overruns_{0};
};

} // namespace bnyfw
