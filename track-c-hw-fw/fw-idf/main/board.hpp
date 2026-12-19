#pragma once
// Board bring-up that is not a task: servo rail enable and ear LEDC (R1/D75).
namespace bnyfw {

class Board {
   public:
    Board() = delete;

    // SERVO_EN low first at boot: rail stays off through reset (same gpio_config as pre-split).
    static void init_servo_en();
    // Ears: LEDC 50 Hz, duty 0 (idle). No motion until S-ear servos are wired in / go given.
    static void init_ears();
};

} // namespace bnyfw
