// B.U.N.N.Y. ESP32-S31 app entry: composition root (R1/D75, was main.cpp).
// Pins in pins.hpp (D30). Motion stays disabled
// until mainboard + servo #1 arrive and the engineer gives the go (AGENTS.md).
// Service objects are namespace-scope statics: created once, never moved.
#include "ble_service.hpp"
#include "bny_bench.hpp"
#include "bny_cmd.hpp"
#include "bny_log.hpp"
#include "board.hpp"
#include "bus_service.hpp"
#include "control_task.hpp"
#include "esp_err.h"
#include "face_service.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "imu_task.hpp"
#include "ina_task.hpp"
#include "log_service.hpp"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs_flash.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include "shared_state.hpp"

static const char* TAG = "main"; // log module tag

static bny::CmdState g_cmd;
static bnyfw::SharedState g_shared;
static bnyfw::Board g_board;
static bnyfw::BleService g_ble(g_cmd, g_shared);
static bnyfw::FaceDisplay g_face(g_cmd);
static bnyfw::ImuTask g_imu(g_shared, g_board);
static bnyfw::InaTask g_ina(g_shared, g_board);
static bnyfw::BusService g_bus(g_shared, g_board);
static bnyfw::LogService g_logsvc; // drains bny::g_logger to the ESP console
static bnyfw::CtrlTask g_ctrl(g_cmd, g_shared, g_ble);

extern "C" void app_main(void) {
    // SERVO_EN low before anything else: rail stays off through boot.
    g_board.init_servo_en();
    g_logsvc.start(); // first: every later boot log drains through here

    g_face.init_display();
    g_board.init_ears();
    // R2 core pinning (in each service's start()): core1 = imu (prio 6) + ctrl
    // (prio 5) + bench (prio 6, R3); core0 = face (4), ina/bus (3). NimBLE host
    // stays core0 (pinned by nimble_port_freertos_init), as does the main task.
    bnyfw::bny_bench_start(); // real bench or one-line stub, decided by component CMake (R5)
    g_face.start();
    g_imu.start();
    g_ina.start();
    g_bus.start();
    g_ctrl.start();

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
    BNY_LOGI(TAG, "boot done (motion disabled, hardware gate)");
}
