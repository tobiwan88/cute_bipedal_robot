// Composition root. Service objects are namespace-scope statics: created once, never moved.
// Motion stays disabled until the engineer gives the go (AGENTS.md): SERVO_EN is driven low first and no task writes a servo.
#include "ble_task.hpp"
#include "bny_command.hpp"
#include "board.hpp"
#include "bus_task.hpp"
#include "control_task.hpp"
#include "diagnostics_task.hpp"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_log.h"
#include "face_task.hpp"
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

constexpr const char* kTag = "main";

static bny::CommandState g_cmd;
static bnyfw::SharedState g_shared;
static bnyfw::Board g_board;
static bnyfw::BleTask g_ble(g_cmd, g_shared);
static bnyfw::FaceTask g_face(g_cmd);
static bnyfw::DiagnosticsTask g_diagnostics;
static bnyfw::ImuTask g_imu(g_shared, g_board, g_diagnostics);
static bnyfw::InaTask g_ina(g_shared, g_board);
static bnyfw::BusTask g_bus(g_shared, g_board);
static bnyfw::ControlTask g_ctrl(g_cmd, g_shared, g_ble, g_diagnostics);

static esp_err_t start_ble() {
    esp_err_t nvs = nvs_flash_init();
    if (nvs == ESP_ERR_NVS_NO_FREE_PAGES || nvs == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_RETURN_ON_ERROR(nvs_flash_erase(), kTag, "nvs erase");
        nvs = nvs_flash_init();
    }
    ESP_RETURN_ON_ERROR(nvs, kTag, "nvs init");
    ESP_RETURN_ON_ERROR(nimble_port_init(), kTag, "nimble init");
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ESP_RETURN_ON_FALSE(g_ble.register_gatt(), ESP_FAIL, kTag, "GATT registration"); // before nimble_port_freertos_init
    nimble_port_freertos_init(&bnyfw::BleTask::host_task);
    return ESP_OK;
}

extern "C" void app_main(void) {
    // The rail stays off through boot (external pull-down) even when its pin fails to configure.
    if (const esp_err_t rc = g_board.init_servo_en(); rc != ESP_OK) ESP_LOGE(kTag, "SERVO_EN: %s", esp_err_to_name(rc));
    (void)g_face.init_display(); // logs its own failure
    if (const esp_err_t rc = g_board.init_gpio_isr_service(); rc != ESP_OK)
        ESP_LOGE(kTag, "GPIO ISR service: %s", esp_err_to_name(rc));
    if (const esp_err_t rc = g_board.init_ears(); rc != ESP_OK) ESP_LOGE(kTag, "ears: %s", esp_err_to_name(rc));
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

    if (const esp_err_t rc = start_ble(); rc != ESP_OK) ESP_LOGE(kTag, "BLE unavailable: %s", esp_err_to_name(rc));
    ESP_LOGI(kTag, "boot done (motion disabled, hardware gate)");
}
