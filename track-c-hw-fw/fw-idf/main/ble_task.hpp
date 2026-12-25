#pragma once
// BLE GATT service: bny_cmd_t write -> CommandState; bny_telem_t read/notify from SharedState.
#include "bny_command.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "host/ble_gap.h"
#include "host/ble_gatt.h"
#include "host/ble_hs.h"
#include "immovable.hpp"
#include "shared_state.hpp"
#include "telemetry_sink.hpp"
#include <atomic>
#include <cstdint>

namespace bnyfw {

class BleTask : public TelemetrySink, private Immovable {
   public:
    BleTask(bny::CommandState& cmd, SharedState& shared);

    // Register after GAP/GATT init and before nimble_port_freertos_init. The server starts before sync.
    [[nodiscard]] bool register_gatt();
    static void host_task(void* arg);
    void request_telemetry() override;
    void start();
    void run();

   private:
    // The gatt/gap callbacks get `this` via their arg; sync_cb takes none, so it goes through self_.
    static BleTask* self_;
    static int command_access_cb(std::uint16_t conn_handle,
                                 std::uint16_t attr_handle,
                                 struct ble_gatt_access_ctxt* ctxt,
                                 void* arg);
    static int telemetry_access_cb(std::uint16_t conn_handle,
                                   std::uint16_t attr_handle,
                                   struct ble_gatt_access_ctxt* ctxt,
                                   void* arg);
    static int gap_event_cb(struct ble_gap_event* ev, void* arg);
    static void on_sync_cb();

    int access(std::uint16_t conn_handle, std::uint16_t attr_handle, struct ble_gatt_access_ctxt* ctxt);
    int telemetry_access(struct ble_gatt_access_ctxt* ctxt);
    int gap_event(struct ble_gap_event* ev);
    void on_sync();
    void start_adv();
    void clear_subscriber(std::uint16_t conn);
    [[nodiscard]] bool notify_subscriber();

    bny::CommandState& command_;
    SharedState& shared_;
    std::uint8_t addr_type_ = 0;
    // Single telemetry sink: the newest subscriber wins. Advertising stops on connect.
    // telemetry_value_handle_: assigned by NimBLE at GATT registration, read-only afterwards.
    std::atomic<std::uint16_t> subscriber_{BLE_HS_CONN_HANDLE_NONE};
    std::uint16_t telemetry_value_handle_ = 0;
    std::atomic<TaskHandle_t> telemetry_task_{nullptr};
    // NimBLE retains both arrays and stops at the zero-initialized final entries.
    ble_gatt_chr_def chrs_[3] = {};
    ble_gatt_svc_def svcs_[2] = {};
};

} // namespace bnyfw
