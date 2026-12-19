#pragma once
// Servo bus task (R1/D75, was bus_task in main.cpp): ping IDs 1..5 on both
// buses every 1 s, count replies, write the fault mask to SharedState.
// Owns both StsHal wrappers as members; loop body is unchanged.
#include "bny_drivers.hpp"
#include "shared_state.hpp"
#include "sts_bus.h"

namespace bnyfw {

class BusService {
   public:
    explicit BusService(SharedState& shared);
    BusService(const BusService&) = delete;
    BusService(BusService&&) = delete;
    BusService& operator=(const BusService&) = delete;
    BusService& operator=(BusService&&) = delete;

    void start(); // pinned core0, prio 3, stack 4096 (R2 pinning)
    void run();   // bus_task loop body (1 s ping cycle)

   private:
    SharedState& shared_;
    bnyhw::StsHal lhal_; // each owns its ctx; hal.ctx points at its own ctx
    bnyhw::StsHal rhal_;
};

} // namespace bnyfw
