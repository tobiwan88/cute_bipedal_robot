#include "bny_obs.hpp"
#include <cmath>

namespace bny {

void assemble_obs(const ObsInputs& in, std::span<float, cfg::kObsBase> obs45) {
    for (int i = 0; i < 3; ++i) {
        obs45[kObsGravity + i] = in.gravity[(size_t)i];
        obs45[kObsGyro + i] = in.gyro[(size_t)i];
        obs45[cfg::kObsVelCmd + i] = in.vel_cmd[(size_t)i];
    }
    for (int i = 0; i < cfg::kAct; ++i) {
        obs45[cfg::kObsQ + i] = in.q[(size_t)i] - in.q0[(size_t)i];
        obs45[cfg::kObsQd + i] = in.qd[(size_t)i];
        obs45[cfg::kObsLastAct + i] = in.last_act[(size_t)i];
    }
    obs45[kObsGaitSin] = std::sin(in.gait_phase);
    obs45[kObsGaitCos] = std::cos(in.gait_phase);
    obs45[cfg::kObsCmdDh] = in.cmd_dh;
    obs45[kObsCmdBounce] = in.cmd_bounce;
    obs45[kObsSpare + 0] = 0.0f;
    obs45[kObsSpare + 1] = 0.0f;
}

} // namespace bny
