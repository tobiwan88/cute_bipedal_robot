// Composition root. Service objects are namespace-scope statics: created once, never moved.
// Motion stays disabled until the engineer gives the go (AGENTS.md): SERVO_EN is driven low first and no task writes a servo.
#include "ble_service.hpp"
#include "bny_cmd.hpp"
#include "board.hpp"
#include "bus_service.hpp"
#include "control_task.hpp"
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
static bnyfw::ImuTask g_imu(g_shared, g_board);
static bnyfw::InaTask g_ina(g_shared, g_board);
static bnyfw::BusService g_bus(g_shared, g_board);
static bnyfw::CtrlTask g_ctrl(g_cmd, g_shared, g_ble);

extern "C" void app_main(void) {
    g_board.init_servo_en(); // rail stays off through boot
    g_face.init_display();
    g_board.init_ears();
    // Core 1: imu (prio 6), ctrl (5). Core 0: face (4), ina and bus (3), plus this task and the NimBLE host.
#ifdef CONFIG_BNY_BOOT_BENCH
    bnyfw::boot_bench_start();
#endif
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
    g_ble.register_gatt(); // must precede nimble_port_freertos_init
    nimble_port_freertos_init(&bnyfw::BleService::host_task);
    ESP_LOGI(TAG, "boot done (motion disabled, hardware gate)");
}
