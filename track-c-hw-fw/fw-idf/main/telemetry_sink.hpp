#pragma once
// The seam between the control loop and the BLE stack: CtrlTask requests telemetry through this interface, so
// no NimBLE headers reach the control task. BleService is the only implementation.
namespace bnyfw {

struct TelemetrySink {
    virtual ~TelemetrySink() = default;
    // Never blocks: the notification is sent from the sink's own task.
    virtual void request_telemetry() = 0;
};

} // namespace bnyfw
