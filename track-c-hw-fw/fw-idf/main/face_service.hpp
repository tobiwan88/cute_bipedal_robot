#pragma once
// Display + face loop (R1/D75, was init_display/face_task in main.cpp).
// Owns the panel handle and the PSRAM framebuffer + prev-frame copies
// (one boot-time alloc each in init_display, never in a loop).
#include "bny_cmd.hpp"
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

    void init_display();
    void start(); // pinned core0, prio 4, stack 4096 (R2 pinning)
    void run();   // face_task loop body (200 ms tick, renders on param change only)

   private:
    // PSRAM allocations, each freed by its unique_ptr deleter (never in a loop):
    // sprite_blob_ holds the face_sprites_to_ram copy the renderer points into.
    using PsramPtr = std::unique_ptr<uint16_t, decltype(&heap_caps_free)>;
    using PsramBytes = std::unique_ptr<std::byte, decltype(&heap_caps_free)>;

    bny::CmdState& cmd_;
    esp_lcd_panel_io_handle_t io_ = nullptr; // owned by the panel driver; kept for lifetime
    esp_lcd_panel_handle_t panel_ = nullptr;
    PsramBytes sprite_blob_{nullptr, &heap_caps_free};
    PsramPtr fb_{nullptr, &heap_caps_free};   // PSRAM framebuffer, one boot-time alloc
    PsramPtr prev_{nullptr, &heap_caps_free}; // last flushed frame (dirty-stripe compare); null = full flush
};

} // namespace bnyfw
