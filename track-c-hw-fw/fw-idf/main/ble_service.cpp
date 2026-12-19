#include "ble_service.hpp"

#include "bny_link.h"
#include "bny_log.hpp"
#include "freertos/task.h"
#include "nimble/nimble_port.h"
#include "services/gap/ble_svc_gap.h"

static const char* TAG = "ble"; // log module tag

// BLE_UUID16_DECLARE takes the address of a compound literal (invalid in C++);
// BLE_UUID16_INIT + a named object is the C++-safe form.
static const ble_uuid16_t kUuidSvc = BLE_UUID16_INIT(0xFFF0);
static const ble_uuid16_t kUuidCmd = BLE_UUID16_INIT(0xFFF1);   // write bny_cmd_t (16 B)
static const ble_uuid16_t kUuidTelem = BLE_UUID16_INIT(0xFFF2); // read/notify bny_telem_t (32 B)

namespace bnyfw {

BleService* BleService::self_ = nullptr;

BleService::BleService(bny::CmdState& cmd, SharedState& shared) : cmd_(cmd), shared_(shared) {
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
                .val_handle = &telem_val_handle_,
                .cpfd = nullptr};
    chrs_[2] = {.uuid = nullptr,
                .access_cb = nullptr,
                .arg = nullptr,
                .descriptors = nullptr,
                .flags = (ble_gatt_chr_flags)0,
                .min_key_size = 0,
                .val_handle = nullptr,
                .cpfd = nullptr};
    // count_cfg/add_svcs walk a NULL-type-terminated array: svcs_[0] is the
    // service, svcs_[1] the terminator (a lone &svc reads out of bounds, rc=3).
    svcs_[0] = {.type = BLE_GATT_SVC_TYPE_PRIMARY,
                .uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidSvc),
                .includes = nullptr,
                .characteristics = chrs_};
    svcs_[1] = {.type = 0, .uuid = nullptr, .includes = nullptr, .characteristics = nullptr};
}

void BleService::register_gatt() {
    ESP_ERROR_CHECK(ble_gatts_count_cfg(svcs_));
    ESP_ERROR_CHECK(ble_gatts_add_svcs(svcs_));
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set("BUNNY"));
    self_ = this; // sync_cb takes no arg; bound here, fired later by the host task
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
    conn_handle_.store(conn_handle, std::memory_order_relaxed);
    if (ctxt->op == BLE_GATT_ACCESS_OP_WRITE_CHR) {
        bny_cmd_t wire{};
        const int rc = os_mbuf_copydata(ctxt->om, 0, (int)sizeof(wire), &wire); // 0 = ok, -1 = short
        if (rc == 0) {
            bny::Cmd c{};
            c.forward_speed = bny::MillimetresPerSecond{wire.vx_mm_s};
            c.lateral_speed = bny::MillimetresPerSecond{wire.vy_mm_s};
            c.yaw_rate = bny::MilliradiansPerSecond{wire.yaw_mrad_s};
            c.mode = bny::mode_from_wire(wire.mode); // unknown -> Estop (safe)
            c.ear_angles = {bny::Degrees{wire.ear_deg[0]}, bny::Degrees{wire.ear_deg[1]}};
            c.received_at = now_milliseconds();
            cmd_.set(c);
            BNY_LOGI(TAG,
                     "cmd mode=%d vx=%d vy=%d yaw=%d",
                     (int)c.mode,
                     c.forward_speed.value,
                     c.lateral_speed.value,
                     c.yaw_rate.value);
        } else {
            BNY_LOGW(TAG, "cmd write too short (%d B, need %u)", rc, (unsigned)sizeof(wire));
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
        conn_handle_.store(ev->connect.conn_handle, std::memory_order_relaxed);
        BNY_LOGI(TAG, "BLE connected (handle %u)", ev->connect.conn_handle);
    } else if (ev->type == BLE_GAP_EVENT_DISCONNECT) {
        conn_handle_.store(BLE_HS_CONN_HANDLE_NONE, std::memory_order_relaxed);
        BNY_LOGI(TAG, "BLE disconnected, restarting advertising");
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
    BNY_LOGI(TAG, "telem val_handle=%u (nonzero = GATT registered)", telem_val_handle_);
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
    BNY_LOGI(TAG, "BLE advertising as BUNNY");
}

void BleService::notify_telem() {
    const uint16_t conn = conn_handle_.load(std::memory_order_relaxed);
    if (conn != BLE_HS_CONN_HANDLE_NONE && telem_val_handle_ != 0) { // 10 Hz, called by ctrl_task
        const bny_telem_t t = shared_.build_telem();
        struct os_mbuf* om = ble_hs_mbuf_from_flat(&t, (uint16_t)sizeof(t));
        if (om) {
            // ble_gatts_notify_custom consumes om regardless of outcome: do not free.
            (void)ble_gatts_notify_custom(conn, telem_val_handle_, om);
        }
    }
}

void BleService::host_task(void* /*arg*/) {
    nimble_port_run();
    vTaskDelete(nullptr);
}

} // namespace bnyfw
