#pragma once
// Servo bus task (R1/D75, was bus_task in main.cpp): ping IDs 1..5 on both
// buses every 1 s, count replies, write the fault mask to SharedState.
// Owns both UART ctx/hal pairs as members; loop body is unchanged.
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
    static void task_entry(void* arg);

   private:
    SharedState& shared_;
    bnyhw::StsUartCtx lctx_;
    bnyhw::StsUartCtx rctx_;
    sts_hal_t lhal_{};
    sts_hal_t rhal_{};
};

} // namespace bnyfw
