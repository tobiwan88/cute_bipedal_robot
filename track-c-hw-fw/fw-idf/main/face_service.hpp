#pragma once
// ST7789 panel and face render loop. Owns the panel handle and the PSRAM framebuffer and previous-frame copy
// (allocated once in init_display).
#include "bny_cmd.hpp"
#include "esp_err.h"
#include "esp_heap_caps.h"
#include "esp_lcd_panel_io.h"
#include <cstddef>
#include <cstdint>
#include <memory>

namespace bnyfw {

class FaceDisplay {
   public:
    explicit FaceDisplay(bny::CmdState& cmd);
    FaceDisplay(const FaceDisplay&) = delete;
    FaceDisplay(FaceDisplay&&) = delete;
    FaceDisplay& operator=(const FaceDisplay&) = delete;
    FaceDisplay& operator=(FaceDisplay&&) = delete;

    // A missing or faulty panel is reported, not fatal: boot continues without a face.
    [[nodiscard]] esp_err_t init_display();
    void start(); // core 0, priority 4
    void run();   // 200 ms tick, renders when the face changes

   private:
    [[nodiscard]] esp_err_t init_panel();
    // Pushes the dirty stripes of fb_ (everything when previous_shown is false or prev_ is missing).
    [[nodiscard]] esp_err_t flush_frame(bool previous_shown);

    // sprite_blob_ holds the PSRAM copy of the sprites the renderer points into.
    using PsramPtr = std::unique_ptr<uint16_t, decltype(&heap_caps_free)>;
    using PsramBytes = std::unique_ptr<std::byte, decltype(&heap_caps_free)>;

    bny::CmdState& cmd_;
    bool ready_ = false;
    esp_lcd_panel_io_handle_t io_ = nullptr;
    esp_lcd_panel_handle_t panel_ = nullptr;
    PsramBytes sprite_blob_{nullptr, &heap_caps_free};
    PsramPtr fb_{nullptr, &heap_caps_free};
    PsramPtr prev_{nullptr, &heap_caps_free}; // last flushed frame for the dirty-stripe compare; null = full flush
};

} // namespace bnyfw
