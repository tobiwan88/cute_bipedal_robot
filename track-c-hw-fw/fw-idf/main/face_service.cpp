#include "face_service.hpp"

#include "bny_face.hpp"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_st7789.h"
#include "esp_log.h"
#include "esp_private/esp_clk.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "shared_state.hpp" // bnyfw::now_ms()
#include <cstddef>
#include <cstdint>
#include <cstring>

static const char* TAG = "bunny";

namespace bnyfw {

FaceDisplay::FaceDisplay(bny::CmdState& cmd) : cmd_(cmd) {}

void FaceDisplay::init_display() {
    spi_bus_config_t bus{};
    bus.mosi_io_num = bny_pins::PIN_DISP_MOSI;
    bus.miso_io_num = GPIO_NUM_NC;
    bus.sclk_io_num = bny_pins::PIN_DISP_SCK;
    bus.quadwp_io_num = GPIO_NUM_NC;
    bus.quadhd_io_num = GPIO_NUM_NC;
    bus.max_transfer_sz = bny::kFaceW * bny::kFaceH * 2;
    ESP_ERROR_CHECK(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO));
    esp_lcd_panel_io_spi_config_t io{};
    io.cs_gpio_num = bny_pins::PIN_DISP_CS;
    io.dc_gpio_num = bny_pins::PIN_DISP_DC;
    io.spi_mode = 0;
    io.pclk_hz = 40'000'000;
    io.trans_queue_depth = 10;
    io.lcd_cmd_bits = 8;
    io.lcd_param_bits = 8;
    esp_lcd_panel_io_handle_t io_handle = nullptr;
    ESP_ERROR_CHECK(esp_lcd_new_panel_io_spi((esp_lcd_spi_bus_handle_t)SPI2_HOST, &io, &io_handle));
    esp_lcd_panel_dev_config_t dev{};
    dev.reset_gpio_num = bny_pins::PIN_DISP_RST;
    dev.rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB;
    dev.bits_per_pixel = 16;
    ESP_ERROR_CHECK(esp_lcd_new_panel_st7789(io_handle, &dev, &panel_));
    ESP_ERROR_CHECK(esp_lcd_panel_reset(panel_));
    ESP_ERROR_CHECK(esp_lcd_panel_init(panel_));
    ESP_ERROR_CHECK(esp_lcd_panel_swap_xy(panel_, true)); // logical 320x240 landscape (visor)
    ESP_ERROR_CHECK(esp_lcd_panel_mirror(panel_, false, false));
    gpio_set_direction(bny_pins::PIN_DISP_BL, GPIO_MODE_OUTPUT);
    gpio_set_level(bny_pins::PIN_DISP_BL, 1);

    // Sprites flash->PSRAM once at boot (render streams them every frame;
    // flash reads ~15 MB/s vs PSRAM ~93 MB/s measured on target).
    const size_t sprite_bytes = bny::face_sprite_storage_bytes();
    void* sprite_blob = heap_caps_malloc(sprite_bytes, MALLOC_CAP_SPIRAM);
    if (sprite_blob && bny::face_sprites_to_ram(sprite_blob)) {
        ESP_LOGI(TAG, "face: sprites %u B copied to PSRAM", (unsigned)sprite_bytes);
    } else {
        ESP_LOGW(TAG, "face: sprites stay in flash (%u B)", (unsigned)sprite_bytes);
    }

    fb_ = (uint16_t*)heap_caps_malloc((size_t)bny::kFaceW * bny::kFaceH * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA);
    ESP_ERROR_CHECK(fb_ ? ESP_OK : ESP_ERR_NO_MEM);
    prev_ = (uint16_t*)heap_caps_malloc((size_t)bny::kFaceW * bny::kFaceH * 2, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA);
    if (!prev_) {
        ESP_LOGE(TAG,
                 "face: prev frame alloc failed (%d B), falling back to full-frame flush",
                 bny::kFaceW * bny::kFaceH * 2);
    }
    ESP_LOGI(TAG,
             "display up (ST7789, PSRAM fb %d B, psram total %u B, cpu %u MHz)",
             bny::kFaceW * bny::kFaceH * 2,
             (unsigned)heap_caps_get_total_size(MALLOC_CAP_SPIRAM),
             (unsigned)(esp_clk_cpu_freq() / 1000000));
}

void FaceDisplay::start() {
    if (xTaskCreatePinnedToCore(&FaceDisplay::task_entry, "face", 4096, this, 4, nullptr, bny_pins::kCoreIo) != pdPASS)
        ESP_LOGE(TAG, "face: task create failed");
}

void FaceDisplay::task_entry(void* arg) {
    auto* self = static_cast<FaceDisplay*>(arg);
    if (self) self->run();
}

void FaceDisplay::run() {
    constexpr int kStripeH = 40; // 6 stripes over 240 rows; one dirty stripe is ~5 ms SPI at 40 MHz
    uint32_t tick = 0;
    uint32_t rendered = 0;    // frames actually rendered (change-only skip below)
    bool prev_valid = false;  // first frame: every stripe is dirty
    bny::FaceParams prev_p{}; // params of the last rendered frame (skip when unchanged)
    float render_ema_us = 0.0f;
    float flush_ema_us = 0.0f;
    float stripes_ema = 0.0f;
    for (;;) {
        const uint32_t t = now_ms();
        bny::FaceParams p;
        p.expr = bny::expr_for_mode(cmd_.effective(t).mode);
        p.blink = (t % 3000) > 2880 ? 100 : 0;
        p.look_x = (int8_t)((tick / 40) % 3 - 1);
        p.look_y = 0;
        // R2 change-only render: same (expr, blink, look) as the last rendered
        // frame -> panel already shows it; skip render+flush (and the EMA/log
        // updates) entirely. prev_valid also gates the prev_-alloc-failed path,
        // which keeps rendering every tick as before.
        if (prev_valid && p.expr == prev_p.expr && p.blink == prev_p.blink && p.look_x == prev_p.look_x &&
            p.look_y == prev_p.look_y) {
            ++tick;
            vTaskDelay(pdMS_TO_TICKS(200));
            continue;
        }
        prev_p = p;
        const int64_t render_t0 = esp_timer_get_time();
        bny::render_face({fb_, (size_t)bny::kFaceW * bny::kFaceH}, bny::kFaceW, bny::kFaceH, p);
        const int64_t render_us = esp_timer_get_time() - render_t0;
        const int64_t flush_t0 = esp_timer_get_time();
        int stripes = 0;
        if (prev_) {
            for (int y0 = 0; y0 < bny::kFaceH; y0 += kStripeH) {
                const int y1 = y0 + kStripeH < bny::kFaceH ? y0 + kStripeH : bny::kFaceH;
                const size_t off = (size_t)y0 * (size_t)bny::kFaceW;
                const size_t bytes = (size_t)(y1 - y0) * (size_t)bny::kFaceW * 2;
                if (!prev_valid || memcmp(fb_ + off, prev_ + off, bytes) != 0) {
                    ESP_ERROR_CHECK(esp_lcd_panel_draw_bitmap(panel_, 0, y0, bny::kFaceW, y1, fb_ + off));
                    memcpy(prev_ + off, fb_ + off, bytes);
                    ++stripes;
                }
            }
            prev_valid = true;
        } else { // prev_ alloc failed at boot: full-frame flush as before
            ESP_ERROR_CHECK(esp_lcd_panel_draw_bitmap(panel_, 0, 0, bny::kFaceW, bny::kFaceH, fb_));
            stripes = bny::kFaceH / kStripeH;
        }
        const int64_t flush_us = esp_timer_get_time() - flush_t0;
        render_ema_us = rendered == 0 ? (float)render_us : render_ema_us + 0.1f * ((float)render_us - render_ema_us);
        flush_ema_us = rendered == 0 ? (float)flush_us : flush_ema_us + 0.1f * ((float)flush_us - flush_ema_us);
        stripes_ema = rendered == 0 ? (float)stripes : stripes_ema + 0.1f * ((float)stripes - stripes_ema);
        ++rendered;
        if (rendered % 5 == 0) { // every 5th rendered frame (was 1 Hz at the 200 ms tick)
            ESP_LOGI(TAG,
                     "face: render %lld us, flush %lld us (%d stripes)",
                     (long long)render_ema_us,
                     (long long)flush_ema_us,
                     (int)(stripes_ema + 0.5f));
        }
        ++tick;
        vTaskDelay(pdMS_TO_TICKS(200));
    }
}

} // namespace bnyfw
