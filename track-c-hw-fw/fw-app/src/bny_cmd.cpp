#include "bny_cmd.hpp"

namespace bny {

Mode CmdState::fill_vel_cmd(uint32_t now_ms, float* obs45) const {
    const Cmd c = effective(now_ms);
    obs45[cfg::kObsVelCmd + 0] = (float)c.vx_mm_s / 1000.0f;
    obs45[cfg::kObsVelCmd + 1] = (float)c.vy_mm_s / 1000.0f;
    obs45[cfg::kObsVelCmd + 2] = (float)c.yaw_mrad_s / 1000.0f;
    obs45[cfg::kObsCmdDh] = (c.mode == Mode::Squat) ? cfg::kSquatDh : 0.0f;
    return c.mode;
}

}  // namespace bny
