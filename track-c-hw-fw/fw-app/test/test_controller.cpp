// Integration test: CommandState (real watchdog) -> Controller (gait, observation, INT8 policy, joint limits).
// Expected gait frequencies come from track-b-sim/walk_gen.py (walk_schedule / run_schedule) at the same speeds.
#include "bny_command.hpp"
#include "bny_config.hpp"
#include "bny_controller.hpp"
#include "bny_observation.hpp"
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <type_traits>

using namespace bny;

namespace {

template <typename T>
concept Subtractable = requires(T a) { a - a; };
static_assert(Subtractable<Radians> && !Subtractable<I2cAddress>);
static_assert(metres_per_second(MillimetresPerSecond{250}) == MetresPerSecond{0.25f});
static_assert(radians_per_second(MilliradiansPerSecond{-500}) == RadiansPerSecond{-0.5f});
static_assert(std::is_constructible_v<VelocityCommand, MetresPerSecond, MetresPerSecond, RadiansPerSecond>);
static_assert(!std::is_constructible_v<VelocityCommand, MetresPerSecond, MetresPerSecond, MetresPerSecond>);
constexpr Seconds kDt{1.0f / cfg::kPolicyHz};
constexpr float kTwoPi = 6.28318530718f;

// Synthetic INT8 nets (production shape is cfg::kStackedObservationCount -> ... -> 10; weights here only need to be deterministic).
struct TestNet {
    static constexpr int kHidden = 32;
    std::array<std::int8_t, kHidden * cfg::kStackedObservationCount> w0{};
    std::array<std::int8_t, 10 * kHidden> w1{};
    std::array<float, kHidden> scale0{}, bias0{};
    std::array<float, 10> scale1{}, bias1{};
    PolicyNetwork net{};

    TestNet(float weight_gain, const std::array<float, 10>& output_bias) {
        std::uint32_t rng = 7;
        for (auto& w : w0) {
            rng = rng * 1664525u + 1013904223u;
            w = static_cast<std::int8_t>(static_cast<int>(weight_gain * (static_cast<float>(rng >> 24) - 127.0f)));
        }
        for (auto& w : w1) {
            rng = rng * 1664525u + 1013904223u;
            w = static_cast<std::int8_t>(static_cast<int>(weight_gain * (static_cast<float>(rng >> 24) - 127.0f)));
        }
        scale0.fill(0.01f);
        scale1.fill(0.01f);
        bias1 = output_bias;
        net.num_layers = 2;
        net.obs_dim = cfg::kStackedObservationCount;
        net.act_dim = 10;
        net.layers[0] = {cfg::kStackedObservationCount, kHidden, w0.data(), scale0.data(), bias0.data(), 0};
        net.layers[1] = {kHidden, 10, w1.data(), scale1.data(), bias1.data(), 0};
    }
};

struct Rig {
    CommandState cmd;
    std::uint32_t now_ms = 10'000;
    EstimateSnapshot estimate{.gravity_direction = GravityDirection{{0.0f, 0.0f, -1.0f}}, .initialized = true};

    void send(Mode mode, std::int16_t vx_mm_s, std::int16_t vy_mm_s, std::int16_t yaw_mrad_s) {
        cmd.set(Command{MillimetresPerSecond{vx_mm_s},
                        MillimetresPerSecond{vy_mm_s},
                        MilliradiansPerSecond{yaw_mrad_s},
                        mode,
                        {},
                        Milliseconds{now_ms}});
    }
    // One 50 Hz tick; the command is re-sent each tick unless `refresh` is false (silent client).
    ControlResult step(Controller& controller, bool refresh = true) {
        now_ms += 20;
        if (refresh) {
            const Command last = cmd.effective(Milliseconds{now_ms});
            cmd.set(
                Command{last.forward_speed, last.lateral_speed, last.yaw_rate, last.mode, {}, Milliseconds{now_ms}});
        }
        estimate.sampled_at = Milliseconds{now_ms};
        return controller.tick(estimate, cmd.snapshot(Milliseconds{now_ms}), kDt);
    }
};

void assert_within_limits(const ControlResult& result) {
    for (std::size_t i = 0; i < result.q_target.size(); ++i) {
        assert(result.q_target[i].value >= cfg::kJointLimitRad[i][0]);
        assert(result.q_target[i].value <= cfg::kJointLimitRad[i][1]);
    }
}

bool near(float a, float b, float eps = 1e-4f) {
    return std::fabs(a - b) <= eps;
}

float gait_sin(const Controller& c) {
    return c.observation()[39];
}
float gait_cos(const Controller& c) {
    return c.observation()[40];
}

// Runs 100 ticks of Walk at the given velocity; returns the last result.
ControlResult
walk_for_two_seconds(Rig& rig, Controller& controller, std::int16_t vx_mm_s, std::int16_t vy_mm_s, float expect_hz) {
    rig.send(Mode::Stand, 0, 0, 0); // standing resets the phase, so every walk starts at 0
    assert(rig.step(controller).gait_phase.value == 0.0f);
    rig.send(Mode::Walk, vx_mm_s, vy_mm_s, 0);
    float expected_phase = 0.0f; // the observation sees the phase before this tick's advance, as in the sim
    ControlResult result;
    for (int i = 0; i < 100; ++i) {
        result = rig.step(controller);
        assert(near(result.gait_frequency_hz, expect_hz, 1e-4f));
        assert(near(std::sin(result.gait_phase.value), std::sin(expected_phase), 2e-3f)); // robust at the wrap
        assert(near(std::cos(result.gait_phase.value), std::cos(expected_phase), 2e-3f));
        assert(result.gait_phase.value >= 0.0f && result.gait_phase.value < kTwoPi);
        assert(near(gait_sin(controller), std::sin(result.gait_phase.value)));
        assert(near(gait_cos(controller), std::cos(result.gait_phase.value)));
        assert(result.policy_ran);
        assert_within_limits(result);
        expected_phase = std::fmod(expected_phase + kTwoPi * expect_hz * kDt.value, kTwoPi);
    }
    return result;
}

void test_motion_gate() {
    TestNet model(0.05f, {});
    model.bias1[0] = 0.8f;
    Controller controller(&model.net, cfg::kNeutralPose);
    Rig rig;
    const auto now = Milliseconds{rig.now_ms};
    rig.estimate.sampled_at = now;
    const auto tick = [&](const JointFeedback* feedback = nullptr) {
        return controller.tick(rig.estimate, rig.cmd.snapshot(now), kDt, feedback);
    };
    const auto blocked = [&](MotionBlock reason) {
        const auto result = tick();
        assert(!result.policy_ran && result.blocked_by == reason && result.q_target == cfg::kNeutralPose);
        assert(std::ranges::all_of(controller.stacked_observation(), [](float v) { return v == 0; }));
    };
    blocked(MotionBlock::Command);
    rig.send(Mode::Walk, 200, 0, 0);
    const auto walk = rig.cmd.snapshot(now);
    assert(rig.cmd.snapshot(Milliseconds{now.value + cfg::kCommandWatchdogTimeoutMilliseconds}).fresh);
    assert(!rig.cmd.snapshot(Milliseconds{now.value + cfg::kCommandWatchdogTimeoutMilliseconds + 1}).fresh);
    const Milliseconds later{now.value + (std::uint64_t{1} << 32)};
    assert(!rig.cmd.snapshot(later).fresh);
    auto new_command = walk;
    new_command.checked_at = later;
    new_command.effective.received_at = later;
    assert(controller.tick(rig.estimate, new_command, kDt).blocked_by == MotionBlock::Estimate);
    const auto first = tick();
    assert(first.policy_ran && first.blocked_by == MotionBlock::MissingFeedback);
    assert(tick().gait_phase.value > 0);
    Rig emergency;
    emergency.send(static_cast<Mode>(255), 200, 0, 0);
    emergency.send(Mode::Walk, 200, 0, 0);
    Controller stopped(&model.net, cfg::kNeutralPose);
    assert(emergency.step(stopped).blocked_by == MotionBlock::Estop);
    assert(controller.tick(rig.estimate, walk, Seconds{3 * kDt.value}).blocked_by == MotionBlock::Timing);
    const auto recovered = tick();
    assert(recovered.gait_phase.value == 0 && recovered.q_target == first.q_target);

    const auto level = rig.estimate;
    rig.estimate.sampled_at.reset();
    blocked(MotionBlock::Estimate);
    rig.estimate.sampled_at = Milliseconds{now.value - kMaxEstimateAge.value - 1};
    blocked(MotionBlock::Estimate);
    rig.estimate.sampled_at = Milliseconds{now.value - kMaxEstimateAge.value};
    assert(tick().policy_ran);
    rig.estimate.initialized = false;
    blocked(MotionBlock::Estimate);
    rig.estimate = level;
    rig.estimate.angular_velocity.value[2] = NAN;
    blocked(MotionBlock::Estimate);
    rig.estimate = level;
    rig.estimate.gravity_direction.value[0] = INFINITY;
    blocked(MotionBlock::Estimate);
    rig.estimate = level;
    rig.estimate.gravity_direction.value[2] = -0.5f;
    assert(tick().policy_ran);
    rig.estimate.gravity_direction.value[2] = -0.49f;
    Controller fallen(&model.net, cfg::kNeutralPose);
    assert(fallen.tick(rig.estimate, walk, kDt, nullptr, TelemetryUse::Skip).blocked_by == MotionBlock::Fallen);
    assert(fallen.tick(rig.estimate, walk, kDt).blocked_by == MotionBlock::Fallen);
    assert(fallen.tick(level, walk, kDt).policy_ran); // duplicate timestamp never confirms a fall
    rig.estimate.sampled_at = Milliseconds{now.value - 1};
    assert(fallen.tick(rig.estimate, walk, kDt).blocked_by == MotionBlock::Fallen);
    rig.estimate.sampled_at = now;
    assert(fallen.tick(rig.estimate, walk, kDt).blocked_by == MotionBlock::Fallen);
    rig.estimate = level;
    const auto upright = fallen.tick(level, walk, kDt);
    assert(upright.blocked_by == MotionBlock::Fallen && upright.telemetry.fallen && !upright.policy_ran);

    const auto both = fallen.tick({}, emergency.cmd.snapshot(now), kDt);
    assert(both.telemetry.fallen && both.telemetry.mode == Mode::Estop);
    assert(fallen.tick(level, walk, kDt).telemetry.fallen);

    JointFeedback feedback{.position = cfg::kNeutralPose};
    assert(tick(&feedback).blocked_by == MotionBlock::StaleFeedback);
    feedback.sampled_at = Milliseconds{now.value - kMaxEstimateAge.value - 1};
    assert(tick(&feedback).blocked_by == MotionBlock::StaleFeedback);
    feedback.sampled_at = now;
    const auto locked = tick(&feedback);
    assert(!locked.output_allowed && locked.policy_ran && locked.blocked_by == MotionBlock::HardwareLock);
    feedback.velocity[0] = RadiansPerSecond{NAN};
    assert(tick(&feedback).blocked_by == MotionBlock::InvalidFeedback);
    feedback.velocity[0] = {};
    feedback.position[0] = Radians{cfg::kJointLimitRad[0][1] + 0.1f};
    assert(tick(&feedback).blocked_by == MotionBlock::InvalidFeedback);
    model.bias0[0] = NAN; // hidden layer, before ELU table lookup
    blocked(MotionBlock::Policy);
    model.bias0[0] = 0;
    model.bias1[0] = INFINITY; // tanh would otherwise hide the fault
    blocked(MotionBlock::Policy);
    model.bias1[0] = 0.8f;
    assert(tick().q_target == first.q_target);
    auto pose = cfg::kNeutralPose;
    pose[3] = Radians{0.4f};
    pose[0] = Radians{NAN};
    Controller invalid(&model.net, pose);
    const auto fallback = invalid.tick(level, walk, kDt);
    assert(!fallback.policy_ran && fallback.q_target == cfg::kNeutralPose);
    pose[0] = Radians{cfg::kJointLimitRad[0][1] + 0.1f};
    Controller out_of_range(&model.net, pose);
    const auto rejected = out_of_range.tick(level, walk, kDt);
    assert(!rejected.policy_ran && rejected.q_target == cfg::kNeutralPose);
}

} // namespace

int main() {
    test_motion_gate();
    const TestNet gentle(0.05f, {});
    Controller controller(&gentle.net, cfg::kNeutralPose);
    Rig rig;

    // Stand: no gait, phase 0, q_target stays near neutral and inside the limits.
    rig.send(Mode::Stand, 0, 0, 0);
    for (int i = 0; i < 50; ++i) {
        const ControlResult r = rig.step(controller);
        assert(r.gait_frequency_hz == 0.0f && r.gait_phase.value == 0.0f && r.policy_ran);
        assert(r.telemetry.mode == Mode::Stand && !r.telemetry.fallen);
        assert(gait_sin(controller) == 0.0f && gait_cos(controller) == 1.0f);
        assert_within_limits(r);
    }

    // Walk at several speeds: frequency follows walk_gen.py, phase integrates and wraps.
    walk_for_two_seconds(rig, controller, 100, 0, 0.82f);                   // clamped up to the walk minimum
    walk_for_two_seconds(rig, controller, 160, 0, 0.16f / (2.0f * 0.096f)); // 0.8333
    walk_for_two_seconds(rig, controller, 250, 0, 0.92f);                   // clamped to the walk maximum
    walk_for_two_seconds(rig, controller, 0, 200, 0.8865248f);              // lateral speed counts as speed
    walk_for_two_seconds(rig, controller, 290, 0, 0.92f);                   // still the walk schedule (run above 0.30)
    walk_for_two_seconds(rig, controller, 310, 0, 0.31f / (2.0f * 0.132f)); // run schedule, 1.1742
    walk_for_two_seconds(rig, controller, 400, 0, 1.25f);                   // clamped to the run maximum

    // Velocity command reaches the observation in m/s and rad/s.
    rig.send(Mode::Walk, 300, -50, 200);
    (void)rig.step(controller);
    assert(near(controller.observation()[cfg::kObservationVelocityCommandIndex + 0], 0.30f));
    assert(near(controller.observation()[cfg::kObservationVelocityCommandIndex + 1], -0.05f));
    assert(near(controller.observation()[cfg::kObservationVelocityCommandIndex + 2], 0.20f));

    // Turn in place.
    const ControlResult turning = [&] {
        rig.send(Mode::Walk, 0, 0, 500);
        ControlResult r;
        for (int i = 0; i < 25; ++i)
            r = rig.step(controller);
        return r;
    }();
    assert(near(turning.gait_frequency_hz, 0.9f) && turning.gait_phase.value > 0.0f);

    // Stop: zero command in Walk mode, then Stand; the phase resets on the first tick.
    rig.send(Mode::Walk, 0, 0, 0);
    ControlResult stopped = rig.step(controller);
    assert(stopped.gait_frequency_hz == 0.0f && stopped.gait_phase.value == 0.0f);
    walk_for_two_seconds(rig, controller, 250, 0, 0.92f);
    rig.send(Mode::Stand, 250, 0, 0);
    stopped = rig.step(controller);
    assert(stopped.gait_frequency_hz == 0.0f && stopped.gait_phase.value == 0.0f);

    // Watchdog: a silent client zeroes the velocities after 200 ms; phase resets, mode is kept.
    rig.send(Mode::Walk, 250, 0, 300);
    for (int i = 0; i < 5; ++i)
        assert(rig.step(controller, false).gait_frequency_hz > 0.0f); // 100 ms since the command
    ControlResult expired;
    for (int i = 0; i < 10; ++i)
        expired = rig.step(controller, false);
    assert(expired.gait_frequency_hz == 0.0f && expired.gait_phase.value == 0.0f);
    assert(expired.telemetry.mode == Mode::Walk && !expired.policy_ran && expired.blocked_by == MotionBlock::Command);
    for (int i = 0; i < 3; ++i)
        assert(controller.observation()[cfg::kObservationVelocityCommandIndex + i] == 0.0f);

    // Sit and Squat never drive the gait; Squat lowers the height command and ignores velocities.
    rig.send(Mode::Sit, 250, 0, 0);
    assert(rig.step(controller).gait_frequency_hz == 0.0f);
    rig.send(Mode::Squat, 250, 0, 0);
    const ControlResult squat = rig.step(controller);
    assert(squat.gait_frequency_hz == 0.0f && squat.telemetry.mode == Mode::Squat);
    assert(near(controller.observation()[cfg::kObservationCommandHeightOffsetIndex], cfg::kSquatHeightMetres));
    assert(controller.observation()[cfg::kObservationVelocityCommandIndex] == 0.0f);

    // Bounce: fixed bounce frequency, amplitude command, zero velocities; a silent client drops it to Stand.
    rig.send(Mode::Bounce, 250, 0, 300);
    const ControlResult bounce = rig.step(controller);
    assert(near(bounce.gait_frequency_hz, cfg::kGaitBounceFrequencyHz) && bounce.telemetry.mode == Mode::Bounce);
    assert(near(controller.observation()[cfg::kObservationCommandBounceIndex], cfg::kBounceAmplitudeMetres));
    for (int i = 0; i < 3; ++i)
        assert(controller.observation()[cfg::kObservationVelocityCommandIndex + i] == 0.0f);
    ControlResult silent;
    for (int i = 0; i < 15; ++i)
        silent = rig.step(controller, false);
    assert(silent.gait_frequency_hz == 0.0f && silent.telemetry.mode == Mode::Stand);

    // Estop zeroes velocities immediately and reports ESTOP.
    walk_for_two_seconds(rig, controller, 250, 0, 0.92f);
    rig.send(Mode::Estop, 250, 0, 300);
    const ControlResult estop = rig.step(controller);
    assert(!estop.policy_ran && estop.blocked_by == MotionBlock::Estop);
    assert(estop.gait_frequency_hz == 0.0f && estop.gait_phase.value == 0.0f && estop.telemetry.mode == Mode::Estop);
    for (int i = 0; i < 3; ++i)
        assert(controller.observation()[cfg::kObservationVelocityCommandIndex + i] == 0.0f);

    rig.send(Mode::Walk, 200, 0, 0);
    assert(rig.step(controller).blocked_by == MotionBlock::Estop);

    // Joint limits: saturated actions would push the ankles past +-45 deg; the controller clamps them.
    std::array<float, 10> push{};
    for (std::size_t j = 0; j < push.size(); ++j)
        push[j] = (j % 5 == 4) ? -8.0f : 8.0f;
    const TestNet extreme(0.0f, push);
    Controller saturated(&extreme.net, cfg::kNeutralPose);
    Rig rig2;
    rig2.send(Mode::Stand, 0, 0, 0);
    ControlResult pushed;
    for (int i = 0; i < 30; ++i)
        pushed = rig2.step(saturated);
    assert_within_limits(pushed);
    const float ankle_unclamped = cfg::kNeutralPose[4].value - cfg::kActionScaleRad[4];
    assert(ankle_unclamped < cfg::kJointLimitRad[4][0]); // the clamp is actually exercised
    assert(pushed.q_target[4].value == cfg::kJointLimitRad[4][0] &&
           pushed.q_target[9].value == cfg::kJointLimitRad[9][0]);

    // No weights: neutral pose, flagged, telemetry still produced.
    Controller no_policy(nullptr, cfg::kNeutralPose);
    const ControlResult idle = rig2.step(no_policy);
    assert(!idle.policy_ran && idle.q_target == cfg::kNeutralPose);

    // A present but incompatible network must not consume the observation or publish targets.
    auto invalid = gentle.net;
    --invalid.obs_dim;
    auto custom_pose = cfg::kNeutralPose;
    custom_pose[3] = Radians{0.4f};
    Controller rejected(&invalid, custom_pose);
    const auto fallback = rig2.step(rejected);
    assert(!fallback.policy_ran && fallback.q_target == custom_pose);
    assert(std::ranges::all_of(rejected.stacked_observation(), [](float v) { return v == 0.0f; }));

    PolicyState state(cfg::kDefaultHistoryLength, cfg::kActionMap);
    PieEvaluator pie;
    std::ranges::fill(state.last_action, 0.25f);
    assert(!pie.step(invalid, state, PolicyObservation{}, PolicyJointRadians{}));
    assert(std::ranges::all_of(state.last_action, [](float v) { return v == 0.25f; }));

    // Telemetry from the estimate: 30 degrees nose-down pitch, 30 degrees roll, fall flag, uninitialized IMU.
    Rig tilted;
    tilted.send(Mode::Stand, 0, 0, 0);
    tilted.estimate = {.gravity_direction = GravityDirection{{-0.5f, 0.0f, -0.8660254f}},
                       .angular_velocity = AngularVelocity{{0.0f, 0.0f, 0.25f}},
                       .initialized = true};
    ControlResult t = tilted.step(no_policy);
    assert(t.telemetry.pitch.value == 3000 && t.telemetry.roll.value == 0 && t.telemetry.yaw_rate.value == 250);
    assert(!t.telemetry.fallen);
    tilted.estimate.gravity_direction = GravityDirection{{0.0f, 0.5f, -0.8660254f}};
    t = tilted.step(no_policy);
    assert(t.telemetry.roll.value == 3000);
    tilted.estimate.gravity_direction = GravityDirection{{0.0f, 0.0f, 1.0f}}; // upside down
    assert(tilted.step(no_policy).telemetry.fallen);
    assert(tilted.step(no_policy).telemetry.fallen);
    tilted.estimate.initialized = false;
    assert(tilted.step(no_policy).telemetry.fallen); // losing the IMU cannot clear a fall

    // Skipping telemetry must leave the policy history and gait unchanged.
    Controller full(&gentle.net, cfg::kNeutralPose), decimated(&gentle.net, cfg::kNeutralPose);
    Command walk;
    walk.mode = Mode::Walk;
    walk.forward_speed = MillimetresPerSecond{200};
    const EstimateSnapshot level{.initialized = true, .sampled_at = Milliseconds{}};
    for (int i = 1; i <= 20; ++i) {
        const bool publish = i % 5 == 0;
        const auto expected = full.tick(level, {walk, {}, true}, kDt);
        const auto actual =
            decimated.tick(level, {walk, {}, true}, kDt, nullptr, publish ? TelemetryUse::Publish : TelemetryUse::Skip);
        assert(actual.policy_ran && actual.q_target == expected.q_target && actual.gait_phase == expected.gait_phase);
        assert(actual.telemetry == (publish ? expected.telemetry : ControlTelemetry{}));
    }

    std::printf("test_controller: all passed\n");
    return 0;
}
