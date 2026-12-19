#include "bny_face.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstring>

// Composed face parts (gen_face_assets.py -> bny_face_assets_gen.hpp, rebuilt
// by the Makefile / fw-idf CMake). Without the generated header the renderer
// keeps the procedural shapes for every expression.
#if __has_include("bny_face_assets_gen.hpp")
#include "bny_face_assets_gen.hpp"
#define BNY_FACE_HAS_SPRITES 1
#else
#define BNY_FACE_HAS_SPRITES 0
#endif

namespace bny {
namespace {

inline void px(std::span<uint16_t> fb, int w, int h, int x, int y, uint16_t c) {
    if (x >= 0 && x < w && y >= 0 && y < h) fb[(size_t)y * (size_t)w + (size_t)x] = c;
}

// Row-span fill: clip once per row, then std::fill (no per-pixel bounds checks).
void fill_span(std::span<uint16_t> fb, int w, int h, int y, int x0, int x1, uint16_t c) {
    if (y < 0 || y >= h) return;
    x0 = std::max(x0, 0);
    x1 = std::min(x1, w - 1);
    if (x0 > x1) return;
    uint16_t* row = fb.data() + (size_t)y * (size_t)w;
    std::fill(row + x0, row + x1 + 1, c);
}

// Disc half-width table: kDiscHalf[r][|dy|] = floor(sqrt(r*r - dy*dy)), r <= 64
// (max radius used is 4: thick arcs/lines; headroom to 64). Integer sqrt only.
// Indexed by |dy|, so spans are symmetric in dy by construction.
inline constexpr int kDiscMaxR = 64;

consteval int isqrt_int(int n) {
    int r = 0;
    while ((r + 1) * (r + 1) <= n)
        ++r;
    return r;
}

consteval auto make_disc_table() {
    std::array<std::array<short, kDiscMaxR + 1>, kDiscMaxR + 1> t{};
    for (int r = 0; r <= kDiscMaxR; ++r)
        for (int dy = 0; dy <= kDiscMaxR; ++dy)
            t[r][dy] = (dy <= r) ? (short)isqrt_int(r * r - dy * dy) : (short)-1;
    return t;
}

inline constexpr auto kDiscHalf = make_disc_table();

consteval bool disc_table_sane() {
    for (int r = 0; r <= kDiscMaxR; ++r) {
        if (kDiscHalf[r][0] != r) return false;
        for (int dy = 0; dy <= r; ++dy) {
            const int hw = kDiscHalf[r][dy];
            if (hw < 0 || hw * hw + dy * dy > r * r || (hw + 1) * (hw + 1) + dy * dy <= r * r) return false;
            if (dy > 0 && hw > kDiscHalf[r][dy - 1]) return false;
        }
    }
    return true;
}
static_assert(disc_table_sane());

// Runtime integer sqrt for r > kDiscMaxR (span fill unchanged).
int isqrt_rt(int n) {
    int r = (int)std::sqrt((double)n);
    while ((r + 1) * (r + 1) <= n)
        ++r;
    while (r * r > n)
        --r;
    return r;
}

void disc(std::span<uint16_t> fb, int w, int h, int cx, int cy, int r, uint16_t c) {
    if (r < 0) return;
    for (int y = cy - r; y <= cy + r; ++y) {
        const int ady = std::abs(y - cy);
        const int hw = (r <= kDiscMaxR) ? (int)kDiscHalf[r][ady] : isqrt_rt(r * r - ady * ady);
        fill_span(fb, w, h, y, cx - hw, cx + hw, c);
    }
}

void ellipse(std::span<uint16_t> fb, int w, int h, int cx, int cy, int rx, int ry, uint16_t c) {
    if (rx <= 0 || ry <= 0) return;
    for (int y = cy - ry; y <= cy + ry; ++y) {
        const float t = 1.0f - (float)((y - cy) * (y - cy)) / (float)(ry * ry);
        if (t < 0.0f) continue;
        const int dx = (int)(rx * std::sqrt(t)); // same float formula as before: pixel-identical spans
        fill_span(fb, w, h, y, cx - dx, cx + dx, c);
    }
}

// Thick polyline arc of an ellipse between angles a0..a1 (rad).
void arc(
    std::span<uint16_t> fb, int w, int h, int cx, int cy, int rx, int ry, float a0, float a1, int thick, uint16_t c) {
    const int n = 48;
    for (int i = 0; i <= n; ++i) {
        const float a = a0 + (a1 - a0) * (float)i / (float)n;
        disc(fb, w, h, cx + (int)(rx * std::cos(a)), cy + (int)(ry * std::sin(a)), thick, c);
    }
}

void line(std::span<uint16_t> fb, int w, int h, int x0, int y0, int x1, int y1, int thick, uint16_t c) {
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

void rect_outline(std::span<uint16_t> fb, int w, int h, int x, int y, int rw, int rh, uint16_t c) {
    line(fb, w, h, x, y, x + rw, y, 1, c);
    line(fb, w, h, x + rw, y, x + rw, y + rh, 1, c);
    line(fb, w, h, x + rw, y + rh, x, y + rh, 1, c);
    line(fb, w, h, x, y + rh, x, y, 1, c);
}

#if BNY_FACE_HAS_SPRITES
// Composed face: opaque head + premultiplied RGB565 parts with per-pixel alpha
// (generator stores straight color premultiplied by alpha, so a part pixel over
// the head is src + dst * (255-a) / 255 per channel). Placements (x,y) are
// relative to the head sprite's top-left. Wink = closed one side + open other
// side, if a future mode wants it.
struct Part {
    const uint16_t* rgb;
    const uint8_t* alpha;
    int x, y, w, h;
};

// Sprite pointers: flash (generated arrays) until face_sprites_to_ram copies
// them into PSRAM at boot — flash reads run at ~15 MB/s on S31, PSRAM ~6x
// faster, and a render streams the whole 178 KB sprite set through them.
const uint16_t* sHead = kHead.data();
const uint16_t* sEyeOpenL = kPartEyeOpenL.data();
const uint8_t* sEyeOpenLAlpha = kPartEyeOpenLAlpha.data();
const uint16_t* sEyeOpenR = kPartEyeOpenR.data();
const uint8_t* sEyeOpenRAlpha = kPartEyeOpenRAlpha.data();
const uint16_t* sEyeHalfL = kPartEyeHalfL.data();
const uint8_t* sEyeHalfLAlpha = kPartEyeHalfLAlpha.data();
const uint16_t* sEyeHalfR = kPartEyeHalfR.data();
const uint8_t* sEyeHalfRAlpha = kPartEyeHalfRAlpha.data();
const uint16_t* sEyeClosedL = kPartEyeClosedL.data();
const uint8_t* sEyeClosedLAlpha = kPartEyeClosedLAlpha.data();
const uint16_t* sEyeClosedR = kPartEyeClosedR.data();
const uint8_t* sEyeClosedRAlpha = kPartEyeClosedRAlpha.data();
const uint16_t* sEyeHappyL = kPartEyeHappyL.data();
const uint8_t* sEyeHappyLAlpha = kPartEyeHappyLAlpha.data();
const uint16_t* sEyeHappyR = kPartEyeHappyR.data();
const uint8_t* sEyeHappyRAlpha = kPartEyeHappyRAlpha.data();
const uint16_t* sNose = kPartNose.data();
const uint8_t* sNoseAlpha = kPartNoseAlpha.data();
const uint16_t* sMouthW = kPartMouthW.data();
const uint8_t* sMouthWAlpha = kPartMouthWAlpha.data();
const uint16_t* sMouthOpen = kPartMouthOpen.data();
const uint8_t* sMouthOpenAlpha = kPartMouthOpenAlpha.data();
const uint16_t* sBlushL = kPartBlushL.data();
const uint8_t* sBlushLAlpha = kPartBlushLAlpha.data();
const uint16_t* sBlushR = kPartBlushR.data();
const uint8_t* sBlushRAlpha = kPartBlushRAlpha.data();

// Opaque centered blit with clipping (head).
void blit_head(std::span<uint16_t> fb, int w, int h, int ox, int oy) {
    for (int y = 0; y < h; ++y) {
        const int sy = y - oy;
        if (sy < 0 || sy >= kHeadH) continue;
        const int x0 = std::max(ox, 0);
        const int x1 = std::min(ox + kHeadW, w);
        if (x0 >= x1) continue;
        std::memcpy(fb.data() + (size_t)y * (size_t)w + (size_t)x0,
                    sHead + (size_t)sy * (size_t)kHeadW + (size_t)(x0 - ox),
                    (size_t)(x1 - x0) * sizeof(uint16_t));
    }
}

inline uint8_t expand5(uint16_t v) {
    return (uint8_t)(((v & 0x1F) << 3) | ((v & 0x1F) >> 2));
}
inline uint8_t expand6(uint16_t v) {
    const uint8_t c = (uint8_t)((v >> 5) & 0x3F);
    return (uint8_t)((c << 2) | (c >> 4));
}
inline uint16_t pack565(int r, int g, int b) {
    return (uint16_t)(((r >> 3) << 11) | (((g >> 2) & 0x3F) << 5) | (b >> 3));
}

// Premultiplied-alpha part over the head, clipped; (dx,dy) is the look shift.
// Opaque runs copy with memcpy (sequential fb writes); only the semi-transparent
// edge pixels blend per pixel.
void draw_part(std::span<uint16_t> fb, int w, int h, int ox, int oy, const Part& p, int dx, int dy) {
    for (int sy = 0; sy < p.h; ++sy) {
        const int y = oy + p.y + dy + sy;
        if (y < 0 || y >= h) continue;
        uint16_t* row = fb.data() + (size_t)y * (size_t)w;
        const uint8_t* arow = p.alpha + (size_t)sy * (size_t)p.w;
        const uint16_t* srow = p.rgb + (size_t)sy * (size_t)p.w;
        const int dst_x = ox + p.x + dx;
        const int sx0 = std::max(0, -dst_x);
        const int sx1 = std::min(p.w, w - dst_x);
        int sx = sx0;
        while (sx < sx1) {
            const uint8_t a = arow[sx];
            if (a == 0) {
                ++sx;
                continue;
            }
            const int x = dst_x + sx;
            if (a == 255) {
                int run = sx + 1;
                while (run < sx1 && arow[run] == 255)
                    ++run;
                std::memcpy(row + x, srow + sx, (size_t)(run - sx) * sizeof(uint16_t));
                sx = run;
                continue;
            }
            const uint16_t s = srow[sx];
            const uint16_t d = row[x];
            const int inv = 255 - a;
            row[x] = pack565(expand5(s >> 11) + expand5(d >> 11) * inv / 255,
                             expand6(s) + expand6(d) * inv / 255,
                             expand5(s) + expand5(d) * inv / 255);
            ++sx;
        }
    }
}

void render_sprite_face(std::span<uint16_t> fb, int w, int h, const FaceParams& p) {
    const int ox = (w - kHeadW) / 2, oy = (h - kHeadH) / 2;
    // bg only outside the head rect (the opaque head blit covers the rest) —
    // a full-frame fill cost 1.65 ms of PSRAM writes on target.
    for (int y = 0; y < h; ++y) {
        if (y < oy || y >= oy + kHeadH) {
            fill_span(fb, w, h, y, 0, w - 1, p.bg);
        } else {
            fill_span(fb, w, h, y, 0, ox - 1, p.bg);
            fill_span(fb, w, h, y, ox + kHeadW, w - 1, p.bg);
        }
    }
    blit_head(fb, w, h, ox, oy);
    const int ex = (int)p.look_x * 3, ey = (int)p.look_y * 2; // eyes lead the look
    const int mx = p.look_x, my = p.look_y;                   // features follow at 1/3
    draw_part(
        fb, w, h, ox, oy, Part{sBlushL, sBlushLAlpha, kPartBlushLX, kPartBlushLY, kPartBlushLW, kPartBlushLH}, mx, my);
    draw_part(
        fb, w, h, ox, oy, Part{sBlushR, sBlushRAlpha, kPartBlushRX, kPartBlushRY, kPartBlushRW, kPartBlushRH}, mx, my);
    draw_part(fb, w, h, ox, oy, Part{sNose, sNoseAlpha, kPartNoseX, kPartNoseY, kPartNoseW, kPartNoseH}, mx, my);
    if (p.expr == Expr::Happy) {
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sMouthOpen, sMouthOpenAlpha, kPartMouthOpenX, kPartMouthOpenY, kPartMouthOpenW, kPartMouthOpenH},
                  mx,
                  my);
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeHappyL, sEyeHappyLAlpha, kPartEyeHappyLX, kPartEyeHappyLY, kPartEyeHappyLW, kPartEyeHappyLH},
                  ex,
                  ey);
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeHappyR, sEyeHappyRAlpha, kPartEyeHappyRX, kPartEyeHappyRY, kPartEyeHappyRW, kPartEyeHappyRH},
                  ex,
                  ey);
        return;
    }
    draw_part(
        fb, w, h, ox, oy, Part{sMouthW, sMouthWAlpha, kPartMouthWX, kPartMouthWY, kPartMouthWW, kPartMouthWH}, mx, my);
    if (p.expr == Expr::Error) { // red X over the open-eye spots (no error-eye part exists)
        const int exs[2] = {ox + kPartEyeOpenLX + kPartEyeOpenLW / 2 + ex,
                            ox + kPartEyeOpenRX + kPartEyeOpenRW / 2 + ex};
        const int ecy = oy + kPartEyeOpenLY + kPartEyeOpenLH / 2 + ey;
        const int hx = kPartEyeOpenLW * 2 / 5, hy = kPartEyeOpenLH * 2 / 5;
        for (int ecx : exs) {
            line(fb, w, h, ecx - hx, ecy - hy, ecx + hx, ecy + hy, 3, p.accent);
            line(fb, w, h, ecx + hx, ecy - hy, ecx - hx, ecy + hy, 3, p.accent);
        }
        return;
    }
    if (p.expr == Expr::LowBatt) { // tired half eyes + battery icon in the corner
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeHalfL, sEyeHalfLAlpha, kPartEyeHalfLX, kPartEyeHalfLY, kPartEyeHalfLW, kPartEyeHalfLH},
                  ex,
                  ey);
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeHalfR, sEyeHalfRAlpha, kPartEyeHalfRX, kPartEyeHalfRY, kPartEyeHalfRW, kPartEyeHalfRH},
                  ex,
                  ey);
        rect_outline(fb, w, h, w - 70, 14, 46, 20, p.fg);
        for (int y = 18; y < 31; ++y)
            for (int x = w - 66; x < w - 58; ++x)
                px(fb, w, h, x, y, p.accent);
        return;
    }
    const bool closed = p.blink >= 50 || p.expr == Expr::Sleep;
    const bool half = p.expr == Expr::Focus && !closed;
    if (closed) {
        draw_part(
            fb,
            w,
            h,
            ox,
            oy,
            Part{sEyeClosedL, sEyeClosedLAlpha, kPartEyeClosedLX, kPartEyeClosedLY, kPartEyeClosedLW, kPartEyeClosedLH},
            ex,
            ey);
        draw_part(
            fb,
            w,
            h,
            ox,
            oy,
            Part{sEyeClosedR, sEyeClosedRAlpha, kPartEyeClosedRX, kPartEyeClosedRY, kPartEyeClosedRW, kPartEyeClosedRH},
            ex,
            ey);
    } else if (half) {
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeHalfL, sEyeHalfLAlpha, kPartEyeHalfLX, kPartEyeHalfLY, kPartEyeHalfLW, kPartEyeHalfLH},
                  ex,
                  ey);
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeHalfR, sEyeHalfRAlpha, kPartEyeHalfRX, kPartEyeHalfRY, kPartEyeHalfRW, kPartEyeHalfRH},
                  ex,
                  ey);
    } else {
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeOpenL, sEyeOpenLAlpha, kPartEyeOpenLX, kPartEyeOpenLY, kPartEyeOpenLW, kPartEyeOpenLH},
                  ex,
                  ey);
        draw_part(fb,
                  w,
                  h,
                  ox,
                  oy,
                  Part{sEyeOpenR, sEyeOpenRAlpha, kPartEyeOpenRX, kPartEyeOpenRY, kPartEyeOpenRW, kPartEyeOpenRH},
                  ex,
                  ey);
    }
}
#endif

} // namespace

#if BNY_FACE_HAS_SPRITES
size_t face_sprite_storage_bytes() {
    auto A = [](size_t n) { return (n + 3) & ~(size_t)3; }; // per-array 4 B alignment, as in the copy below
    return A(kHead.size() * sizeof(uint16_t)) + A(kPartEyeOpenL.size() * sizeof(uint16_t)) +
           A(kPartEyeOpenLAlpha.size()) + A(kPartEyeOpenR.size() * sizeof(uint16_t)) + A(kPartEyeOpenRAlpha.size()) +
           A(kPartEyeHalfL.size() * sizeof(uint16_t)) + A(kPartEyeHalfLAlpha.size()) +
           A(kPartEyeHalfR.size() * sizeof(uint16_t)) + A(kPartEyeHalfRAlpha.size()) +
           A(kPartEyeClosedL.size() * sizeof(uint16_t)) + A(kPartEyeClosedLAlpha.size()) +
           A(kPartEyeClosedR.size() * sizeof(uint16_t)) + A(kPartEyeClosedRAlpha.size()) +
           A(kPartEyeHappyL.size() * sizeof(uint16_t)) + A(kPartEyeHappyLAlpha.size()) +
           A(kPartEyeHappyR.size() * sizeof(uint16_t)) + A(kPartEyeHappyRAlpha.size()) +
           A(kPartNose.size() * sizeof(uint16_t)) + A(kPartNoseAlpha.size()) +
           A(kPartMouthW.size() * sizeof(uint16_t)) + A(kPartMouthWAlpha.size()) +
           A(kPartMouthOpen.size() * sizeof(uint16_t)) + A(kPartMouthOpenAlpha.size()) +
           A(kPartBlushL.size() * sizeof(uint16_t)) + A(kPartBlushLAlpha.size()) +
           A(kPartBlushR.size() * sizeof(uint16_t)) + A(kPartBlushRAlpha.size());
}

// Copies every sprite array into dst (face_sprite_storage_bytes() bytes, e.g. a
// PSRAM allocation) in the order below and repoints the renderers at the copy.
bool face_sprites_to_ram(void* dst) {
    if (!dst) return false;
    uint8_t* p = static_cast<uint8_t*>(dst);
    auto alignp = [&]() { p = reinterpret_cast<uint8_t*>((reinterpret_cast<uintptr_t>(p) + 3) & ~(uintptr_t)3); };
    auto put16 = [&](const uint16_t* src, size_t n, const uint16_t*& slot) {
        alignp();
        std::memcpy(p, src, n * sizeof(uint16_t));
        slot = reinterpret_cast<const uint16_t*>(p);
        p += n * sizeof(uint16_t);
    };
    auto put8 = [&](const uint8_t* src, size_t n, const uint8_t*& slot) {
        alignp();
        std::memcpy(p, src, n);
        slot = p;
        p += n;
    };
    put16(kHead.data(), kHead.size(), sHead);
    put16(kPartEyeOpenL.data(), kPartEyeOpenL.size(), sEyeOpenL);
    put8(kPartEyeOpenLAlpha.data(), kPartEyeOpenLAlpha.size(), sEyeOpenLAlpha);
    put16(kPartEyeOpenR.data(), kPartEyeOpenR.size(), sEyeOpenR);
    put8(kPartEyeOpenRAlpha.data(), kPartEyeOpenRAlpha.size(), sEyeOpenRAlpha);
    put16(kPartEyeHalfL.data(), kPartEyeHalfL.size(), sEyeHalfL);
    put8(kPartEyeHalfLAlpha.data(), kPartEyeHalfLAlpha.size(), sEyeHalfLAlpha);
    put16(kPartEyeHalfR.data(), kPartEyeHalfR.size(), sEyeHalfR);
    put8(kPartEyeHalfRAlpha.data(), kPartEyeHalfRAlpha.size(), sEyeHalfRAlpha);
    put16(kPartEyeClosedL.data(), kPartEyeClosedL.size(), sEyeClosedL);
    put8(kPartEyeClosedLAlpha.data(), kPartEyeClosedLAlpha.size(), sEyeClosedLAlpha);
    put16(kPartEyeClosedR.data(), kPartEyeClosedR.size(), sEyeClosedR);
    put8(kPartEyeClosedRAlpha.data(), kPartEyeClosedRAlpha.size(), sEyeClosedRAlpha);
    put16(kPartEyeHappyL.data(), kPartEyeHappyL.size(), sEyeHappyL);
    put8(kPartEyeHappyLAlpha.data(), kPartEyeHappyLAlpha.size(), sEyeHappyLAlpha);
    put16(kPartEyeHappyR.data(), kPartEyeHappyR.size(), sEyeHappyR);
    put8(kPartEyeHappyRAlpha.data(), kPartEyeHappyRAlpha.size(), sEyeHappyRAlpha);
    put16(kPartNose.data(), kPartNose.size(), sNose);
    put8(kPartNoseAlpha.data(), kPartNoseAlpha.size(), sNoseAlpha);
    put16(kPartMouthW.data(), kPartMouthW.size(), sMouthW);
    put8(kPartMouthWAlpha.data(), kPartMouthWAlpha.size(), sMouthWAlpha);
    put16(kPartMouthOpen.data(), kPartMouthOpen.size(), sMouthOpen);
    put8(kPartMouthOpenAlpha.data(), kPartMouthOpenAlpha.size(), sMouthOpenAlpha);
    put16(kPartBlushL.data(), kPartBlushL.size(), sBlushL);
    put8(kPartBlushLAlpha.data(), kPartBlushLAlpha.size(), sBlushLAlpha);
    put16(kPartBlushR.data(), kPartBlushR.size(), sBlushR);
    put8(kPartBlushRAlpha.data(), kPartBlushRAlpha.size(), sBlushRAlpha);
    return true;
}
#else
size_t face_sprite_storage_bytes() {
    return 0;
}
bool face_sprites_to_ram(void*) {
    return false;
}
#endif

void render_face(std::span<uint16_t> fb, int w, int h, const FaceParams& p) {
    if (w <= 0 || h <= 0 || fb.size() < (size_t)w * (size_t)h) return;

#if BNY_FACE_HAS_SPRITES
    // Composed expressions (all six; Error/LowBatt overlay procedural marks on
    // the head, border bg fill inside). Procedural below is the no-assets path.
    render_sprite_face(fb, w, h, p);
    return;
#endif
    std::fill(fb.begin(), fb.begin() + (size_t)w * (size_t)h, p.bg);

    const int lx = w / 2, eye_y = h * 42 / 100, mouth_y = h * 68 / 100;
    const int ex_l = w * 32 / 100 + p.look_x * 8, ex_r = w * 68 / 100 + p.look_x * 8;
    const int ey = eye_y + p.look_y * 6;
    int ry = h * 14 / 100;
    const int rx = w * 8 / 100;
    const float open = 1.0f - (float)std::min<uint8_t>(p.blink, 100) / 100.0f;
    ry = std::max(2, (int)(ry * open));

    switch (p.expr) {
    case Expr::Error:
        for (int ex : {ex_l, ex_r}) {
            line(fb, w, h, ex - rx, ey - ry, ex + rx, ey + ry, 3, p.accent);
            line(fb, w, h, ex + rx, ey - ry, ex - rx, ey + ry, 3, p.accent);
        }
        line(fb, w, h, lx - 30, mouth_y, lx - 10, mouth_y - 8, 3, p.accent);
        line(fb, w, h, lx - 10, mouth_y - 8, lx + 10, mouth_y + 8, 3, p.accent);
        line(fb, w, h, lx + 10, mouth_y + 8, lx + 30, mouth_y, 3, p.accent);
        break;
    case Expr::Happy:
        for (int ex : {ex_l, ex_r})
            arc(fb, w, h, ex, ey, rx, ry, 3.14159f, 6.28318f, 4, p.fg);
        ellipse(fb, w, h, lx, mouth_y, 26, 16, p.fg);
        ellipse(fb, w, h, w * 16 / 100, h * 60 / 100, 22, 12, p.blush);
        ellipse(fb, w, h, w * 84 / 100, h * 60 / 100, 22, 12, p.blush);
        break;
    case Expr::Sleep:
        for (int ex : {ex_l, ex_r})
            ellipse(fb, w, h, ex, ey, rx, 3, p.fg);
        ellipse(fb, w, h, lx, mouth_y, 8, 10, p.fg);
        break;
    case Expr::LowBatt:
        ellipse(fb, w, h, ex_l, ey, rx, ry, p.fg);
        ellipse(fb, w, h, ex_r, ey, rx, ry, p.fg);
        arc(fb, w, h, lx, mouth_y - 6, 20, 12, 0.3f, 2.8f, 3, p.fg);
        rect_outline(fb, w, h, w - 70, 14, 46, 20, p.fg);
        for (int y = 18; y < 31; ++y)
            for (int x = w - 66; x < w - 66 + 8; ++x)
                px(fb, w, h, x, y, p.accent);
        break;
    case Expr::Focus: {
        const int fry = std::max(2, ry * 7 / 10);
        ellipse(fb, w, h, ex_l, ey, rx, fry, p.fg);
        ellipse(fb, w, h, ex_r, ey, rx, fry, p.fg);
        line(fb, w, h, lx - 18, mouth_y, lx + 18, mouth_y, 3, p.fg);
        break;
    }
    case Expr::Idle:
    default:
        ellipse(fb, w, h, ex_l, ey, rx, ry, p.fg);
        ellipse(fb, w, h, ex_r, ey, rx, ry, p.fg);
        arc(fb, w, h, lx, mouth_y - 8, 22, 13, 0.4f, 2.7f, 3, p.fg);
        ellipse(fb, w, h, w * 16 / 100, h * 60 / 100, 22, 12, p.blush);
        ellipse(fb, w, h, w * 84 / 100, h * 60 / 100, 22, 12, p.blush);
        break;
    }
}

} // namespace bny
