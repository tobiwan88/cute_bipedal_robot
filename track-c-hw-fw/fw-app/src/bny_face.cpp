#include "bny_face.hpp"
#include <algorithm>
#include <cmath>

namespace bny {
namespace {

inline void px(std::span<uint16_t> fb, int w, int h, int x, int y, uint16_t c) {
    if (x >= 0 && x < w && y >= 0 && y < h) fb[(size_t)y * (size_t)w + (size_t)x] = c;
}

void disc(std::span<uint16_t> fb, int w, int h, int cx, int cy, int r, uint16_t c) {
    for (int y = cy - r; y <= cy + r; ++y)
        for (int x = cx - r; x <= cx + r; ++x)
            if ((x - cx) * (x - cx) + (y - cy) * (y - cy) <= r * r) px(fb, w, h, x, y, c);
}

void ellipse(std::span<uint16_t> fb, int w, int h, int cx, int cy, int rx, int ry, uint16_t c) {
    if (rx <= 0 || ry <= 0) return;
    for (int y = cy - ry; y <= cy + ry; ++y) {
        const float t = 1.0f - (float)((y - cy) * (y - cy)) / (float)(ry * ry);
        if (t < 0.0f) continue;
        const int dx = (int)(rx * std::sqrt(t));
        for (int x = cx - dx; x <= cx + dx; ++x) px(fb, w, h, x, y, c);
    }
}

// Thick polyline arc of an ellipse between angles a0..a1 (rad).
void arc(std::span<uint16_t> fb, int w, int h, int cx, int cy, int rx, int ry,
         float a0, float a1, int thick, uint16_t c) {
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
        if (e2 >= dy) { err += dy; x0 += sx; }
        if (e2 <= dx) { err += dx; y0 += sy; }
    }
}

void rect_outline(std::span<uint16_t> fb, int w, int h, int x, int y, int rw, int rh, uint16_t c) {
    line(fb, w, h, x, y, x + rw, y, 1, c);
    line(fb, w, h, x + rw, y, x + rw, y + rh, 1, c);
    line(fb, w, h, x + rw, y + rh, x, y + rh, 1, c);
    line(fb, w, h, x, y + rh, x, y, 1, c);
}

}  // namespace

void render_face(std::span<uint16_t> fb, int w, int h, const FaceParams& p) {
    if (w <= 0 || h <= 0 || fb.size() < (size_t)w * (size_t)h) return;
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
            for (int ex : {ex_l, ex_r}) arc(fb, w, h, ex, ey, rx, ry, 3.14159f, 6.28318f, 4, p.fg);
            ellipse(fb, w, h, lx, mouth_y, 26, 16, p.fg);
            ellipse(fb, w, h, w * 16 / 100, h * 60 / 100, 22, 12, p.blush);
            ellipse(fb, w, h, w * 84 / 100, h * 60 / 100, 22, 12, p.blush);
            break;
        case Expr::Sleep:
            for (int ex : {ex_l, ex_r}) ellipse(fb, w, h, ex, ey, rx, 3, p.fg);
            ellipse(fb, w, h, lx, mouth_y, 8, 10, p.fg);
            break;
        case Expr::LowBatt:
            ellipse(fb, w, h, ex_l, ey, rx, ry, p.fg);
            ellipse(fb, w, h, ex_r, ey, rx, ry, p.fg);
            arc(fb, w, h, lx, mouth_y - 6, 20, 12, 0.3f, 2.8f, 3, p.fg);
            rect_outline(fb, w, h, w - 70, 14, 46, 20, p.fg);
            for (int y = 18; y < 31; ++y)
                for (int x = w - 66; x < w - 66 + 8; ++x) px(fb, w, h, x, y, p.accent);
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

}  // namespace bny
