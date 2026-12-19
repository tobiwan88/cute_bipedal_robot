#include "bny_obs.hpp"
#include <cmath>

namespace bny {

void assemble_obs(const ObsInputs& in, float obs45[cfg::kObsBase]) {
    for (int i = 0; i < 3; ++i) {
        obs45[kObsGravity + i] = in.gravity[i];
        obs45[kObsGyro + i] = in.gyro[i];
        obs45[cfg::kObsVelCmd + i] = in.vel_cmd[i];
    }
    for (int i = 0; i < cfg::kAct; ++i) {
        obs45[cfg::kObsQ + i] = in.q[i] - in.q0[i];
        obs45[cfg::kObsQd + i] = in.qd[i];
        obs45[cfg::kObsLastAct + i] = in.last_act[i];
    }
    obs45[kObsGaitSin] = std::sin(in.gait_phase);
    obs45[kObsGaitCos] = std::cos(in.gait_phase);
    obs45[cfg::kObsCmdDh] = in.cmd_dh;
    obs45[kObsCmdBounce] = in.cmd_bounce;
    obs45[kObsSpare + 0] = 0.0f;
    obs45[kObsSpare + 1] = 0.0f;
}

} // namespace bny
