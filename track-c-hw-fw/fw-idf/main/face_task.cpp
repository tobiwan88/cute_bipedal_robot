#include "face_task.hpp"

#include "bny_face.hpp"
#include "driver/gpio.h"
#include "driver/spi_master.h"
#include "esp_check.h"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_ops.h"
#include "esp_lcd_panel_st7789.h"
#include "esp_log.h"
#include "esp_private/esp_clk.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "pins.hpp"
#include "task_util.hpp"
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace bnyfw {
namespace {

constexpr const char* kTag = "face";

constexpr int kPanelClockHz = 40'000'000;
constexpr TickType_t kFramePeriod = pdMS_TO_TICKS(50); // the blink window is 120 ms
constexpr std::uint64_t kBlinkCycleMs = 3000;
constexpr std::uint64_t kBlinkStartMs = 2880;
constexpr std::uint64_t kGazeStepMs = 8000;
constexpr std::size_t kFrameBytes = static_cast<std::size_t>(bny::kFaceW) * bny::kFaceH * sizeof(std::uint16_t);

} // namespace

FaceTask::FaceTask(bny::CommandState& cmd) : command_(cmd) {}

esp_err_t FaceTask::init_display() {
    if (const esp_err_t rc = init_panel(); rc != ESP_OK) {
        ESP_LOGE(kTag, "display unavailable: %s", esp_err_to_name(rc));
        return rc;
    }
    ready_ = true;
    return ESP_OK;
}

esp_err_t FaceTask::init_panel() {
    spi_bus_config_t bus{};
    bus.mosi_io_num = pins::kDispMosi;
    bus.miso_io_num = GPIO_NUM_NC;
    bus.sclk_io_num = pins::kDispSck;
    bus.quadwp_io_num = GPIO_NUM_NC;
    bus.quadhd_io_num = GPIO_NUM_NC;
    bus.max_transfer_sz = kFrameBytes;
    ESP_RETURN_ON_ERROR(spi_bus_initialize(SPI2_HOST, &bus, SPI_DMA_CH_AUTO), kTag, "panel setup");
    esp_lcd_panel_io_spi_config_t io{};
    io.cs_gpio_num = pins::kDispCs;
    io.dc_gpio_num = pins::kDispDc;
    io.spi_mode = 0;
    io.pclk_hz = kPanelClockHz;
    io.trans_queue_depth = 10;
    io.lcd_cmd_bits = 8;
    io.lcd_param_bits = 8;
    ESP_RETURN_ON_ERROR(
        esp_lcd_new_panel_io_spi(static_cast<esp_lcd_spi_bus_handle_t>(SPI2_HOST), &io, &io_), kTag, "panel setup");
    esp_lcd_panel_dev_config_t dev{};
    dev.reset_gpio_num = pins::kDispRst;
    dev.rgb_ele_order = LCD_RGB_ELEMENT_ORDER_RGB;
    dev.bits_per_pixel = 16;
    ESP_RETURN_ON_ERROR(esp_lcd_new_panel_st7789(io_, &dev, &panel_), kTag, "panel setup");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_reset(panel_), kTag, "panel setup");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_init(panel_), kTag, "panel setup");
    ESP_RETURN_ON_ERROR(esp_lcd_panel_swap_xy(panel_, true), kTag, "panel setup"); // logical 320x240 landscape (visor)
    ESP_RETURN_ON_ERROR(esp_lcd_panel_mirror(panel_, false, false), kTag, "panel setup");
    gpio_set_direction(pins::kDispBl, GPIO_MODE_OUTPUT);
    gpio_set_level(pins::kDispBl, 1);

    // Sprites flash->PSRAM once at boot (render streams them every frame;
    // flash reads ~15 MB/s vs PSRAM ~93 MB/s measured on target).
    const std::size_t sprite_bytes = bny::face_sprite_storage_bytes();
    sprite_blob_.reset(static_cast<std::byte*>(heap_caps_malloc(sprite_bytes, MALLOC_CAP_SPIRAM)));
    if (sprite_blob_ && bny::face_sprites_to_ram(std::span<std::byte>(sprite_blob_.get(), sprite_bytes))) {
        ESP_LOGI(kTag, "sprites %u B copied to PSRAM", static_cast<unsigned>(sprite_bytes));
    } else {
        ESP_LOGW(kTag, "sprites stay in flash (%u B)", static_cast<unsigned>(sprite_bytes));
    }

    fb_.reset(static_cast<std::uint16_t*>(heap_caps_malloc(kFrameBytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA)));
    ESP_RETURN_ON_FALSE(fb_, ESP_ERR_NO_MEM, kTag, "framebuffer alloc");
    prev_.reset(static_cast<std::uint16_t*>(heap_caps_malloc(kFrameBytes, MALLOC_CAP_SPIRAM | MALLOC_CAP_DMA)));
    if (!prev_) {
        ESP_LOGE(kTag,
                 "prev frame alloc failed (%u B), falling back to full-frame flush",
                 static_cast<unsigned>(kFrameBytes));
    }
    ESP_LOGI(kTag,
             "display up (ST7789, PSRAM fb %u B, psram total %u B, cpu %u MHz)",
             static_cast<unsigned>(kFrameBytes),
             static_cast<unsigned>(heap_caps_get_total_size(MALLOC_CAP_SPIRAM)),
             static_cast<unsigned>(esp_clk_cpu_freq() / 1000000));
    return ESP_OK;
}

void FaceTask::start() {
    if (!ready_) return;
    if (!detail::start_task(tasks::kFace, *this)) ESP_LOGE(kTag, "task create failed");
}

esp_err_t FaceTask::flush_frame(PreviousFrame previous) {
    constexpr int kStripeH = 40; // 6 stripes over 240 rows; one dirty stripe is ~5 ms SPI at 40 MHz
    if (!prev_) return esp_lcd_panel_draw_bitmap(panel_, 0, 0, bny::kFaceW, bny::kFaceH, fb_.get());
    for (int y0 = 0; y0 < bny::kFaceH; y0 += kStripeH) {
        const int y1 = std::min(y0 + kStripeH, static_cast<int>(bny::kFaceH));
        const std::size_t off = static_cast<std::size_t>(y0) * static_cast<std::size_t>(bny::kFaceW);
        const std::size_t bytes = static_cast<std::size_t>(y1 - y0) * static_cast<std::size_t>(bny::kFaceW) * 2;
        if (previous == PreviousFrame::Shown && std::memcmp(fb_.get() + off, prev_.get() + off, bytes) == 0) continue;
        if (const esp_err_t rc = esp_lcd_panel_draw_bitmap(panel_, 0, y0, bny::kFaceW, y1, fb_.get() + off);
            rc != ESP_OK)
            return rc;
        std::memcpy(prev_.get() + off, fb_.get() + off, bytes);
    }
    return ESP_OK;
}

void FaceTask::run() {
    constexpr unsigned kLogEveryFailures = 50;
    unsigned failures = 0;
    TickType_t last_wake = xTaskGetTickCount();
    bool prev_valid = false;  // first frame: every stripe is dirty
    bny::FaceParams prev_p{}; // params of the last rendered frame
    for (;;) {
        const auto command = command_.snapshot_with_clock(now_milliseconds);
        bny::FaceParams p;
        p.expr = bny::expr_for_mode(command.effective.mode);
        p.blink = (command.checked_at.value % kBlinkCycleMs) > kBlinkStartMs ? 100 : 0;
        p.look_x = static_cast<std::int8_t>(static_cast<int>((command.checked_at.value / kGazeStepMs) % 3) - 1);
        if (prev_valid && p == prev_p) { // the panel already shows this frame
            xTaskDelayUntil(&last_wake, kFramePeriod);
            continue;
        }
        prev_p = p;
        bny::render_face({fb_.get(), static_cast<std::size_t>(bny::kFaceW) * bny::kFaceH}, p);
        const esp_err_t rc = flush_frame(prev_valid ? PreviousFrame::Shown : PreviousFrame::NotShown);
        if (rc != ESP_OK) {
            if (failures++ % kLogEveryFailures == 0) ESP_LOGW(kTag, "panel flush failed: %s", esp_err_to_name(rc));
        }
        prev_valid = rc == ESP_OK;
        xTaskDelayUntil(&last_wake, kFramePeriod);
    }
}

} // namespace bnyfw
