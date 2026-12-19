// B.U.N.N.Y. ESP32-S31 app entry (skeleton step 1: display + BLE commands, NO servo motion).
// Pins from track-c-hw-fw/mainboard/pinmap_s31.md (D30). Motion stays disabled
// until mainboard + servo #1 arrive and the engineer gives the go (AGENTS.md).
#include "bny_cmd.hpp"
#include "bny_face.hpp"
#include "bny_link.h"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_io.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_st7789.h"
#include "esp_log.h"
#include "esp_private/esp_clk.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "host/ble_hs.h"
#include "host/ble_uuid.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs_flash.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include <cstdint>
#include <cstring>

static const char* TAG = "bunny";

// Pinmap (U6/U8 headers on DevKitC-3).
static constexpr gpio_num_t PIN_SERVO_EN = GPIO_NUM_2;  // rail off through reset (ext. pull-down)
static constexpr gpio_num_t PIN_DISP_SCK = GPIO_NUM_12; // SPI2 IO MUX
static constexpr gpio_num_t PIN_DISP_MOSI = GPIO_NUM_11;
static constexpr gpio_num_t PIN_DISP_CS = GPIO_NUM_10;
static constexpr gpio_num_t PIN_DISP_DC = GPIO_NUM_9;
static constexpr gpio_num_t PIN_DISP_RST = GPIO_NUM_14;
static constexpr gpio_num_t PIN_DISP_BL = GPIO_NUM_15;

static bny::CmdState g_cmd;
static esp_lcd_panel_handle_t g_panel = nullptr;
static uint16_t* g_fb = nullptr; // PSRAM framebuffer, one boot-time alloc (never in a loop)
static uint16_t g_conn = BLE_HS_CONN_HANDLE_NONE;
static uint16_t g_telem_val_handle = 0;

static uint32_t now_ms() {
    return (uint32_t)(esp_timer_get_time() / 1000);
}

// ---- BLE: 16B bny_cmd_t write -> CmdState; telemetry notify (zeros until loop exists) ----
static int ble_access(uint16_t conn_handle, uint16_t attr_handle, struct ble_gatt_access_ctxt* ctxt, void*) {
    g_conn = conn_handle;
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
            g_cmd.set(c);
            ESP_LOGI(TAG, "cmd mode=%d vx=%d vy=%d yaw=%d", (int)c.mode, c.vx_mm_s, c.vy_mm_s, c.yaw_mrad_s);
        }
    }
    (void)attr_handle;
    (void)g_conn; // telem notify uses it once the telemetry loop lands
    return 0;
}

// BLE_UUID16_DECLARE takes the address of a compound literal (invalid in C++);
// BLE_UUID16_INIT + a named object is the C++-safe form.
static const ble_uuid16_t kUuidSvc = BLE_UUID16_INIT(0xFFF0);
static const ble_uuid16_t kUuidCmd = BLE_UUID16_INIT(0xFFF1);   // write bny_cmd_t (16 B)
static const ble_uuid16_t kUuidTelem = BLE_UUID16_INIT(0xFFF2); // read/notify bny_telem_t (32 B)

static int telem_access(uint16_t, uint16_t, struct ble_gatt_access_ctxt* ctxt, void*) {
    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        const bny_telem_t t{};
        (void)os_mbuf_append(ctxt->om, &t, sizeof(t));
    }
    return 0;
}

static const struct ble_gatt_chr_def kChrs[] = {
    {.uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidCmd),
     .access_cb = ble_access,
     .arg = nullptr,
     .descriptors = nullptr,
     .flags = (ble_gatt_chr_flags)(BLE_GATT_CHR_PROP_WRITE | BLE_GATT_CHR_PROP_WRITE_NO_RSP),
     .min_key_size = 0,
     .val_handle = nullptr,
     .cpfd = nullptr},
    {.uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidTelem),
     .access_cb = telem_access,
     .arg = nullptr,
     .descriptors = nullptr,
     .flags = (ble_gatt_chr_flags)(BLE_GATT_CHR_PROP_READ | BLE_GATT_CHR_PROP_NOTIFY),
     .min_key_size = 0,
     .val_handle = &g_telem_val_handle,
     .cpfd = nullptr},
    {.uuid = nullptr,
     .access_cb = nullptr,
     .arg = nullptr,
     .descriptors = nullptr,
     .flags = (ble_gatt_chr_flags)0,
     .min_key_size = 0,
     .val_handle = nullptr,
     .cpfd = nullptr},
};

static const struct ble_gatt_svc_def kSvc = {
    .type = BLE_GATT_SVC_TYPE_PRIMARY,
    .uuid = reinterpret_cast<const ble_uuid_t*>(&kUuidSvc),
    .includes = nullptr,
    .characteristics = kChrs,
};

// count_cfg/add_svcs walk a NULL-type-terminated array — a lone &kSvc reads out of bounds (rc=3, boot loop).
static const struct ble_gatt_svc_def kSvcs[] = {
    kSvc,
    {.type = 0, .uuid = nullptr, .includes = nullptr, .characteristics = nullptr},
};

static uint8_t g_addr_type = 0;
static int gap_event(struct ble_gap_event* ev, void* arg);

static void start_adv(void) {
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
    ESP_ERROR_CHECK(ble_gap_adv_start(g_addr_type, nullptr, BLE_HS_FOREVER, &params, gap_event, nullptr));
    ESP_LOGI(TAG, "BLE advertising as BUNNY");
}

static int gap_event(struct ble_gap_event* ev, void*) {
    if (ev->type == BLE_GAP_EVENT_CONNECT) {
        g_conn = ev->connect.conn_handle;
        ESP_LOGI(TAG, "BLE connected (handle %u)", g_conn);
    } else if (ev->type == BLE_GAP_EVENT_DISCONNECT) {
        g_conn = BLE_HS_CONN_HANDLE_NONE;
        ESP_LOGI(TAG, "BLE disconnected, restarting advertising");
        start_adv();
    }
    return 0;
}

static void ble_on_sync(void) {
    // GATT services are registered in app_main BEFORE nimble_port_freertos_init:
    // NimBLE runs ble_gatts_start() before ble_hs_sync(), so anything queued here
    // would never enter the database (empty discovery, found 2026-12-19 on target).
    ESP_ERROR_CHECK(ble_hs_id_infer_auto(0, &g_addr_type));
    ESP_LOGI(TAG, "telem val_handle=%u (nonzero = GATT registered)", g_telem_val_handle);
    ble_gatts_show_local(); // attribute table evidence in the boot log
    start_adv();
}

static void ble_host_task(void*) {
    nimble_port_run();
    vTaskDelete(nullptr);
}

// ---- Display + face loop ----
static void init_display() {
    spi_bus_config_t bus{};
    bus.mosi_io_num = PIN_DISP_MOSI;
    bus.miso_io_num = GPIO_NUM_NC;
    bus.sclk_io_num = PIN_DISP_SCK;
    bus.quadwp_io_num = GPIO_NUM_NC;
    bus.quadhd_io_num = GPIO_NUM_NC;
    bus.max_transfer_sz = bny::kFaceW * bny::kFaceH * 2;
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
    esp_lcd_panel_io_spi_config_t io{};
    io.cs_gpio_num = PIN_DISP_CS;
    io.dc_gpio_num = PIN_DISP_DC;
    io.spi_mode = 0;
    io.pclk_hz = 40'000'000;
    io.trans_queue_depth = 10;
    io.lcd_cmd_bits = 8;
    io.lcd_param_bits = 8;
    esp_lcd_panel_io_handle_t io_handle = nullptr;
    ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &io, &io_handle));
    esp_lcd_panel_dev_config_t dev{};
    dev.reset_gpio_num = PIN_DISP_RST;
    dev.rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB;
    dev.bits_per_pixel = 16;
    ESP_ERROR_CHECK(esp_lcd_new_panel_st7789(io_handle, &dev, &g_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_reset(g_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_init(g_panel));
    ESP_ERROR_CHECK(esp_lcd_panel_swap_xy(g_panel, true)); // logical 320x240 landscape (visor)
    ESP_ERROR_CHECK(esp_lcd_panel_mirror(g_panel, false, false));
    gpio_set_direction(PIN_DISP_BL, GPIO_MODE_OUTPUT);
    gpio_set_level(PIN_DISP_BL, 1);

    g_fb = (uint16_t*)heap_caps_malloc((size_t)bny::kFaceW * bny::kFaceH * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA);
    ESP_ERROR_CHECK(g_fb ? ESP_OK : ESP_ERR_NO_MEM);
    ESP_LOGI(TAG,
             "display up (ST7789, PSRAM fb %d B, psram total %u B, cpu %u MHz)",
             bny::kFaceW * bny::kFaceH * 2,
             (unsigned)heap_caps_get_total_size(MALLOC_CAP_SPIRAM),
             (unsigned)(esp_clk_cpu_freq() / 1000000));
}

static void face_task(void*) {
    uint32_t tick = 0;
    for (;;) {
        const uint32_t t = now_ms();
        bny::FaceParams p;
        p.expr = bny::expr_for_mode(g_cmd.effective(t).mode);
        p.blink = (t % 3000) > 2880 ? 100 : 0;
        p.look_x = (int8_t)((tick / 40) % 3 - 1);
        bny::render_face({g_fb, (size_t)bny::kFaceW * bny::kFaceH}, bny::kFaceW, bny::kFaceH, p);
        ESP_ERROR_CHECK(esp_lcd_panel_draw_bitmap(g_panel, 0, 0, bny::kFaceW, bny::kFaceH, g_fb));
        ++tick;
        vTaskDelay(pdMS_TO_TICKS(200)); // full-frame SPI flush ~31 ms at 40 MHz; partial flush later
    }
}

static void ctrl_task(void*) {
    // Skeleton: log effective command only. NO torque enable, NO servo writes (hardware gate).
    for (;;) {
        const bny::Cmd e = g_cmd.effective(now_ms());
        ESP_LOGI(
            TAG, "ctrl(log-only) mode=%d vx=%d expired=%d", (int)e.mode, e.vx_mm_s, g_cmd.expired(now_ms()) ? 1 : 0);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

extern "C" void app_main(void) {
    // SERVO_EN low before anything else: rail stays off through boot.
    gpio_config_t en{};
    en.pin_bit_mask = 1ULL << (int)PIN_SERVO_EN;
    en.mode = GPIO_MODE_OUTPUT;
    en.pull_up_en = GPIO_PULLUP_DISABLE;
    en.pull_down_en = GPIO_PULLDOWN_DISABLE;
    en.intr_type = GPIO_INTR_DISABLE;
    ESP_ERROR_CHECK(gpio_config(&en));
    gpio_set_level(PIN_SERVO_EN, 0);

    init_display();
    xTaskCreate(face_task, "face", 4096, nullptr, 5, nullptr);
    xTaskCreate(ctrl_task, "ctrl", 4096, nullptr, 5, nullptr);

    esp_err_t nv = nvs_flash_init();
    if (nv == ESP_ERR_NVS_NO_FREE_PAGES || nv == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        nv = nvs_flash_init();
    }
    ESP_ERROR_CHECK(nv);
    ESP_ERROR_CHECK(nimble_port_init());
    ble_svc_gap_init();
    ble_svc_gatt_init();
    ESP_ERROR_CHECK(ble_gatts_count_cfg(kSvcs));
    ESP_ERROR_CHECK(ble_gatts_add_svcs(kSvcs));
    ESP_ERROR_CHECK(ble_svc_gap_device_name_set("BUNNY"));
    ble_hs_cfg.sync_cb = ble_on_sync;
    nimble_port_freertos_init(ble_host_task);
    ESP_LOGI(TAG, "boot done (motion disabled, hardware gate)");
}
