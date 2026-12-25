#pragma once
// Gait clock: command -> stride frequency (same schedules as track-b-sim/walk_gen.py) and the phase it drives.
#include "bny_command.hpp"
#include "bny_units.hpp"

namespace bny {

// Bounce: the fixed bounce frequency. Walk: run above the run threshold, walk above the moving threshold, else
// turn in place when yawing. Every other mode and an idle command give 0 Hz.
[[nodiscard]] float gait_frequency_hz(const Command& command);

// Phase advances 2*pi*f*dt, wrapped to [0, 2*pi); 0 Hz resets it to 0.
[[nodiscard]] Radians advance_gait_phase(Radians phase, float frequency_hz, Seconds dt);

} // namespace bny
