#pragma once
// BLE GATT service (R1/D75, was file-static code in main.cpp):
// 16B bny_cmd_t write -> CmdState; telemetry read/notify from SharedState.
// Registration order is unchanged: register_gatt() is called after
// nimble_port_init + ble_svc_gap/gatt_init and BEFORE nimble_port_freertos_init,
// because NimBLE runs ble_gatts_start() before ble_hs_sync().
#include "bny_cmd.hpp"
#include "host/ble_gap.h"
#include "host/ble_gatt.h"
#include "host/ble_hs.h"
#include "shared_state.hpp"
#include "telemetry_sink.hpp"
#include <atomic>
#include <cstdint>

namespace bnyfw {

class BleService : public TelemetrySink {
   public:
    BleService(bny::CmdState& cmd, SharedState& shared);
    BleService(const BleService&) = delete;
    BleService(BleService&&) = delete;
    BleService& operator=(const BleService&) = delete;
    BleService& operator=(BleService&&) = delete;

    // ble_gatts_count_cfg + add_svcs + device name + sync_cb (same calls/order as pre-split app_main).
    void register_gatt();
    // NimBLE host task entry for nimble_port_freertos_init (same body as pre-split ble_host_task).
    static void host_task(void* arg);
    // 10 Hz telemetry push from ctrl_task (same check/build/notify as the pre-split ctrl tail).
    void notify_telem() override;

   private:
    // C callbacks: the gatt/gap ones get `this` via their arg; sync_cb takes no arg,
    // so it goes through self_ (the composition root's one static instance, never moved).
    static BleService* self_;
    static int ble_access_cb(uint16_t conn_handle, uint16_t attr_handle, struct ble_gatt_access_ctxt* ctxt, void* arg);
    static int
    telem_access_cb(uint16_t conn_handle, uint16_t attr_handle, struct ble_gatt_access_ctxt* ctxt, void* arg);
    static int gap_event_cb(struct ble_gap_event* ev, void* arg);
    static void on_sync_cb();

    int access(uint16_t conn_handle, uint16_t attr_handle, struct ble_gatt_access_ctxt* ctxt);
    int telem_access(struct ble_gatt_access_ctxt* ctxt);
    int gap_event(struct ble_gap_event* ev);
    void on_sync();
    void start_adv();

    bny::CmdState& cmd_;
    SharedState& shared_;
    uint8_t addr_type_ = 0;
    // Connection state owned here (was SharedState): conn_handle_ is written by
    // NimBLE-host-task callbacks and read by CtrlTask via notify_telem();
    // telem_val_handle_ is assigned by NimBLE at GATT registration through the
    // & taken by chrs_[1] and only read afterwards.
    std::atomic<uint16_t> conn_handle_{BLE_HS_CONN_HANDLE_NONE};
    uint16_t telem_val_handle_ = 0;
    ble_gatt_chr_def chrs_[3] = {};
    ble_gatt_svc_def svcs_[2] = {};
};

} // namespace bnyfw
