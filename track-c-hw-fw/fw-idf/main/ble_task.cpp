#include "ble_task.hpp"

#include "bny_link.h"
#include "esp_log.h"
#include "freertos/task.h"
#include "nimble/nimble_port.h"
#include "pins.hpp"
#include "services/gap/ble_svc_gap.h"
#include "task_util.hpp"
#include <cstdint>
#include <string_view>

namespace bnyfw {
namespace {

constexpr const char* kTag = "ble";

// BLE_UUID16_DECLARE takes the address of a compound literal (invalid in C++);
// BLE_UUID16_INIT + a named object is the C++-safe form.
constexpr std::string_view kDeviceName = "BUNNY"; // string literal: data() is NUL-terminated

const ble_uuid16_t kUuidSvc = BLE_UUID16_INIT(0xFFF0);
const ble_uuid16_t kUuidCommand = BLE_UUID16_INIT(0xFFF1);   // write bny_cmd_t (16 B)
const ble_uuid16_t kUuidTelemetry = BLE_UUID16_INIT(0xFFF2); // read/notify bny_telem_t (32 B)

} // namespace

BleTask* BleTask::self_ = nullptr;

BleTask::BleTask(bny::CommandState& cmd, SharedState& shared) : command_(cmd), shared_(shared) {
    auto& command = chrs_[0];
    command.uuid = &kUuidCommand.u;
    command.access_cb = &BleTask::command_access_cb;
    command.arg = this;
    command.flags = BLE_GATT_CHR_PROP_WRITE | BLE_GATT_CHR_PROP_WRITE_NO_RSP;

    auto& telemetry = chrs_[1];
    telemetry.uuid = &kUuidTelemetry.u;
    telemetry.access_cb = &BleTask::telemetry_access_cb;
    telemetry.arg = this;
    telemetry.flags = BLE_GATT_CHR_PROP_READ | BLE_GATT_CHR_PROP_NOTIFY;
    telemetry.val_handle = &telemetry_value_handle_;

    svcs_[0].type = BLE_GATT_SVC_TYPE_PRIMARY;
    svcs_[0].uuid = &kUuidSvc.u;
    svcs_[0].characteristics = chrs_;
}

bool BleTask::register_gatt() {
    for (const int rc :
         {ble_gatts_count_cfg(svcs_), ble_gatts_add_svcs(svcs_), ble_svc_gap_device_name_set(kDeviceName.data())}) {
        if (rc != 0) {
            ESP_LOGE(kTag, "GATT registration failed (rc %d), BLE disabled", rc);
            return false;
        }
    }
    self_ = this;
    ble_hs_cfg.sync_cb = &BleTask::on_sync_cb;
    return true;
}

int BleTask::command_access_cb(std::uint16_t conn_handle,
                               std::uint16_t attr_handle,
                               struct ble_gatt_access_ctxt* ctxt,
                               void* arg) {
    auto* self = static_cast<BleTask*>(arg);
    return self ? self->access(conn_handle, attr_handle, ctxt) : 0;
}

int BleTask::access(std::uint16_t /*conn_handle*/, std::uint16_t /*attr_handle*/, struct ble_gatt_access_ctxt* ctxt) {
    if (ctxt->op == BLE_GATT_ACCESS_OP_WRITE_CHR) {
        const std::uint16_t length = os_mbuf_len(ctxt->om);
        if (length != sizeof(bny_cmd_t)) {
            ESP_LOGW(kTag,
                     "cmd write has %u B, need %u",
                     static_cast<unsigned>(length),
                     static_cast<unsigned>(sizeof(bny_cmd_t)));
            return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
        }
        bny_cmd_t wire{};
        if (os_mbuf_copydata(ctxt->om, 0, sizeof(wire), &wire) != 0) return BLE_ATT_ERR_UNLIKELY;
        command_.set(bny::command_from_wire(wire, now_milliseconds()));
    }
    return 0;
}

int BleTask::telemetry_access_cb(std::uint16_t /*conn_handle*/,
                                 std::uint16_t /*attr_handle*/,
                                 struct ble_gatt_access_ctxt* ctxt,
                                 void* arg) {
    auto* self = static_cast<BleTask*>(arg);
    return self ? self->telemetry_access(ctxt) : 0;
}

int BleTask::telemetry_access(struct ble_gatt_access_ctxt* ctxt) {
    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        const bny_telem_t t = shared_.build_telemetry();
        (void)os_mbuf_append(ctxt->om, &t, sizeof(t));
    }
    return 0;
}

int BleTask::gap_event_cb(struct ble_gap_event* ev, void* arg) {
    auto* self = static_cast<BleTask*>(arg);
    return self ? self->gap_event(ev) : 0;
}

void BleTask::clear_subscriber(std::uint16_t conn) {
    subscriber_.compare_exchange_strong(conn, BLE_HS_CONN_HANDLE_NONE, std::memory_order_release);
}

int BleTask::gap_event(struct ble_gap_event* ev) {
    if (ev->type == BLE_GAP_EVENT_CONNECT) {
        if (ev->connect.status != 0) {
            start_adv();
        } else {
            ESP_LOGI(kTag, "BLE connected (handle %u)", ev->connect.conn_handle);
        }
    } else if (ev->type == BLE_GAP_EVENT_SUBSCRIBE && ev->subscribe.attr_handle == telemetry_value_handle_) {
        if (ev->subscribe.cur_notify)
            subscriber_.store(ev->subscribe.conn_handle, std::memory_order_release);
        else
            clear_subscriber(ev->subscribe.conn_handle);
    } else if (ev->type == BLE_GAP_EVENT_DISCONNECT) {
        clear_subscriber(ev->disconnect.conn.conn_handle);
        ESP_LOGI(kTag, "BLE disconnected, restarting advertising");
        start_adv();
    }
    return 0;
}

void BleTask::on_sync_cb() {
    if (self_) self_->on_sync();
}

void BleTask::on_sync() {
    if (const int rc = ble_hs_id_infer_auto(0, &addr_type_); rc != 0) {
        ESP_LOGE(kTag, "no BLE address (rc %d), not advertising", rc);
        return;
    }
    ESP_LOGI(kTag, "telem val_handle=%u (nonzero = GATT registered)", telemetry_value_handle_);
    ble_gatts_show_local();
    start_adv();
}

void BleTask::start_adv() {
    ble_hs_adv_fields fields{};
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.name = reinterpret_cast<const std::uint8_t*>(kDeviceName.data());
    fields.name_len = kDeviceName.size();
    fields.name_is_complete = 1;
    // Phones scan by service UUID.
    fields.uuids16 = &kUuidSvc;
    fields.num_uuids16 = 1;
    if (const int rc = ble_gap_adv_set_fields(&fields); rc != 0) {
        ESP_LOGE(kTag, "advertising fields rejected (rc %d)", rc);
        return;
    }
    ble_gap_adv_params params{};
    params.conn_mode = BLE_GAP_CONN_MODE_UND;
    params.disc_mode = BLE_GAP_DISC_MODE_GEN;
    params.itvl_min = 100; // 62.5 ms: default (0) adv interval makes macOS scans flaky
    params.itvl_max = 100;
    if (const int rc = ble_gap_adv_start(addr_type_, nullptr, BLE_HS_FOREVER, &params, &BleTask::gap_event_cb, this);
        rc != 0 && rc != BLE_HS_EALREADY) {
        ESP_LOGE(kTag, "advertising start failed (rc %d)", rc);
        return;
    }
    ESP_LOGI(kTag, "BLE advertising as %s", kDeviceName.data());
}

void BleTask::start() {
    TaskHandle_t handle = nullptr;
    if (!detail::start_task(tasks::kTelemetry, *this, &handle)) {
        ESP_LOGE(kTag, "telemetry task create failed");
        return;
    }
    telemetry_task_.store(handle, std::memory_order_release);
}

void BleTask::request_telemetry() {
    if (const TaskHandle_t task = telemetry_task_.load(std::memory_order_acquire)) xTaskNotifyGive(task);
}

void BleTask::run() {
    constexpr unsigned kLogEveryFailures = 50;
    unsigned failures = 0;
    for (;;) {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        if (!notify_subscriber() && failures++ % kLogEveryFailures == 0)
            ESP_LOGW(kTag, "telemetry notify failed (%u so far)", failures);
    }
}

bool BleTask::notify_subscriber() {
    const std::uint16_t conn = subscriber_.load(std::memory_order_acquire);
    if (conn == BLE_HS_CONN_HANDLE_NONE || telemetry_value_handle_ == 0) return true;
    const bny_telem_t t = shared_.build_telemetry();
    struct os_mbuf* om = ble_hs_mbuf_from_flat(&t, static_cast<std::uint16_t>(sizeof(t)));
    // NimBLE consumes om regardless of outcome.
    return om && ble_gatts_notify_custom(conn, telemetry_value_handle_, om) == 0;
}

void BleTask::host_task(void* /*arg*/) {
    nimble_port_run();
    vTaskDelete(nullptr);
}

} // namespace bnyfw
