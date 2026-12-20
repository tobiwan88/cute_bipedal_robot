#include "ble_service.hpp"

#include "bny_link.h"
#include "esp_log.h"
#include "freertos/task.h"
#include "nimble/nimble_port.h"
#include "services/gap/ble_svc_gap.h"
#include "task_util.hpp"

static const char* TAG = "ble";

// BLE_UUID16_DECLARE takes the address of a compound literal (invalid in C++);
// BLE_UUID16_INIT + a named object is the C++-safe form.
static const ble_uuid16_t kUuidSvc = BLE_UUID16_INIT(0xFFF0);
static const ble_uuid16_t kUuidCmd = BLE_UUID16_INIT(0xFFF1);   // write bny_cmd_t (16 B)
static const ble_uuid16_t kUuidTelem = BLE_UUID16_INIT(0xFFF2); // read/notify bny_telem_t (32 B)

namespace bnyfw {

BleService* BleService::self_ = nullptr;

BleService::BleService(bny::CmdState& cmd, SharedState& shared) : cmd_(cmd), shared_(shared) {
    auto& command = chrs_[0];
    command.uuid = &kUuidCmd.u;
    command.access_cb = &BleService::ble_access_cb;
    command.arg = this;
    command.flags = BLE_GATT_CHR_PROP_WRITE | BLE_GATT_CHR_PROP_WRITE_NO_RSP;

    auto& telemetry = chrs_[1];
    telemetry.uuid = &kUuidTelem.u;
    telemetry.access_cb = &BleService::telem_access_cb;
    telemetry.arg = this;
    telemetry.flags = BLE_GATT_CHR_PROP_READ | BLE_GATT_CHR_PROP_NOTIFY;
    telemetry.val_handle = &telem_val_handle_;

    svcs_[0].type = BLE_GATT_SVC_TYPE_PRIMARY;
    svcs_[0].uuid = &kUuidSvc.u;
    svcs_[0].characteristics = chrs_;
}

void BleService::register_gatt() {
    ESP_ERROR_CHECK(ble_gatts_count_cfg(svcs_));
    ESP_ERROR_CHECK(ble_gatts_add_svcs(svcs_));
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set("BUNNY"));
    self_ = this;
    ble_hs_cfg.sync_cb = &BleService::on_sync_cb;
}

int BleService::ble_access_cb(uint16_t conn_handle,
                              uint16_t attr_handle,
                              struct ble_gatt_access_ctxt* ctxt,
                              void* arg) {
    auto* self = static_cast<BleService*>(arg);
    return self ? self->access(conn_handle, attr_handle, ctxt) : 0;
}

int BleService::access(uint16_t /*conn_handle*/, uint16_t /*attr_handle*/, struct ble_gatt_access_ctxt* ctxt) {
    if (ctxt->op == BLE_GATT_ACCESS_OP_WRITE_CHR) {
        bny_cmd_t wire{};
        const int rc = os_mbuf_copydata(ctxt->om, 0, (int)sizeof(wire), &wire);
        if (rc == 0) {
            bny::Cmd c{};
            c.forward_speed = bny::MillimetresPerSecond{wire.vx_mm_s};
            c.lateral_speed = bny::MillimetresPerSecond{wire.vy_mm_s};
            c.yaw_rate = bny::MilliradiansPerSecond{wire.yaw_mrad_s};
            c.mode = bny::mode_from_wire(wire.mode);
            c.ear_angles = {bny::Degrees{wire.ear_deg[0]}, bny::Degrees{wire.ear_deg[1]}};
            c.received_at = now_milliseconds();
            cmd_.set(c);
        } else {
            ESP_LOGW(TAG, "cmd write too short (%d B, need %u)", rc, (unsigned)sizeof(wire));
        }
    }
    return 0;
}

int BleService::telem_access_cb(uint16_t /*conn_handle*/,
                                uint16_t /*attr_handle*/,
                                struct ble_gatt_access_ctxt* ctxt,
                                void* arg) {
    auto* self = static_cast<BleService*>(arg);
    return self ? self->telem_access(ctxt) : 0;
}

int BleService::telem_access(struct ble_gatt_access_ctxt* ctxt) {
    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        const bny_telem_t t = shared_.build_telem();
        (void)os_mbuf_append(ctxt->om, &t, sizeof(t));
    }
    return 0;
}

int BleService::gap_event_cb(struct ble_gap_event* ev, void* arg) {
    auto* self = static_cast<BleService*>(arg);
    return self ? self->gap_event(ev) : 0;
}

void BleService::clear_subscriber(uint16_t conn) {
    subscriber_.compare_exchange_strong(conn, BLE_HS_CONN_HANDLE_NONE, std::memory_order_release);
}

int BleService::gap_event(struct ble_gap_event* ev) {
    if (ev->type == BLE_GAP_EVENT_CONNECT) {
        if (ev->connect.status != 0) {
            start_adv();
        } else {
            ESP_LOGI(TAG, "BLE connected (handle %u)", ev->connect.conn_handle);
        }
    } else if (ev->type == BLE_GAP_EVENT_SUBSCRIBE && ev->subscribe.attr_handle == telem_val_handle_) {
        if (ev->subscribe.cur_notify)
            subscriber_.store(ev->subscribe.conn_handle, std::memory_order_release);
        else
            clear_subscriber(ev->subscribe.conn_handle);
    } else if (ev->type == BLE_GAP_EVENT_DISCONNECT) {
        clear_subscriber(ev->disconnect.conn.conn_handle);
        ESP_LOGI(TAG, "BLE disconnected, restarting advertising");
        start_adv();
    }
    return 0;
}

void BleService::on_sync_cb() {
    if (self_) self_->on_sync();
}

void BleService::on_sync() {
    ESP_ERROR_CHECK(ble_hs_id_infer_auto(0, &addr_type_));
    ESP_LOGI(TAG, "telem val_handle=%u (nonzero = GATT registered)", telem_val_handle_);
    ble_gatts_show_local();
    start_adv();
}

void BleService::start_adv() {
    ble_hs_adv_fields fields{};
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.name = (const uint8_t*)"BUNNY";
    fields.name_len = 5;
    fields.name_is_complete = 1;
    // Phones scan by service UUID.
    fields.uuids16 = &kUuidSvc;
    fields.num_uuids16 = 1;
    ESP_ERROR_CHECK(ble_gap_adv_set_fields(&fields));
    ble_gap_adv_params params{};
    params.conn_mode = BLE_GAP_CONN_MODE_UND;
    params.disc_mode = BLE_GAP_DISC_MODE_GEN;
    params.itvl_min = 100; // 62.5 ms: default (0) adv interval makes macOS scans flaky
    params.itvl_max = 100;
    ESP_ERROR_CHECK(ble_gap_adv_start(addr_type_, nullptr, BLE_HS_FOREVER, &params, &BleService::gap_event_cb, this));
    ESP_LOGI(TAG, "BLE advertising as BUNNY");
}

bool BleService::notify_telem() {
    const uint16_t conn = subscriber_.load(std::memory_order_acquire);
    if (conn != BLE_HS_CONN_HANDLE_NONE && telem_val_handle_ != 0) {
        const bny_telem_t t = shared_.build_telem();
        struct os_mbuf* om = ble_hs_mbuf_from_flat(&t, (uint16_t)sizeof(t));
        // NimBLE consumes om regardless of outcome.
        return om && ble_gatts_notify_custom(conn, telem_val_handle_, om) == 0;
    }
    return true;
}

void BleService::host_task(void* /*arg*/) {
    nimble_port_run();
    vTaskDelete(nullptr);
}

} // namespace bnyfw
