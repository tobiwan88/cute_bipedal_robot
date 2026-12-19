#pragma once
// The one seam between the control loop and the BLE stack: CtrlTask pushes
// telemetry at 10 Hz through this interface instead of depending on the
// concrete BleService (which pulls the whole NimBLE headers into the
// control task). BleService is the single implementation, wired in the
// composition root (app_main.cpp).
namespace bnyfw {

struct TelemetrySink {
    virtual ~TelemetrySink() = default;
    virtual void notify_telem() = 0;
};

} // namespace bnyfw
