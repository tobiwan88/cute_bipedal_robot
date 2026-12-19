// B.U.N.N.Y. ESP32-S31 app entry: composition root (R1/D75, was main.cpp).
// Pins from track-c-hw-fw/mainboard/pinmap_s31.md (D30). Motion stays disabled
// until mainboard + servo #1 arrive and the engineer gives the go (AGENTS.md).
// Service objects are namespace-scope statics: created once, never moved.
#include "bench_task.hpp"
#include "ble_service.hpp"
#include "bny_caps.hpp"
#include "bny_cmd.hpp"
#include "board.hpp"
#include "bus_service.hpp"
#include "control_task.hpp"
#include "esp_err.h"
#include "esp_log.h"
#include "face_service.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs_flash.h"
#include "sensor_tasks.hpp"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "shared_state.hpp"

static const char* TAG = "bunny";

static bny::CmdState g_cmd;
static bnyfw::SharedState g_shared;
static bnyfw::BleService g_ble(g_cmd, g_shared);
static bnyfw::FaceDisplay g_face(g_cmd);
static bnyfw::ImuTask g_imu(g_shared);
static bnyfw::InaTask g_ina(g_shared);
static bnyfw::BusService g_bus(g_shared);
static bnyfw::CtrlTask g_ctrl(g_cmd, g_shared, g_ble);
static bnyfw::BenchTask g_bench;

extern "C" void app_main(void) {
    // SERVO_EN low before anything else: rail stays off through boot.
    bnyfw::Board::init_servo_en();

    g_face.init_display();
    bnyfw::Board::init_ears();
    if constexpr (bny_caps::kHasI8Weights || bny_caps::kHasTflmModel) {
        xTaskCreate(&bnyfw::BenchTask::task_entry, "bench", 16384, &g_bench, 5, nullptr);
    }
    xTaskCreate(&bnyfw::FaceDisplay::task_entry, "face", 4096, &g_face, 5, nullptr);
    xTaskCreate(&bnyfw::ImuTask::task_entry, "imu", 4096, &g_imu, 5, nullptr);
    xTaskCreate(&bnyfw::InaTask::task_entry, "ina", 4096, &g_ina, 3, nullptr);
    xTaskCreate(&bnyfw::BusService::task_entry, "bus", 4096, &g_bus, 3, nullptr);
    xTaskCreate(&bnyfw::CtrlTask::task_entry, "ctrl", 8192, &g_ctrl, 5, nullptr);

    esp_err_t nv = nvs_flash_init();
    if (nv == ESP_ERR_NVS_NO_FREE_PAGES || nv == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        nv = nvs_flash_init();
    }
    ESP_ERROR_CHECK(nv);
    ESP_ERROR_CHECK(nimble_port_init());
    ble_svc_gap_init();
    ble_svc_gatt_init();
    g_ble.register_gatt(); // GATT registered before nimble_port_freertos_init, as before
    nimble_port_freertos_init(&bnyfw::BleService::host_task);
    ESP_LOGI(TAG, "boot done (motion disabled, hardware gate)");
}
