#pragma once
// IMU task: LSM6DSV16X over SPI3 (bus/driver owned by Board) plus the gravity
// Estimator (sole owner, updated per consumed sample, published as an
// EstSnapshot seqlock to CtrlTask). Wakes on IMU_INT1 (GPIO8) and falls back
// to timed polling when the interrupt never fires (1 tick); an ISR install
// failure degrades to polling only, never blocks boot.
#include "bny_estimator.hpp"
#include "board.hpp"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "shared_state.hpp"

namespace bnyfw {

class ImuTask {
   public:
    ImuTask(SharedState& shared, Board& board);
    ImuTask(const ImuTask&) = delete;
    ImuTask(ImuTask&&) = delete;
    ImuTask& operator=(const ImuTask&) = delete;
    ImuTask& operator=(ImuTask&&) = delete;

    void start(); // pinned core1, prio 6, stack 4096 (R2 pinning)
    void run();   // event wake + 1-tick poll fallback loop

   private:
    static void IRAM_ATTR int1_isr(void* arg);
    bool install_int1_isr();

    SharedState& shared_;
    Board& board_;
    bny::Estimator est_{};               // updated per consumed sample, never in ctrl
    TaskHandle_t task_handle_ = nullptr; // set at run() start; target of xTaskNotifyFromISR
};

} // namespace bnyfw
