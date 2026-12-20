#pragma once
// Face renderer: pure function over an RGB565 framebuffer, logical frame 320x240 (the panel is mounted rotated).
// Expressions compose generated parts (one head, eyes/nose/mouth/blush) over the bg; blink >= 50 swaps in the
// closed eyes and look offsets shift the eyes most. Error adds red X eyes and LowBatt a battery icon.
// The head bbox corners carry the sheet bg, so bg must stay at the default 0x1082.
#include "bny_command.hpp"
#include <cstddef>
#include <cstdint>
#include <span>

namespace bny {

inline constexpr int kFaceW = 320;
inline constexpr int kFaceH = 240;

enum class Expression : std::uint8_t { Idle, Happy, Sleep, Focus, Error, LowBatt };

struct FaceParams {
    Expression expr = Expression::Idle;
    std::int8_t look_x = 0;        // -3..3 eye offset (px scaled x8)
    std::int8_t look_y = 0;        // -3..3
    std::uint8_t blink = 0;        // 0 open .. 100 closed
    std::uint16_t bg = 0x1082;     // deep blue-grey
    std::uint16_t fg = 0xFFFF;     // white eyes
    std::uint16_t accent = 0xF800; // red (error / low battery)
    bool operator==(const FaceParams&) const = default;
};

void render_face(std::span<std::uint16_t> fb, int w, int h, const FaceParams& p);

// Sprite storage: flash reads are ~15 MB/s on S31 vs ~93 MB/s PSRAM, and every
// render streams the full sprite set. face_sprites_to_ram copies all arrays
// into dst (face_sprite_storage_bytes() bytes, 4 B-aligned per array) and
// repoints the renderer at the copy; dst must outlive every later render.
// Returns false (flash spans kept) when dst is undersized.
std::size_t face_sprite_storage_bytes();
bool face_sprites_to_ram(std::span<std::byte> dst);

// Expression for a robot mode; expired commands keep the last mode's face.
inline Expression expr_for_mode(Mode m) {
    switch (m) {
    case Mode::Walk:
        return Expression::Focus;
    case Mode::Squat:
    case Mode::Bounce:
        return Expression::Happy;
    case Mode::Sit:
        return Expression::Sleep;
    case Mode::Estop:
        return Expression::Error;
    case Mode::Stand:
        return Expression::Idle;
    }
    return Expression::Idle;
}

} // namespace bny
