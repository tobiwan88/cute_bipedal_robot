#pragma once
// The seam between the control loop and the BLE stack: CtrlTask pushes telemetry through this interface, so
// no NimBLE headers reach the control task. BleService is the only implementation.
namespace bnyfw {

struct TelemetrySink {
    virtual ~TelemetrySink() = default;
    virtual void notify_telem() = 0;
};

} // namespace bnyfw
