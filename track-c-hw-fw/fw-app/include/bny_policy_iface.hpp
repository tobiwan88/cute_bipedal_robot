#pragma once
// Policy backend interface (fn-pointer table: no vtable/RTTI/heap cost).
// Backends: i8 = existing fw-common INT8 MLP runner; tflm = TFLite Micro (IDF only, stub on host).
// step() contract matches bny_policy_step_i8: raw 45-dim obs -> joint targets (rad), EMA inside backend.
#include "bny_policy.h"
#include "bny_policy_pie.h"
#include <cstddef>
#include <cstdint>

namespace bny {

struct Policy {
    void* ctx = nullptr;
    bool (*reset)(void*) = nullptr;
    bool (*step)(void*, const float* obs45, const float* q0, float* q_target) = nullptr;
    const char* name = "";
    uint32_t scratch_bytes = 0; // ctx + working set, for the SRAM budget row
};

struct I8Ctx {
    const bny_policy_i8_t* net = nullptr;
    bny_ctrl_state_t ctrl{}; // obs stack (<=180 floats) + last_act
};

struct PieCtx {
    const bny_policy_i8_t* net = nullptr;
    bny_ctrl_state_t ctrl{};    // obs stack + last_act (same step contract as I8Ctx)
    bny_policy_pie_ctx_t pie{}; // float act ping-pong + int8 activation buffer
};

// Bind the INT8 backend to caller-owned ctx (no allocation).
[[nodiscard]] bool
make_i8_policy(Policy& p, I8Ctx& ctx, const bny_policy_i8_t* net, uint8_t history, const float* raw_obs45);

// PIE backend (R3): same net/weights, per-layer int8 activation quantization +
// PIE s8 dot on target (portable dot on host). Caller-owned ctx, no allocation.
[[nodiscard]] bool
make_i8_pie_policy(Policy& p, PieCtx& ctx, const bny_policy_i8_t* net, uint8_t history, const float* raw_obs45);

#if defined(BNY_HAS_TFLM)
// TFLite Micro backend (fw-idf builds only). Caller owns ctx storage + arena (no heap):
// allocate tflm_ctx_bytes() for ctx_storage; arena must outlive the policy.
[[nodiscard]] size_t tflm_ctx_bytes();
[[nodiscard]] bool make_tflm_policy(Policy& p,
                                    void* ctx_storage,
                                    size_t ctx_bytes,
                                    const uint8_t* model,
                                    size_t model_len,
                                    uint8_t* arena,
                                    size_t arena_len,
                                    uint8_t history,
                                    const float* raw_obs45); // nullptr = zeroed stack (same as i8 make)
[[nodiscard]] size_t tflm_arena_used_bytes(const Policy& p);
#endif

// Always available: reports "not built" so benches/devices print an explicit row instead of silence.
[[nodiscard]] bool make_tflm_stub_policy(Policy& p, void* stub_ctx);

} // namespace bny
