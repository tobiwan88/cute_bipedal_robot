#include "bny_cmd.hpp"
#include "bny_config.hpp"
#include "bny_face.hpp"
#include "bny_face_assets_gen.hpp"
#include "bny_policy_iface.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdio>

using namespace bny;

static void quantize_row(const float* w, size_t out_dim, size_t in_dim, int8_t* qi, float* scale) {
    for (size_t r = 0; r < out_dim; ++r) {
        float amax = 0.0f;
        for (size_t c = 0; c < in_dim; ++c)
            amax = std::max(amax, std::fabs(w[r * in_dim + c]));
        const float s = (amax > 1e-8f) ? (amax / 127.0f) : 1.0f;
        scale[r] = s;
        for (size_t c = 0; c < in_dim; ++c) {
            long q = std::lround(w[r * in_dim + c] / s);
            q = std::max(-127L, std::min(127L, q));
            qi[r * in_dim + c] = (int8_t)q;
        }
    }
}

static uint16_t pix(const std::array<uint16_t, kFaceW * kFaceH>& fb, int x, int y) {
    return fb[(size_t)y * kFaceW + (size_t)x];
}

int main() {
    // 1. Generated/hand config matches the C core and bunny.json spot values.
    for (int i = 0; i < cfg::kActionCount; ++i)
        assert(cfg::kActionScale[i] == BNY_ACTION_SCALE[i]);
    assert(cfg::kImuHz == 1000 && cfg::kServoBusHz == 250 && cfg::kPolicyHz == 50);
    assert(cfg::kCommandWatchdogTimeoutMilliseconds == 200u);
    assert(std::fabs(cfg::kJointLimitRad[3][1] - 110.0f * cfg::deg) < 1e-6f); // knee max
    assert(std::fabs(cfg::kJointLimitRad[0][0] + 20.0f * cfg::deg) < 1e-6f);  // hip_yaw toe-in
    assert(std::fabs(cfg::kNeutralDeg[1] - 30.0f * cfg::deg) < 1e-6f);        // knee neutral

    // 2. Policy iface wiring == direct C step (small synthetic net 45 -> 32 -> 10).
    static float w0[32 * 45], b0[32], w1[10 * 32], b1[10];
    static int8_t q0[32 * 45], q1[10 * 32];
    static float s0[32], s1[10];
    uint32_t rng = 42;
    auto rnd = [&]() {
        rng = rng * 1664525u + 1013904223u;
        return (float)(rng >> 8) / 16777216.0f * 2.0f - 1.0f;
    };
    for (auto& v : w0)
        v = 0.08f * rnd();
    for (auto& v : w1)
        v = 0.12f * rnd();
    quantize_row(w0, 32, 45, q0, s0);
    quantize_row(w1, 10, 32, q1, s1);
    bny_policy_i8_t net{};
    net.num_layers = 2;
    net.obs_dim = 45;
    net.act_dim = 10;
    net.in_scale = nullptr;
    net.layers[0] = {45, 32, q0, s0, b0, 0};
    net.layers[1] = {32, 10, q1, s1, b1, 0};

    float obs[cfg::kBaseObservationCount] = {};
    std::fill(std::begin(obs), std::end(obs), 0.05f);
    float q0t[cfg::kActionCount] = {0,
                                    0,
                                    cfg::kNeutralDeg[0],
                                    cfg::kNeutralDeg[1],
                                    cfg::kNeutralDeg[2],
                                    0,
                                    0,
                                    cfg::kNeutralDeg[0],
                                    cfg::kNeutralDeg[1],
                                    cfg::kNeutralDeg[2]};
    I8Ctx ctx;
    Policy pol;
    assert(make_i8_policy(pol, ctx, &net, 1, obs));
    float via_iface[cfg::kActionCount];
    assert(pol.step(obs, q0t, via_iface));
    bny_ctrl_state_t ref{};
    bny_ctrl_init(&ref, 1, obs);
    float via_c[cfg::kActionCount];
    assert(bny_policy_step_i8(&net, &ref, obs, q0t, via_c));
    for (int i = 0; i < cfg::kActionCount; ++i)
        assert(via_iface[i] == via_c[i]);

    // 2b. PIE iface wiring == direct C pie step (R3; host portable dot), parity vs i8 printed.
    {
        PieCtx pctx;
        Policy ppol;
        assert(make_i8_pie_policy(ppol, pctx, &net, 1, obs));
        float via_pie_iface[cfg::kActionCount];
        assert(ppol.step(obs, q0t, via_pie_iface));
        bny_policy_pie_ctx_t raw{};
        bny_ctrl_state_t pref{};
        bny_ctrl_init(&pref, 1, obs);
        float via_pie_c[cfg::kActionCount];
        assert(bny_policy_step_pie(&net, &raw, &pref, obs, q0t, via_pie_c));
        float pai_i8 = 0.0f;
        for (int i = 0; i < cfg::kActionCount; ++i) {
            assert(via_pie_iface[i] == via_pie_c[i]);
            pai_i8 = std::max(pai_i8, std::fabs(via_pie_iface[i] - via_c[i]));
        }
        std::printf("pie-iface: max|q_pie-q_i8|=%.5f rad (scratch %u B)\n", (double)pai_i8, ppol.scratch_bytes);
        assert(ppol.scratch_bytes == sizeof(PieCtx));
    }

    // 3. CmdState watchdog/estop with fake clock.
    CmdState cs;
    assert(cs.expired(Milliseconds{0})); // never set -> expired
    Cmd walk{MillimetresPerSecond{200},
             MillimetresPerSecond{-50},
             MilliradiansPerSecond{300},
             Mode::Walk,
             {Degrees{10}, Degrees{-10}},
             Milliseconds{1000}};
    cs.set(walk);
    Cmd e = cs.effective(Milliseconds{1150});
    assert(e.forward_speed == MillimetresPerSecond{200} && e.lateral_speed == MillimetresPerSecond{-50} &&
           e.yaw_rate == MilliradiansPerSecond{300} && e.mode == Mode::Walk);
    e = cs.effective(Milliseconds{1201}); // 201 ms > 200 ms watchdog
    assert(e.forward_speed.is_zero() && e.lateral_speed.is_zero() && e.yaw_rate.is_zero() && e.mode == Mode::Walk);
    Cmd stop = walk;
    stop.mode = Mode::Estop;
    stop.received_at = Milliseconds{2000};
    cs.set(stop);
    e = cs.effective(Milliseconds{2050});
    assert(e.forward_speed.is_zero() && e.mode == Mode::Estop);
    float o45[cfg::kBaseObservationCount] = {};
    assert(cs.fill_velocity_command(Milliseconds{2100}, o45) == Mode::Estop);
    assert(o45[cfg::kObservationVelocityCommandIndex] == 0.0f);
    Cmd sq = walk;
    sq.mode = Mode::Squat;
    sq.received_at = Milliseconds{3000};
    cs.set(sq);
    assert(cs.fill_velocity_command(Milliseconds{3050}, o45) == Mode::Squat);
    assert(std::fabs(o45[cfg::kObservationVelocityCommandIndex] - 0.2f) < 1e-6f);
    assert(o45[cfg::kObservationCommandHeightOffsetIndex] == cfg::kSquatHeightOffset);

    // 4. Face renderer pixel checks + PPM dump for visual review.
    // All expressions compose generated parts (head + eyes/nose/mouth/blush);
    // blink swaps only the eyes, look shifts eyes most. Error/LowBatt add
    // procedural marks (red X eyes / battery icon) on the head.
    const FaceParams fp;
    std::array<uint16_t, kFaceW * kFaceH> fb{};
    const int hox = (kFaceW - kHeadW) / 2, hoy = (kFaceH - kHeadH) / 2;
    const int head_top_x = hox + kHeadW / 2, head_top_y = hoy + 4;
    const int eye_cx = hox + kPartEyeOpenLX + kPartEyeOpenLW / 2, eye_cy = hoy + kPartEyeOpenLY + kPartEyeOpenLH / 2;
    const int nose_cx = hox + kPartNoseX + kPartNoseW / 2, nose_cy = hoy + kPartNoseY + kPartNoseH / 2;
    render_face(fb, kFaceW, kFaceH, fp);
    assert(pix(fb, 2, 2) == fp.bg); // outside the head
    assert(pix(fb, head_top_x, head_top_y) == kHead[(size_t)4 * (size_t)kHeadW + (size_t)(kHeadW / 2)]);
    assert(pix(fb, eye_cx, eye_cy) != pix(fb, head_top_x, head_top_y)); // iris, not bare head
    const auto idle_fb = fb;
    const uint16_t idle_eye = pix(fb, eye_cx, eye_cy), idle_nose = pix(fb, nose_cx, nose_cy);
    FaceParams happy = fp;
    happy.expr = Expr::Happy;
    render_face(fb, kFaceW, kFaceH, happy);
    assert(fb != idle_fb);
    assert(pix(fb, head_top_x, head_top_y) == pix(idle_fb, head_top_x, head_top_y)); // same head
    FaceParams focus = fp;
    focus.expr = Expr::Focus;
    render_face(fb, kFaceW, kFaceH, focus);
    assert(fb != idle_fb);
    assert(pix(fb, nose_cx, nose_cy) == idle_nose); // only eyes differ
    FaceParams err = fp;
    err.expr = Expr::Error;
    render_face(fb, kFaceW, kFaceH, err);
    assert(pix(fb, eye_cx, eye_cy) == err.accent); // red X centered on the open-eye spot
    assert(pix(fb, head_top_x, head_top_y) == pix(idle_fb, head_top_x, head_top_y)); // still the same head
    FaceParams low = fp;
    low.expr = Expr::LowBatt;
    render_face(fb, kFaceW, kFaceH, low);
    assert(pix(fb, kFaceW - 62, 24) == low.accent);
    FaceParams blink = fp;
    blink.blink = 100;
    render_face(fb, kFaceW, kFaceH, blink);
    assert(fb != idle_fb); // blink swaps in the closed eyes...
    assert(pix(fb, eye_cx, eye_cy) != idle_eye);
    assert(pix(fb, nose_cx, nose_cy) == idle_nose); // ...and nothing else
    assert(pix(fb, head_top_x, head_top_y) == pix(idle_fb, head_top_x, head_top_y));
    FaceParams look = fp;
    look.look_x = 1; // eyes +3 px, features +1 px, head stays
    render_face(fb, kFaceW, kFaceH, look);
    assert(fb != idle_fb);
    assert(pix(fb, eye_cx + 3, eye_cy) == idle_eye);
    assert(pix(fb, head_top_x, head_top_y) == pix(idle_fb, head_top_x, head_top_y));
    { // sprite storage copy (flash -> caller buffer) must not change a pixel
        static uint8_t blob[200 * 1024];
        assert(face_sprite_storage_bytes() <= sizeof(blob));
        assert(face_sprites_to_ram(std::span<std::byte>(reinterpret_cast<std::byte*>(blob), sizeof(blob))));
        render_face(fb, kFaceW, kFaceH, fp);
        assert(fb == idle_fb);
    }

    // 3x2 sheet (Idle, Happy, Sleep / Focus, Error, LowBatt) as P6 PPM.
    const Expr sheet[6] = {Expr::Idle, Expr::Happy, Expr::Sleep, Expr::Focus, Expr::Error, Expr::LowBatt};
    static std::array<uint16_t, kFaceW * kFaceH> frames[6];
    for (int i = 0; i < 6; ++i) {
        FaceParams p = fp;
        p.expr = sheet[i];
        render_face(frames[i], kFaceW, kFaceH, p);
    }
    FILE* f = std::fopen("build/faces.ppm", "wb");
    assert(f);
    std::fprintf(f, "P6\n%d %d\n255\n", kFaceW * 3, kFaceH * 2);
    for (int row = 0; row < 2; ++row)
        for (int y = 0; y < kFaceH; ++y)
            for (int col = 0; col < 3; ++col)
                for (int x = 0; x < kFaceW; ++x) {
                    const uint16_t v = frames[row * 3 + col][(size_t)y * kFaceW + (size_t)x];
                    const uint8_t rgb[3] = {
                        (uint8_t)((v >> 11) << 3), (uint8_t)(((v >> 5) & 0x3F) << 2), (uint8_t)((v & 0x1F) << 3)};
                    std::fwrite(rgb, 1, 3, f);
                }
    std::fclose(f);

    std::printf("test_app: all passed\n");
    return 0;
}
