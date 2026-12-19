// Host benchmark rows (this machine; target numbers come from the S31 gate O37).
// Policy nets use the production shape 135-128-128-64-10 with synthetic weights:
// dense-MAC latency is value-independent, quality numbers need the trained export.
#include "bny_config.hpp"
#include "bny_estimator.hpp"
#include "bny_face.hpp"
#include "bny_link.h"
#include "bny_obs.hpp"
#include "bny_policy_iface.hpp"
#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>

using namespace bny;
using clk = std::chrono::steady_clock;

static double us_per(clk::time_point a, clk::time_point b, int n) {
    return (double)std::chrono::duration_cast<std::chrono::nanoseconds>(b - a).count() / 1000.0 / n;
}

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

int main() {
    static float w0[128 * 135], b0[128], w1[128 * 128], b1[128], w2[64 * 128], b2[64], w3[10 * 64], b3[10];
    static int8_t q0[128 * 135], q1[128 * 128], q2[64 * 128], q3[10 * 64];
    static float s0[128], s1[128], s2[64], s3[10];
    uint32_t rng = 42;
    auto rnd = [&]() {
        rng = rng * 1664525u + 1013904223u;
        return (float)(rng >> 8) / 16777216.0f * 2.0f - 1.0f;
    };
    for (auto& v : w0)
        v = 0.08f * rnd();
    for (auto& v : w1)
        v = 0.08f * rnd();
    for (auto& v : w2)
        v = 0.10f * rnd();
    for (auto& v : w3)
        v = 0.12f * rnd();
    quantize_row(w0, 128, 135, q0, s0);
    quantize_row(w1, 128, 128, q1, s1);
    quantize_row(w2, 64, 128, q2, s2);
    quantize_row(w3, 10, 64, q3, s3);
    bny_policy_f32_t pf{};
    pf.num_layers = 4;
    pf.obs_dim = 135;
    pf.act_dim = 10;
    pf.layers[0] = {135, 128, w0, b0};
    pf.layers[1] = {128, 128, w1, b1};
    pf.layers[2] = {128, 64, w2, b2};
    pf.layers[3] = {64, 10, w3, b3};
    bny_policy_i8_t pi{};
    pi.num_layers = 4;
    pi.obs_dim = 135;
    pi.act_dim = 10;
    pi.in_scale = nullptr;
    pi.layers[0] = {135, 128, q0, s0, b0, 0};
    pi.layers[1] = {128, 128, q1, s1, b1, 0};
    pi.layers[2] = {128, 64, q2, s2, b2, 0};
    pi.layers[3] = {64, 10, q3, s3, b3, 0};

    const size_t wbytes = sizeof(q0) + sizeof(q1) + sizeof(q2) + sizeof(q3) + sizeof(s0) + sizeof(s1) + sizeof(s2) +
                          sizeof(s3) + sizeof(b0) + sizeof(b1) + sizeof(b2) + sizeof(b3);
    std::printf("bench (host): i8 weights+scales+bias = %zu B (doc claim 44.6 KB)\n", wbytes);

    float obs[cfg::kBaseObservationCount];
    for (float& v : obs)
        v = 0.05f * rnd();
    float in135[135], out10[10];
    for (float& v : in135)
        v = rnd();
    float q0t[cfg::kActionCount] = {};
    I8Ctx ctx;
    Policy pol;
    if (!make_i8_policy(pol, ctx, &pi, 3, obs)) return 1;
    volatile float sink = 0.0f;

    constexpr int N = 3000;
    auto t0 = clk::now();
    for (int i = 0; i < N; ++i)
        sink += pol.step(obs, q0t, out10) ? out10[0] : 0.0f;
    const double i8_us = us_per(t0, clk::now(), N);

    t0 = clk::now();
    for (int i = 0; i < N; ++i)
        sink += bny_policy_eval_f32(&pf, in135, out10) ? out10[0] : 0.0f;
    const double f32_us = us_per(t0, clk::now(), N);

    t0 = clk::now();
    for (int i = 0; i < N; ++i)
        (void)bny_obs_stack_push(&ctx.ctrl.stack, obs);
    const double push_us = us_per(t0, clk::now(), N);

    std::array<uint16_t, kFaceW * kFaceH> fb{};
    const FaceParams fp;
    constexpr int NF = 300;
    t0 = clk::now();
    for (int i = 0; i < NF; ++i) {
        render_face(fb, kFaceW, kFaceH, fp);
        sink += (float)fb[100];
    }
    const double face_us = us_per(t0, clk::now(), NF);

    uint8_t payload[16] = {}, frame[BNY_LINK_MAX_FRAME];
    volatile size_t fsz = 0;
    constexpr int NC = 20000;
    t0 = clk::now();
    for (int i = 0; i < NC; ++i)
        fsz += bny_link_encode(BNY_PKT_CMD, (uint8_t)i, payload, sizeof(payload), frame);
    const double cobs_us = us_per(t0, clk::now(), NC);

    Estimator est;
    const Acceleration acc_b{std::array<float, 3>{0.1f, -0.2f, 9.8f}};
    const AngularVelocity gyro_b{std::array<float, 3>{0.3f, -0.1f, 0.05f}};
    est_init(est, acc_b);
    t0 = clk::now();
    for (int i = 0; i < NC; ++i) {
        est_update(est, acc_b, gyro_b, Seconds{0.001f});
        sink += est.gravity_direction[2];
    }
    const double est_us = us_per(t0, clk::now(), NC);

    ObsInputs oin;
    oin.gravity_direction[0] = 0.01f;
    oin.gravity_direction[1] = 0.0f;
    oin.gravity_direction[2] = -1.0f;
    oin.angular_velocity[1] = 0.05f;
    oin.velocity_command[0] = 0.2f;
    for (int i = 0; i < cfg::kActionCount; ++i) {
        oin.joint_position[i] = Radians{0.01f * (float)i};
        oin.joint_velocity[i] = RadiansPerSecond{0.1f * (float)i};
        oin.last_action[i] = 0.05f * (float)i;
    }
    oin.gait_phase = Radians{0.7f};
    oin.command_height_offset = Metres{-0.035f};
    float obs45[cfg::kBaseObservationCount];
    t0 = clk::now();
    for (int i = 0; i < NC; ++i) {
        assemble_obs(oin, obs45);
        sink += obs45[0];
    }
    const double asm_us = us_per(t0, clk::now(), NC);

    Policy stub;
    int stub_ctx = 0;
    (void)make_tflm_stub_policy(stub, &stub_ctx);

    std::printf("policy step i8 (iface, hist=3) : %8.2f us  (50 Hz period 20000 us)\n", i8_us);
    std::printf("policy eval f32 (reference)     : %8.2f us\n", f32_us);
    std::printf("obs stack push (45 floats)      : %8.2f us\n", push_us);
    std::printf("face render 320x240 RGB565      : %8.2f us  (%zu B frame)\n", face_us, fb.size() * 2);
    std::printf("cobs encode 16 B payload        : %8.2f us\n", cobs_us);
    std::printf("estimator update (1 kHz step)   : %8.2f us\n", est_us);
    std::printf("assemble obs (45 floats)        : %8.2f us\n", asm_us);
    std::printf("tflm backend                    : stub step returns false=%d — target bench pending O37\n",
                !stub.step(obs, q0t, out10) ? 1 : 0);
    std::printf("bench: done (sink=%g frame=%zu)\n", (double)sink, (size_t)fsz);
    return 0;
}
