#pragma once
// BLE GATT service: bny_cmd_t write -> CmdState; bny_telem_t read/notify from SharedState.
#include "bny_cmd.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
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

    // Register after GAP/GATT init and before nimble_port_freertos_init. The server starts before sync.
    [[nodiscard]] bool register_gatt();
    static void host_task(void* arg);
    void request_telemetry() override;
    void start();
    void run();

   private:
    // The gatt/gap callbacks get `this` via their arg; sync_cb takes none, so it goes through self_.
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
    void clear_subscriber(uint16_t conn);
    [[nodiscard]] bool notify_subscriber();

    bny::CmdState& cmd_;
    SharedState& shared_;
    uint8_t addr_type_ = 0;
    // Single telemetry sink: the newest subscriber wins. Advertising stops on connect.
    // telem_val_handle_: assigned by NimBLE at GATT registration, read-only afterwards.
    std::atomic<uint16_t> subscriber_{BLE_HS_CONN_HANDLE_NONE};
    uint16_t telem_val_handle_ = 0;
    std::atomic<TaskHandle_t> telem_task_{nullptr};
    // NimBLE retains both arrays and stops at the zero-initialized final entries.
    ble_gatt_chr_def chrs_[3] = {};
    ble_gatt_svc_def svcs_[2] = {};
};

} // namespace bnyfw
