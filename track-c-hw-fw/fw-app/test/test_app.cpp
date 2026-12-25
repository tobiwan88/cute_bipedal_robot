#include "bny_command.hpp"
#include "bny_config.hpp"
#include "bny_face.hpp"
#include "bny_face_assets_gen.hpp"
#include "bny_mailbox.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <thread>

using namespace bny;

static std::uint16_t pix(const std::array<std::uint16_t, kFaceW * kFaceH>& fb, int x, int y) {
    return fb[static_cast<std::size_t>(y) * kFaceW + static_cast<std::size_t>(x)];
}

consteval bool valid_wire_modes() {
    constexpr std::array modes{Mode::Stand, Mode::Walk, Mode::Sit, Mode::Estop, Mode::Squat, Mode::Bounce};
    for (unsigned wire = 0; wire <= UINT8_MAX; ++wire) {
        const auto expected = wire < modes.size() ? modes[wire] : Mode::Estop;
        if (mode_from_wire(static_cast<std::uint8_t>(wire)) != expected) return false;
        if (mode_to_wire(mode_from_wire(static_cast<std::uint8_t>(wire))) != static_cast<std::uint8_t>(expected))
            return false;
    }
    return true;
}
static_assert(valid_wire_modes());

consteval bool wire_command_is_bounded() {
    const bny_cmd_t wire{
        .vx_mm_s = 200, .vy_mm_s = -50, .yaw_mrad_s = 30, .mode = BNY_MODE_WALK, .ear_deg = {127, -128}};
    const Command cmd = command_from_wire(wire, Milliseconds{7});
    return cmd.forward_speed == MillimetresPerSecond{200} && cmd.mode == Mode::Walk &&
           cmd.ear_angles[0] == Degrees{kEarLimitDegrees} && cmd.ear_angles[1] == Degrees{-kEarLimitDegrees} &&
           cmd.received_at == Milliseconds{7};
}
static_assert(wire_command_is_bounded());

int main() {
    // 1. Generated config matches bunny.json spot values.
    assert(cfg::kImuHz == 1000 && cfg::kPolicyHz == 50);
    assert(cfg::kCommandWatchdogTimeoutMilliseconds == 200u);
    assert(std::fabs(cfg::kJointLimitRad[3][1] - 110.0f * cfg::deg) < 1e-6f); // left knee max
    assert(std::fabs(cfg::kJointLimitRad[0][0] + 20.0f * cfg::deg) < 1e-6f);  // left hip_yaw toe-in
    assert(std::fabs(cfg::kJointLimitRad[5][0] + 35.0f * cfg::deg) < 1e-6f);  // right hip_yaw mirrors toe-out
    assert(std::fabs(cfg::kJointLimitRad[5][1] - 20.0f * cfg::deg) < 1e-6f);
    assert(std::fabs(cfg::kNeutralPose[8].value - 30.0f * cfg::deg) < 1e-6f); // right knee
    assert(cfg::kActionMap.scale[3] == 1.12f && cfg::kActionMap.scale[8] == 1.12f &&
           cfg::kActionMap.filter_new == 0.75f);

    // 2. Mailbox: versions count publishes; a reader never sees a torn value while the writer runs.
    {
        Mailbox<std::array<int, 4>> box;
        assert(box.load_snapshot().version == 0);
        box.publish({1, 1, 1, 1});
        assert(box.load_snapshot().version == 1 && box.load()[3] == 1);
        std::atomic<bool> stop{false};
        std::thread writer([&] {
            for (int i = 2; !stop; ++i)
                box.publish({i, i, i, i});
        });
        for (int i = 0; i < 100000; ++i) {
            const auto v = box.load();
            assert(v[0] == v[1] && v[1] == v[2] && v[2] == v[3]);
        }
        stop = true;
        writer.join();
    }

    // 3. CommandState watchdog/estop with fake clock.
    CommandState cs;
    assert(!cs.snapshot(Milliseconds{0}).fresh); // never set -> expired
    Command walk{MillimetresPerSecond{200},
                 MillimetresPerSecond{-50},
                 MilliradiansPerSecond{300},
                 Mode::Walk,
                 {Degrees{10}, Degrees{-10}},
                 Milliseconds{1000}};
    cs.set(walk);
    const Milliseconds before_publish{999};
    const auto fresh = cs.snapshot_with_clock([&] { return Milliseconds{before_publish.value + 1}; });
    assert(fresh.checked_at == walk.received_at && fresh.fresh && fresh.effective == walk);
    Command e = cs.snapshot(Milliseconds{1150}).effective;
    assert(e.forward_speed == MillimetresPerSecond{200} && e.lateral_speed == MillimetresPerSecond{-50} &&
           e.yaw_rate == MilliradiansPerSecond{300} && e.mode == Mode::Walk);
    e = cs.snapshot(Milliseconds{1201}).effective; // 201 ms > 200 ms watchdog
    assert(e.forward_speed.is_zero() && e.lateral_speed.is_zero() && e.yaw_rate.is_zero() && e.mode == Mode::Walk);
    Command stop = walk;
    stop.mode = Mode::Estop;
    stop.received_at = Milliseconds{2000};
    cs.set(stop);
    e = cs.snapshot(Milliseconds{2050}).effective;
    assert(e.forward_speed.is_zero() && e.mode == Mode::Estop);

    // 4. Face renderer pixel checks + PPM dump for visual review.
    // Eyes and mouth on the shell cream; blink swaps only the eyes, look shifts them most.
    // Error/LowBatt add procedural marks (red X eyes / battery icon).
    const FaceParams fp;
    std::array<std::uint16_t, kFaceW * kFaceH> fb{};
    constexpr int kHidden = 9; // px the shell opening may cover at each edge
    const auto edge_is_plain = [&] {
        for (int y = 0; y < kFaceH; ++y)
            for (int x = 0; x < kFaceW; ++x)
                if ((x < kHidden || x >= kFaceW - kHidden || y < kHidden || y >= kFaceH - kHidden) &&
                    pix(fb, x, y) != fp.bg)
                    return false;
        return true;
    };
    // An overflowing blend shows up as a green or blue speck; the art is only brown, pink, white and grey.
    const auto no_colour_specks = [&] {
        return std::all_of(fb.begin(), fb.end(), [](std::uint16_t v) {
            const int r = (v >> 11) * 8, g = ((v >> 5) & 0x3F) * 4, b = (v & 0x1F) * 8;
            return g <= r + 24 && b <= r + 24;
        });
    };
    const int eye_cx = kPartEyeOpenLX + kPartEyeOpenLW / 2, eye_cy = kPartEyeOpenLY + kPartEyeOpenLH / 2;
    const auto mouth = [&] {
        std::uint32_t sum = 0;
        for (int y = kPartMouthWY; y < kPartMouthWY + kPartMouthWH; ++y)
            for (int x = kPartMouthWX; x < kPartMouthWX + kPartMouthWW; ++x)
                sum = sum * 31 + pix(fb, x, y);
        return sum;
    };
    render_face(fb, fp);
    assert(fp.bg == 0xF79C && edge_is_plain() && no_colour_specks());
    assert(pix(fb, eye_cx, eye_cy) != fp.bg);
    const auto idle_fb = fb;
    const std::uint16_t idle_eye = pix(fb, eye_cx, eye_cy);
    const std::uint32_t idle_mouth = mouth();
    FaceParams happy = fp;
    happy.expr = Expression::Happy;
    render_face(fb, happy);
    assert(fb != idle_fb);
    FaceParams focus = fp;
    focus.expr = Expression::Focus;
    render_face(fb, focus);
    assert(fb != idle_fb);
    assert(mouth() == idle_mouth); // only eyes differ
    FaceParams err = fp;
    err.expr = Expression::Error;
    render_face(fb, err);
    assert(pix(fb, eye_cx, eye_cy) == err.accent); // red X centered on the open-eye spot
    FaceParams low = fp;
    low.expr = Expression::LowBatt;
    render_face(fb, low);
    assert(pix(fb, kFaceW - 62, 24) == low.accent);
    FaceParams blink = fp;
    blink.blink = 100;
    render_face(fb, blink);
    assert(fb != idle_fb); // blink swaps in the closed eyes...
    assert(pix(fb, eye_cx, eye_cy) != idle_eye);
    assert(mouth() == idle_mouth); // ...and nothing else
    FaceParams look = fp;
    look.look_x = 1; // eyes +3 px, mouth +1 px
    render_face(fb, look);
    assert(fb != idle_fb);
    assert(pix(fb, eye_cx + 3, eye_cy) == idle_eye);
    { // sprite storage copy (flash -> caller buffer) must not change a pixel
        static std::uint8_t blob[200 * 1024];
        assert(face_sprite_storage_bytes() <= sizeof(blob));
        assert(face_sprites_to_ram(std::span<std::byte>(reinterpret_cast<std::byte*>(blob), sizeof(blob))));
        render_face(fb, fp);
        assert(fb == idle_fb);
    }

    // 3x2 sheet (Idle, Happy, Sleep / Focus, Error, LowBatt) as P6 PPM.
    const Expression sheet[6] = {Expression::Idle,
                                 Expression::Happy,
                                 Expression::Sleep,
                                 Expression::Focus,
                                 Expression::Error,
                                 Expression::LowBatt};
    static std::array<std::uint16_t, kFaceW * kFaceH> frames[6];
    for (int i = 0; i < 6; ++i) {
        FaceParams p = fp;
        p.expr = sheet[i];
        render_face(frames[i], p);
        fb = frames[i];
        assert(edge_is_plain() && no_colour_specks());
    }
    FILE* f = std::fopen("build/faces.ppm", "wb");
    assert(f);
    std::fprintf(f, "P6\n%d %d\n255\n", kFaceW * 3, kFaceH * 2);
    for (int row = 0; row < 2; ++row)
        for (int y = 0; y < kFaceH; ++y)
            for (int col = 0; col < 3; ++col)
                for (int x = 0; x < kFaceW; ++x) {
                    const std::uint16_t v =
                        frames[row * 3 + col][static_cast<std::size_t>(y) * kFaceW + static_cast<std::size_t>(x)];
                    const int r = v >> 11, g = (v >> 5) & 0x3F, b = v & 0x1F;
                    const std::uint8_t rgb[3] = {static_cast<std::uint8_t>(r * 255 / 31),
                                                 static_cast<std::uint8_t>(g * 255 / 63),
                                                 static_cast<std::uint8_t>(b * 255 / 31)};
                    std::fwrite(rgb, 1, 3, f);
                }
    std::fclose(f);

    std::printf("test_app: all passed\n");
    return 0;
}
