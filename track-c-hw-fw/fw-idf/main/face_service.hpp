#pragma once
// Display + face loop (R1/D75, was init_display/face_task in main.cpp).
// Owns the panel handle and the PSRAM framebuffer + prev-frame copies
// (one boot-time alloc each in init_display, never in a loop).
#include "bny_cmd.hpp"
#include "esp_lcd_panel_io.h"
#include <cstdint>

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
    static void task_entry(void* arg);

   private:
    bny::CmdState& cmd_;
    esp_lcd_panel_handle_t panel_ = nullptr;
    uint16_t* fb_ = nullptr;   // PSRAM framebuffer, one boot-time alloc (never in a loop)
    uint16_t* prev_ = nullptr; // PSRAM copy of last flushed frame (dirty-stripe compare); null = full flush
};

} // namespace bnyfw
