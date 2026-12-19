#pragma once
// Servo bus task: ping IDs 1..5 on both buses every 1 s, count replies,
// write the fault mask to SharedState. Bus drivers are owned by Board.
// Ping only: NO sync-write, NO torque enable, NO register writes, ever
// (SERVO_EN stays low). 0 replies is the correct signal while servos are
// unpowered.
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

    void start(); // pinned core0, prio 3, stack 4096 (R2 pinning)
    void run();   // 1 s ping cycle over both buses

   private:
    SharedState& shared_;
    Board& board_;
};

} // namespace bnyfw
