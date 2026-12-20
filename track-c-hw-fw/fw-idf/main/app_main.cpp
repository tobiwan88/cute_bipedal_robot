// Composition root. Service objects are namespace-scope statics: created once, never moved.
// Motion stays disabled until the engineer gives the go (AGENTS.md): SERVO_EN is driven low first and no task writes a servo.
#include "ble_service.hpp"
#include "bny_cmd.hpp"
#include "board.hpp"
#include "bus_service.hpp"
#include "control_task.hpp"
#include "diagnostics.hpp"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_log.h"
#include "face_service.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "imu_task.hpp"
#include "ina_task.hpp"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs_flash.h"
#include "sdkconfig.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "shared_state.hpp"
#ifdef CONFIG_BNY_BOOT_BENCH
#include "boot_bench.hpp"
#endif

static const char* TAG = "main";

static bny::CmdState g_cmd;
static bnyfw::SharedState g_shared;
static bnyfw::Board g_board;
static bnyfw::BleService g_ble(g_cmd, g_shared);
static bnyfw::FaceDisplay g_face(g_cmd);
static bnyfw::Diagnostics g_diagnostics;
static bnyfw::ImuTask g_imu(g_shared, g_board, g_diagnostics);
static bnyfw::InaTask g_ina(g_shared, g_board);
static bnyfw::BusService g_bus(g_shared, g_board);
static bnyfw::CtrlTask g_ctrl(g_cmd, g_shared, g_ble, g_diagnostics);

static esp_err_t start_ble() {
    esp_err_t nvs = nvs_flash_init();
    if (nvs == ESP_ERR_NVS_NO_FREE_PAGES || nvs == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_RETURN_ON_ERROR(nvs_flash_erase(), TAG, "nvs erase");
        nvs = nvs_flash_init();
    }
    ESP_RETURN_ON_ERROR(nvs, TAG, "nvs init");
    ESP_RETURN_ON_ERROR(nimble_port_init(), TAG, "nimble init");
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ESP_RETURN_ON_FALSE(g_ble.register_gatt(), ESP_FAIL, TAG, "GATT registration"); // before nimble_port_freertos_init
    nimble_port_freertos_init(&bnyfw::BleService::host_task);
    return ESP_OK;
}

extern "C" void app_main(void) {
    g_board.init_servo_en();     // rail stays off through boot
    (void)g_face.init_display(); // logs its own failure
    g_board.init_ears();
    // Core 1: imu (prio 6), ctrl (5). Core 0: face (4), ina and bus (3), plus this task and the NimBLE host.
#ifdef CONFIG_BNY_BOOT_BENCH
    bnyfw::boot_bench_start();
#endif
    g_diagnostics.start();
    g_face.start();
    g_ble.start();
    g_imu.start();
    g_ina.start();
    g_bus.start();
    g_ctrl.start();

    if (const esp_err_t rc = start_ble(); rc != ESP_OK) ESP_LOGE(TAG, "BLE unavailable: %s", esp_err_to_name(rc));
    ESP_LOGI(TAG, "boot done (motion disabled, hardware gate)");
}
