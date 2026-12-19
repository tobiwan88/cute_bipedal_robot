#include "ble_service.hpp"

#include "bny_link.h"
#include "esp_log.h"
#include "freertos/task.h"
#include "nimble/nimble_port.h"
#include "services/gap/ble_svc_gap.h"

static const char* TAG = "bunny";

// BLE_UUID16_DECLARE takes the address of a compound literal (invalid in C++);
// BLE_UUID16_INIT + a named object is the C++-safe form.
static const ble_uuid16_t kUuidSvc = BLE_UUID16_INIT(0xFFF0);
static const ble_uuid16_t kUuidCmd = BLE_UUID16_INIT(0xFFF1);   // write bny_cmd_t (16 B)
static const ble_uuid16_t kUuidTelem = BLE_UUID16_INIT(0xFFF2); // read/notify bny_telem_t (32 B)

namespace bnyfw {

BleService* BleService::self_ = nullptr;

BleService::BleService(bny::CmdState& cmd, SharedState& shared) : cmd_(cmd), shared_(shared) {
    self_ = this;
    chrs_[0] = {.uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidCmd),
                .access_cb = &BleService::ble_access_cb,
                .arg = this,
                .descriptors = nullptr,
                .flags = (ble_gatt_chr_flags)(BLE_GATT_CHR_PROP_WRITE | BLE_GATT_CHR_PROP_WRITE_NO_RSP),
                .min_key_size = 0,
                .val_handle = nullptr,
                .cpfd = nullptr};
    chrs_[1] = {.uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidTelem),
                .access_cb = &BleService::telem_access_cb,
                .arg = this,
                .descriptors = nullptr,
                .flags = (ble_gatt_chr_flags)(BLE_GATT_CHR_PROP_READ | BLE_GATT_CHR_PROP_NOTIFY),
                .min_key_size = 0,
                .val_handle = &shared_.telem_val_handle,
                .cpfd = nullptr};
    chrs_[2] = {.uuid = nullptr,
                .access_cb = nullptr,
                .arg = nullptr,
                .descriptors = nullptr,
                .flags = (ble_gatt_chr_flags)0,
                .min_key_size = 0,
                .val_handle = nullptr,
                .cpfd = nullptr};
    svc_ = {.type = BLE_GATT_SVC_TYPE_PRIMARY,
            .uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidSvc),
            .includes = nullptr,
            .characteristics = chrs_};
    // count_cfg/add_svcs walk a NULL-type-terminated array — a lone &svc_ reads out of bounds (rc=3, boot loop).
    svcs_[0] = svc_;
    svcs_[1] = {.type = 0, .uuid = nullptr, .includes = nullptr, .characteristics = nullptr};
}

void BleService::register_gatt() {
    ESP_ERROR_CHECK(ble_gatts_count_cfg(svcs_));
    ESP_ERROR_CHECK(ble_gatts_add_svcs(svcs_));
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set("BUNNY"));
    ble_hs_cfg.sync_cb = &BleService::on_sync_cb;
}

int BleService::ble_access_cb(uint16_t conn_handle,
                              uint16_t attr_handle,
                              struct ble_gatt_access_ctxt* ctxt,
                              void* arg) {
    auto* self = static_cast<BleService*>(arg);
    return self ? self->access(conn_handle, attr_handle, ctxt) : 0;
}

int BleService::access(uint16_t conn_handle, uint16_t /*attr_handle*/, struct ble_gatt_access_ctxt* ctxt) {
    shared_.conn_handle = conn_handle;
    if (ctxt->op == BLE_GATT_ACCESS_OP_WRITE_CHR) {
        bny_cmd_t wire{};
        const int rc = os_mbuf_copydata(ctxt->om, 0, (int)sizeof(wire), &wire); // 0 = ok, -1 = short
        if (rc == 0) {
            bny::Cmd c{};
            c.vx_mm_s = wire.vx_mm_s;
            c.vy_mm_s = wire.vy_mm_s;
            c.yaw_mrad_s = wire.yaw_mrad_s;
            c.mode = (wire.mode == BNY_MODE_STAND)  ? bny::Mode::Stand
                     : (wire.mode == BNY_MODE_WALK) ? bny::Mode::Walk
                     : (wire.mode == BNY_MODE_SIT)  ? bny::Mode::Sit
                                                    : bny::Mode::Estop; // unknown -> safe
            c.ear_deg[0] = wire.ear_deg[0];
            c.ear_deg[1] = wire.ear_deg[1];
            c.stamp_ms = now_ms();
            cmd_.set(c);
            ESP_LOGI(TAG, "cmd mode=%d vx=%d vy=%d yaw=%d", (int)c.mode, c.vx_mm_s, c.vy_mm_s, c.yaw_mrad_s);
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

int BleService::gap_event(struct ble_gap_event* ev) {
    if (ev->type == BLE_GAP_EVENT_CONNECT) {
        shared_.conn_handle = ev->connect.conn_handle;
        ESP_LOGI(TAG, "BLE connected (handle %u)", shared_.conn_handle);
    } else if (ev->type == BLE_GAP_EVENT_DISCONNECT) {
        shared_.conn_handle = BLE_HS_CONN_HANDLE_NONE;
        ESP_LOGI(TAG, "BLE disconnected, restarting advertising");
        start_adv();
    }
    return 0;
}

void BleService::on_sync_cb() {
    if (self_) self_->on_sync();
}

void BleService::on_sync() {
    // GATT services are registered in app_main BEFORE nimble_port_freertos_init:
    // NimBLE runs ble_gatts_start() before ble_hs_sync(), so anything queued here
    // would never enter the database (empty discovery, found 2026-12-19 on target).
    ESP_ERROR_CHECK(ble_hs_id_infer_auto(0, &addr_type_));
    ESP_LOGI(TAG, "telem val_handle=%u (nonzero = GATT registered)", shared_.telem_val_handle);
    ble_gatts_show_local(); // attribute table evidence in the boot log
    start_adv();
}

void BleService::start_adv() {
    ble_hs_adv_fields fields{};
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.name = (const uint8_t*)"BUNNY";
    fields.name_len = 5;
    fields.name_is_complete = 1;
    // Advertise the service UUID too (correct BLE practice; phones scan by it).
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

void BleService::notify_telem() {
    if (shared_.conn_handle != BLE_HS_CONN_HANDLE_NONE && shared_.telem_val_handle != 0) { // 10 Hz, called by ctrl_task
        const bny_telem_t t = shared_.build_telem();
        struct os_mbuf* om = ble_hs_mbuf_from_flat(&t, (uint16_t)sizeof(t));
        if (om) {
            // ble_gatts_notify_custom consumes om regardless of outcome: do not free.
            (void)ble_gatts_notify_custom(shared_.conn_handle, shared_.telem_val_handle, om);
        }
    }
}

void BleService::host_task(void* /*arg*/) {
    nimble_port_run();
    vTaskDelete(nullptr);
}

} // namespace bnyfw
