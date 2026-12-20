// Sim -> firmware contract: replays track-b-sim's BunnyEnv rollout (stand, squat, bounce, walk, the speeds either side of the run threshold, turn, stop) through
// the real bny::Controller. The inputs the firmware sees (IMU, joints, command, policy action) come from the sim;
// the firmware's full observation history, including gait phase, must equal the sim's at every step.
#include "bny_command.hpp"
#include "bny_config.hpp"
#include "bny_controller.hpp"
#include "contract_gen.h"
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>

using namespace bny;

namespace {

constexpr float kTolerance = 1e-4f;

// One layer, zero weights: the action is tanh(bias), so setting bias = atanh(action) replays the sim's policy output.
struct ReplayNet {
    std::array<std::int8_t, 10 * cfg::kStackedObservationCount> weights{};
    std::array<float, 10> scale{};
    std::array<float, 10> bias{};
    PolicyNetwork net{};

    ReplayNet() {
        scale.fill(1.0f);
        net.num_layers = 1;
        net.obs_dim = cfg::kStackedObservationCount;
        net.act_dim = 10;
        net.layers[0] = {cfg::kStackedObservationCount, 10, weights.data(), scale.data(), bias.data(), 0};
    }
    void set_action(const float (&action)[10]) {
        for (int i = 0; i < 10; ++i)
            bias[static_cast<std::size_t>(i)] = std::atanh(action[i]);
    }
};

} // namespace

int main() {
    for (int i = 0; i < 10; ++i) {
        if (!(std::fabs(kContractQ0[i] - cfg::kNeutralPose[static_cast<std::size_t>(i)].value) <= 1e-5f)) {
            std::printf("neutral pose differs from the sim keyframe at joint %d: %g vs %g\n",
                        i,
                        cfg::kNeutralPose[static_cast<std::size_t>(i)].value,
                        kContractQ0[i]);
            return 1;
        }
    }

    ReplayNet replay;
    Controller controller(&replay.net, cfg::kNeutralPose);
    float worst = 0.0f;
    int failures = 0;
    int step = 0;
    for (const ContractStep& s : kContract) {
        const auto milli = [](float v) { return static_cast<std::int16_t>(std::lround(v * 1000.0f)); };
        const Command command{MillimetresPerSecond{milli(s.command[0])},
                              MillimetresPerSecond{milli(s.command[1])},
                              MilliradiansPerSecond{milli(s.command[2])},
                              mode_from_wire(s.mode)};
        const EstimateSnapshot estimate{.gravity_direction = GravityDirection{{s.imu[0], s.imu[1], s.imu[2]}},
                                        .angular_velocity = AngularVelocity{{s.imu[3], s.imu[4], s.imu[5]}},
                                        .initialized = true,
                                        .sampled_at = bny::Milliseconds{}};
        JointFeedback joints{.sampled_at = Milliseconds{}};
        for (std::size_t j = 0; j < 10; ++j) {
            joints.position[j] = Radians{s.q[j]};
            joints.velocity[j] = RadiansPerSecond{s.qd[j]};
        }
        if (mode_to_wire(command.mode) != s.mode && failures++ < 10)
            std::printf("step %d: wire mode %d does not round-trip\n", step, s.mode);
        replay.set_action(s.action);
        const auto result = controller.tick(estimate, {command, {}, true}, Seconds{1.0f / cfg::kPolicyHz}, &joints);
        const auto stack = controller.stacked_observation();
        if (!result.policy_ran) {
            std::printf("step %d: policy failed\n", step);
            return 1;
        }
        if (stack.size() != std::size(s.obs)) {
            std::printf("step %d: stack size %zu, expected %zu\n", step, stack.size(), std::size(s.obs));
            return 1;
        }
        for (std::size_t i = 0; i < stack.size(); ++i) {
            const float error = std::fabs(stack[i] - s.obs[i]);
            worst = std::fmax(worst, error);
            if (!(error <= kTolerance) && failures++ < 10)
                std::printf("step %d stack[%zu]: firmware %.6f sim %.6f\n", step, i, stack[i], s.obs[i]);
        }
        ++step;
    }
    std::printf(
        "test_contract: %d steps, max |firmware - sim| obs error %.2e (tolerance %.0e)\n", step, worst, kTolerance);
    return failures == 0 ? 0 : 1;
}
