#pragma once
// Servo bus task: pings IDs 1..5 on both buses every second and publishes the fault mask.
// Ping only: no sync-write, no torque enable, no register writes (hardware gate, SERVO_EN stays low).
#include "board.hpp"
#include "shared_state.hpp"

namespace bnyfw {

class BusService {
   public:
    BusService(SharedState& shared, Board& board);
    BusService(const BusService&) = delete;
    BusService(BusService&&) = delete;
    BusService& operator=(const BusService&) = delete;
    BusService& operator=(BusService&&) = delete;

    void start(); // core 0, priority 3
    void run();

   private:
    SharedState& shared_;
    Board& board_;
};

} // namespace bnyfw
