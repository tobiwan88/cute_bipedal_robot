#include "bny_face.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <type_traits>

#include "bny_face_assets_gen.hpp" // from gen_face_assets.py

namespace bny {
namespace {

inline void px(std::span<std::uint16_t> fb, int w, int h, int x, int y, std::uint16_t c) {
    if (x >= 0 && x < w && y >= 0 && y < h)
        fb[static_cast<std::size_t>(y) * static_cast<std::size_t>(w) + static_cast<std::size_t>(x)] = c;
}

// Row-span fill: clip once per row, then std::fill (no per-pixel bounds checks).
void fill_span(std::span<std::uint16_t> fb, int w, int h, int y, int x0, int x1, std::uint16_t c) {
    if (y < 0 || y >= h) return;
    x0 = std::max(x0, 0);
    x1 = std::min(x1, w - 1);
    if (x0 > x1) return;
    std::uint16_t* row = fb.data() + static_cast<std::size_t>(y) * static_cast<std::size_t>(w);
    std::fill(row + x0, row + x1 + 1, c);
}

// kDiscHalf[r][|dy|] = floor(sqrt(r*r - dy*dy)); symmetric in dy by construction.
inline constexpr std::size_t kDiscMaxR = 64;

consteval std::size_t isqrt_int(std::size_t n) {
    std::size_t r = 0;
    while ((r + 1) * (r + 1) <= n)
        ++r;
    return r;
}

consteval auto make_disc_table() {
    std::array<std::array<short, kDiscMaxR + 1>, kDiscMaxR + 1> t{};
    for (std::size_t r = 0; r <= kDiscMaxR; ++r)
        for (std::size_t dy = 0; dy <= kDiscMaxR; ++dy)
            t[r][dy] = (dy <= r) ? static_cast<short>(isqrt_int(r * r - dy * dy)) : static_cast<short>(-1);
    return t;
}

inline constexpr auto kDiscHalf = make_disc_table();

consteval bool disc_table_sane() {
    for (std::size_t r = 0; r <= kDiscMaxR; ++r) {
        if (kDiscHalf[r][0] != static_cast<short>(r)) return false;
        for (std::size_t dy = 0; dy <= r; ++dy) {
            const auto hw = static_cast<std::size_t>(kDiscHalf[r][dy]);
            if (hw * hw + dy * dy > r * r || (hw + 1) * (hw + 1) + dy * dy <= r * r) return false;
            if (dy > 0 && kDiscHalf[r][dy] > kDiscHalf[r][dy - 1]) return false;
        }
    }
    return true;
}
static_assert(disc_table_sane());

// Integer sqrt for r > kDiscMaxR.
int isqrt_rt(int n) {
    int r = static_cast<int>(std::sqrt(static_cast<double>(n)));
    while ((r + 1) * (r + 1) <= n)
        ++r;
    while (r * r > n)
        --r;
    return r;
}

void disc(std::span<std::uint16_t> fb, int w, int h, int cx, int cy, int r, std::uint16_t c) {
    if (r < 0) return;
    for (int y = cy - r; y <= cy + r; ++y) {
        const int ady = std::abs(y - cy);
        const int hw = (static_cast<std::size_t>(r) <= kDiscMaxR)
                           ? static_cast<int>(kDiscHalf[static_cast<std::size_t>(r)][static_cast<std::size_t>(ady)])
                           : isqrt_rt(r * r - ady * ady);
        fill_span(fb, w, h, y, cx - hw, cx + hw, c);
    }
}

void line(std::span<std::uint16_t> fb, int w, int h, int x0, int y0, int x1, int y1, int thick, std::uint16_t c) {
    const int dx = std::abs(x1 - x0), dy = -std::abs(y1 - y0);
    const int sx = (x0 < x1) ? 1 : -1, sy = (y0 < y1) ? 1 : -1;
    int err = dx + dy;
    for (;;) {
        disc(fb, w, h, x0, y0, thick, c);
        if (x0 == x1 && y0 == y1) break;
        const int e2 = 2 * err;
        if (e2 >= dy) {
            err += dy;
            x0 += sx;
        }
        if (e2 <= dx) {
            err += dx;
            y0 += sy;
        }
    }
}

void rect_outline(std::span<std::uint16_t> fb, int w, int h, int x, int y, int rw, int rh, std::uint16_t c) {
    line(fb, w, h, x, y, x + rw, y, 1, c);
    line(fb, w, h, x + rw, y, x + rw, y + rh, 1, c);
    line(fb, w, h, x + rw, y + rh, x, y + rh, 1, c);
    line(fb, w, h, x, y + rh, x, y, 1, c);
}

// Premultiplied RGB565 parts with per-pixel alpha: a part pixel over the head is src + dst * (255-a) / 255 per
// channel. Placements are relative to the head sprite's top-left.
struct Sprite {
    std::span<const std::uint16_t> rgb;
    std::span<const std::uint8_t> alpha;
    int x, y, w, h;
};

enum class Part : std::size_t {
    BlushL,
    BlushR,
    Nose,
    MouthW,
    MouthOpen,
    EyeOpenL,
    EyeOpenR,
    EyeHalfL,
    EyeHalfR,
    EyeClosedL,
    EyeClosedR,
    EyeHappyL,
    EyeHappyR,
    Count
};

// The one mutable sprite state: spans point into flash until face_sprites_to_ram moves them to PSRAM.
std::span<const std::uint16_t> g_head = kHead;
std::array<Sprite, static_cast<std::size_t>(Part::Count)> g_sprites{{
    {kPartBlushL, kPartBlushLAlpha, kPartBlushLX, kPartBlushLY, kPartBlushLW, kPartBlushLH},
    {kPartBlushR, kPartBlushRAlpha, kPartBlushRX, kPartBlushRY, kPartBlushRW, kPartBlushRH},
    {kPartNose, kPartNoseAlpha, kPartNoseX, kPartNoseY, kPartNoseW, kPartNoseH},
    {kPartMouthW, kPartMouthWAlpha, kPartMouthWX, kPartMouthWY, kPartMouthWW, kPartMouthWH},
    {kPartMouthOpen, kPartMouthOpenAlpha, kPartMouthOpenX, kPartMouthOpenY, kPartMouthOpenW, kPartMouthOpenH},
    {kPartEyeOpenL, kPartEyeOpenLAlpha, kPartEyeOpenLX, kPartEyeOpenLY, kPartEyeOpenLW, kPartEyeOpenLH},
    {kPartEyeOpenR, kPartEyeOpenRAlpha, kPartEyeOpenRX, kPartEyeOpenRY, kPartEyeOpenRW, kPartEyeOpenRH},
    {kPartEyeHalfL, kPartEyeHalfLAlpha, kPartEyeHalfLX, kPartEyeHalfLY, kPartEyeHalfLW, kPartEyeHalfLH},
    {kPartEyeHalfR, kPartEyeHalfRAlpha, kPartEyeHalfRX, kPartEyeHalfRY, kPartEyeHalfRW, kPartEyeHalfRH},
    {kPartEyeClosedL, kPartEyeClosedLAlpha, kPartEyeClosedLX, kPartEyeClosedLY, kPartEyeClosedLW, kPartEyeClosedLH},
    {kPartEyeClosedR, kPartEyeClosedRAlpha, kPartEyeClosedRX, kPartEyeClosedRY, kPartEyeClosedRW, kPartEyeClosedRH},
    {kPartEyeHappyL, kPartEyeHappyLAlpha, kPartEyeHappyLX, kPartEyeHappyLY, kPartEyeHappyLW, kPartEyeHappyLH},
    {kPartEyeHappyR, kPartEyeHappyRAlpha, kPartEyeHappyRX, kPartEyeHappyRY, kPartEyeHappyRW, kPartEyeHappyRH},
}};

template <typename Visit> void visit_sprite_arrays(Visit&& visit) {
    visit(g_head);
    for (Sprite& sprite : g_sprites) {
        visit(sprite.rgb);
        visit(sprite.alpha);
    }
}

constexpr std::size_t align4(std::size_t n) {
    return (n + 3) & ~std::size_t{3};
}

// An unaligned destination start costs up to 3 bytes before the first array.
constexpr std::size_t kUnalignedStartSlack = 3;

// Opaque head blit with clipping.
void blit_head(std::span<std::uint16_t> fb, int w, int h, int ox, int oy) {
    for (int y = 0; y < h; ++y) {
        const int sy = y - oy;
        if (sy < 0 || sy >= kHeadH) continue;
        const int x0 = std::max(ox, 0);
        const int x1 = std::min(ox + kHeadW, w);
        if (x0 >= x1) continue;
        std::memcpy(fb.data() + static_cast<std::size_t>(y) * static_cast<std::size_t>(w) +
                        static_cast<std::size_t>(x0),
                    g_head.data() + static_cast<std::size_t>(sy) * static_cast<std::size_t>(kHeadW) +
                        static_cast<std::size_t>(x0 - ox),
                    static_cast<std::size_t>(x1 - x0) * sizeof(std::uint16_t));
    }
}

inline std::uint8_t expand5(std::uint16_t v) {
    return static_cast<std::uint8_t>(((v & 0x1F) << 3) | ((v & 0x1F) >> 2));
}
inline std::uint8_t expand6(std::uint16_t v) {
    const std::uint8_t c = static_cast<std::uint8_t>((v >> 5) & 0x3F);
    return static_cast<std::uint8_t>((c << 2) | (c >> 4));
}
inline std::uint16_t pack565(int r, int g, int b) {
    return static_cast<std::uint16_t>(((r >> 3) << 11) | (((g >> 2) & 0x3F) << 5) | (b >> 3));
}

// (dx, dy) is the look shift. Opaque runs copy with memcpy; only semi-transparent edge pixels blend per pixel.
void draw_part(std::span<std::uint16_t> fb, int w, int h, int ox, int oy, const Sprite& p, int dx, int dy) {
    for (int sy = 0; sy < p.h; ++sy) {
        const int y = oy + p.y + dy + sy;
        if (y < 0 || y >= h) continue;
        std::uint16_t* row = fb.data() + static_cast<std::size_t>(y) * static_cast<std::size_t>(w);
        const std::uint8_t* arow = p.alpha.data() + static_cast<std::size_t>(sy) * static_cast<std::size_t>(p.w);
        const std::uint16_t* srow = p.rgb.data() + static_cast<std::size_t>(sy) * static_cast<std::size_t>(p.w);
        const int dst_x = ox + p.x + dx;
        const int sx0 = std::max(0, -dst_x);
        const int sx1 = std::min(p.w, w - dst_x);
        int sx = sx0;
        while (sx < sx1) {
            const std::uint8_t a = arow[sx];
            if (a == 0) {
                ++sx;
                continue;
            }
            const int x = dst_x + sx;
            if (a == 255) {
                int run = sx + 1;
                while (run < sx1 && arow[run] == 255)
                    ++run;
                std::memcpy(row + x, srow + sx, static_cast<std::size_t>(run - sx) * sizeof(std::uint16_t));
                sx = run;
                continue;
            }
            const std::uint16_t s = srow[sx];
            const std::uint16_t d = row[x];
            const int inv = 255 - a;
            row[x] = pack565(expand5(s >> 11) + expand5(d >> 11) * inv / 255,
                             expand6(s) + expand6(d) * inv / 255,
                             expand5(s) + expand5(d) * inv / 255);
            ++sx;
        }
    }
}

} // namespace

std::size_t face_sprite_storage_bytes() {
    std::size_t bytes = kUnalignedStartSlack;
    visit_sprite_arrays([&](auto& slot) { bytes += align4(slot.size_bytes()); });
    return bytes;
}

// Copies every sprite array into dst and repoints the renderer at the copy; dst must outlive every later render.
bool face_sprites_to_ram(std::span<std::byte> dst) {
    if (dst.size() < face_sprite_storage_bytes()) return false;
    auto cursor = reinterpret_cast<std::uintptr_t>(dst.data());
    visit_sprite_arrays([&](auto& slot) {
        using Element = std::remove_const_t<typename std::remove_reference_t<decltype(slot)>::element_type>;
        cursor = align4(cursor);
        auto* copy = reinterpret_cast<Element*>(cursor);
        std::memcpy(copy, slot.data(), slot.size_bytes());
        slot = {copy, slot.size()};
        cursor += slot.size_bytes();
    });
    return true;
}

void render_face(std::span<std::uint16_t> fb, const FaceParams& p) {
    constexpr int w = kFaceW, h = kFaceH;
    if (fb.size() < static_cast<std::size_t>(w) * static_cast<std::size_t>(h)) return;
    const int ox = (w - kHeadW) / 2, oy = (h - kHeadH) / 2;
    // bg only outside the head rect: a full-frame fill cost 1.65 ms of PSRAM writes on target.
    for (int y = 0; y < h; ++y) {
        if (y < oy || y >= oy + kHeadH) {
            fill_span(fb, w, h, y, 0, w - 1, p.bg);
        } else {
            fill_span(fb, w, h, y, 0, ox - 1, p.bg);
            fill_span(fb, w, h, y, ox + kHeadW, w - 1, p.bg);
        }
    }
    blit_head(fb, w, h, ox, oy);

    const int eye_dx = static_cast<int>(p.look_x) * 3, eye_dy = static_cast<int>(p.look_y) * 2; // eyes lead the look
    const int feature_dx = p.look_x, feature_dy = p.look_y; // features follow at 1/3
    const auto draw = [&](Part part, int dx, int dy) {
        draw_part(fb, w, h, ox, oy, g_sprites[static_cast<std::size_t>(part)], dx, dy);
    };
    const auto feature = [&](Part part) { draw(part, feature_dx, feature_dy); };
    const auto eyes = [&](Part left, Part right) {
        draw(left, eye_dx, eye_dy);
        draw(right, eye_dx, eye_dy);
    };

    feature(Part::BlushL);
    feature(Part::BlushR);
    feature(Part::Nose);
    if (p.expr == Expression::Happy) {
        feature(Part::MouthOpen);
        eyes(Part::EyeHappyL, Part::EyeHappyR);
        return;
    }
    feature(Part::MouthW);
    if (p.expr == Expression::Error) { // red X over the open-eye spots (no error-eye part exists)
        const int centres_x[2] = {ox + kPartEyeOpenLX + kPartEyeOpenLW / 2 + eye_dx,
                                  ox + kPartEyeOpenRX + kPartEyeOpenRW / 2 + eye_dx};
        const int centre_y = oy + kPartEyeOpenLY + kPartEyeOpenLH / 2 + eye_dy;
        const int half_w = kPartEyeOpenLW * 2 / 5, half_h = kPartEyeOpenLH * 2 / 5;
        for (const int cx : centres_x) {
            line(fb, w, h, cx - half_w, centre_y - half_h, cx + half_w, centre_y + half_h, 3, p.accent);
            line(fb, w, h, cx + half_w, centre_y - half_h, cx - half_w, centre_y + half_h, 3, p.accent);
        }
        return;
    }
    if (p.expr == Expression::LowBatt) { // tired half eyes + battery icon in the corner
        eyes(Part::EyeHalfL, Part::EyeHalfR);
        rect_outline(fb, w, h, w - 70, 14, 46, 20, p.fg);
        for (int y = 18; y < 31; ++y)
            for (int x = w - 66; x < w - 58; ++x)
                px(fb, w, h, x, y, p.accent);
        return;
    }
    const bool closed = p.blink >= 50 || p.expr == Expression::Sleep;
    if (closed)
        eyes(Part::EyeClosedL, Part::EyeClosedR);
    else if (p.expr == Expression::Focus)
        eyes(Part::EyeHalfL, Part::EyeHalfR);
    else
        eyes(Part::EyeOpenL, Part::EyeOpenR);
}

} // namespace bny
