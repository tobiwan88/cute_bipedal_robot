// TFLite Micro backend (only built when the IDF component is present, BNY_HAS_TFLM).
// Same step contract as the INT8 backend: obs stack + EMA live in this ctx (bny_obs_stack),
// the model only maps stacked obs -> raw action. Solver-side export must match ops below.
#if defined(BNY_HAS_TFLM)
#include "bny_config.hpp"
#include "bny_policy_iface.hpp"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h" // pulls in schema_generated.h
#include <cmath>
#include <cstring>

namespace bny {

struct TflmCtx {
    const uint8_t* model = nullptr;
    bny_obs_stack_t stack{};
    float last_act[cfg::kActionCount] = {};
    // Owned op-resolver + interpreter storage (no heap): capacity-checked at make time.
    tflite::MicroMutableOpResolver<16> resolver;
    alignas(tflite::MicroInterpreter) uint8_t interp_storage[sizeof(tflite::MicroInterpreter)];
    tflite::MicroInterpreter* interp = nullptr;
};

namespace {

tflite::MicroInterpreter* new_interp(TflmCtx& c, const uint8_t* model, size_t len, uint8_t* arena, size_t arena_len) {
    const tflite::Model* m = tflite::GetModel(model);
    if (!m || m->version() != TFLITE_SCHEMA_VERSION) return nullptr;
    c.resolver.AddFullyConnected();
    c.resolver.AddTanh();
    c.resolver.AddElu();
    c.resolver.AddReshape();
    c.resolver.AddQuantize(); // int8-edge models carry QUANTIZE/DEQUANTIZE ops (TF converter)
    c.resolver.AddDequantize();
    new (c.interp_storage) tflite::MicroInterpreter(m, c.resolver, arena, arena_len);
    return reinterpret_cast<tflite::MicroInterpreter*>(c.interp_storage);
}

bool fill_input(TflmCtx& c, const float* stacked) {
    TfLiteTensor* in = c.interp->input(0);
    if (!in) return false;
    const int32_t n = (int32_t)c.stack.obs_dim;
    if (in->type == kTfLiteFloat32) {
        if ((int32_t)in->bytes < n * 4) return false;
        std::memcpy(in->data.f, stacked, (size_t)n * sizeof(float));
    } else if (in->type == kTfLiteInt8) {
        if ((int32_t)in->bytes < n) return false;
        const float scale = in->params.scale;
        const int32_t zp = in->params.zero_point;
        for (int32_t i = 0; i < n; ++i) {
            long q = std::lround(stacked[i] / scale) + zp;
            q = q < -128 ? -128 : (q > 127 ? 127 : q);
            in->data.int8[i] = (int8_t)q;
        }
    } else {
        return false;
    }
    return true;
}

bool read_output(TflmCtx& c, float* act) {
    TfLiteTensor* out = c.interp->output(0);
    if (!out) return false;
    if (out->type == kTfLiteFloat32) {
        std::memcpy(act, out->data.f, sizeof(float) * cfg::kActionCount);
    } else if (out->type == kTfLiteInt8) {
        const float scale = out->params.scale;
        const int32_t zp = out->params.zero_point;
        for (int i = 0; i < cfg::kActionCount; ++i)
            act[i] = (float)((int)out->data.int8[i] - zp) * scale;
    } else {
        return false;
    }
    return true;
}

bool tflm_reset(void* p) {
    auto* c = static_cast<TflmCtx*>(p);
    std::memset(c->last_act, 0, sizeof(c->last_act));
    return c->interp != nullptr;
}

bool tflm_step(void* p, const float* obs45, const float* q0, float* q_target) {
    auto* c = static_cast<TflmCtx*>(p);
    if (!c->interp) return false;
    const float* stacked = bny_obs_stack_push(&c->stack, obs45);
    if (!stacked || !fill_input(*c, stacked)) return false;
    if (c->interp->Invoke() != kTfLiteOk) return false;
    float act[cfg::kActionCount];
    if (!read_output(*c, act)) return false;
    for (int i = 0; i < cfg::kActionCount; ++i) {
        float a = act[i];
        if (a > 1.0f) a = 1.0f;
        if (a < -1.0f) a = -1.0f;
        c->last_act[i] = 0.25f * c->last_act[i] + 0.75f * a; // same EMA as bny_policy_step_i8
        q_target[i] = q0[i] + cfg::kActionScale[i] * c->last_act[i];
    }
    return true;
}

} // namespace

size_t tflm_ctx_bytes() {
    return sizeof(TflmCtx);
}

size_t tflm_arena_used_bytes(const Policy& p) {
    const auto* c = static_cast<const TflmCtx*>(p.ctx);
    return (c && c->interp) ? c->interp->arena_used_bytes() : 0;
}

bool make_tflm_policy(Policy& p,
                      void* ctx_storage,
                      size_t ctx_bytes,
                      const uint8_t* model,
                      size_t model_len,
                      uint8_t* arena,
                      size_t arena_len,
                      uint8_t history,
                      const float* raw_obs45) {
    if (!model || model_len == 0 || !arena || arena_len == 0 || history == 0) return false;
    if (!ctx_storage || ctx_bytes < sizeof(TflmCtx)) return false;
    TflmCtx& ctx = *new (ctx_storage) TflmCtx(); // resolver ctor is explicit: construct in place
    ctx.model = model;
    bny_obs_stack_init(&ctx.stack, history);
    if (raw_obs45) (void)bny_obs_stack_reset(&ctx.stack, raw_obs45);
    ctx.interp = new_interp(ctx, model, model_len, arena, arena_len);
    if (!ctx.interp) return false;
    if (ctx.interp->AllocateTensors() != kTfLiteOk) return false;
    p.ctx = &ctx;
    p.reset_fn = tflm_reset;
    p.step_fn = tflm_step;
    p.name = "tflm-mlp (esp-tflite-micro)";
    p.scratch_bytes = (uint32_t)(sizeof(TflmCtx) + arena_len);
    return true;
}

void tflm_policy_destroy(Policy& p) {
    auto* c = static_cast<TflmCtx*>(p.ctx);
    if (c) {
        if (c->interp) c->interp->~MicroInterpreter();
        c->~TflmCtx();
    }
    p.ctx = nullptr;
    p.reset_fn = nullptr;
    p.step_fn = nullptr;
}

} // namespace bny
#else
// Host builds without the component: empty TU (stub factory lives in bny_policy_iface.cpp).
namespace bny {}
#endif
