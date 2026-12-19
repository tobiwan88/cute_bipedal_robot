#pragma once
// Lean face renderer: pure function over an RGB565 framebuffer (span), no heap/OS.
// Logical frame 320x240 (panel mounted rotated, swap-XY in the esp_lcd binding).
// Host-testable: same code renders test frames on PC and flushes via DMA on target.
// All expressions compose generated parts (gen_face_assets.py: one head +
// eyes/nose/mouth/blush) over the bg; blink>=50 swaps in the closed eyes,
// look offsets shift eyes most, other features less. Error adds red X eyes
// and LowBatt a battery icon procedurally on the head. The no-assets build
// stays fully procedural. Head bbox corners carry the sheet bg, so bg must
// stay at the default 0x1082.
#include "bny_cmd.hpp"
#include <cstddef>
#include <cstdint>
#include <span>

namespace bny {

inline constexpr int kFaceW = 320;
inline constexpr int kFaceH = 240;

enum class Expr : uint8_t { Idle, Happy, Sleep, Focus, Error, LowBatt };

struct FaceParams {
    Expr expr = Expr::Idle;
    int8_t look_x = 0;        // -3..3 eye offset (px scaled x8)
    int8_t look_y = 0;        // -3..3
    uint8_t blink = 0;        // 0 open .. 100 closed
    uint16_t bg = 0x1082;     // deep blue-grey
    uint16_t fg = 0xFFFF;     // white eyes
    uint16_t blush = 0xF9B2;  // pastel pink
    uint16_t accent = 0xF800; // red (error / low battery)
    bool operator==(const FaceParams&) const = default;
};

void render_face(std::span<uint16_t> fb, int w, int h, const FaceParams& p);

// Sprite storage: flash reads are ~15 MB/s on S31 vs ~93 MB/s PSRAM, and every
// render streams the full sprite set. face_sprites_to_ram copies all arrays
// into dst (face_sprite_storage_bytes() bytes, 4 B-aligned per array) and
// repoints the renderer at the copy; dst must outlive every later render.
// Returns false (flash spans kept) when dst is undersized or no-assets.
size_t face_sprite_storage_bytes();
bool face_sprites_to_ram(std::span<std::byte> dst);

// Expression for a robot mode; expired commands keep the last mode's face.
inline Expr expr_for_mode(Mode m) {
    switch (m) {
    case Mode::Walk:
        return Expr::Focus;
    case Mode::Squat:
        return Expr::Happy;
    case Mode::Sit:
        return Expr::Sleep;
    case Mode::Estop:
        return Expr::Error;
    case Mode::Stand:
        return Expr::Idle;
    }
    return Expr::Idle;
}

} // namespace bny
