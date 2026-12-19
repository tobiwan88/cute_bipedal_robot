#include "bny_policy_iface.hpp"

namespace bny {
namespace {

bool i8_reset(void* c) {
    auto* ctx = static_cast<I8Ctx*>(c);
    if (!ctx->net) return false;
    bny_ctrl_init(&ctx->ctrl, ctx->ctrl.stack.history, nullptr);
    return true;
}

bool i8_step(void* c, const float* obs45, const float* q0, float* q_target) {
    auto* ctx = static_cast<I8Ctx*>(c);
    return bny_policy_step_i8(ctx->net, &ctx->ctrl, obs45, q0, q_target);
}

bool pie_reset(void* c) {
    auto* ctx = static_cast<PieCtx*>(c);
    if (!ctx->net) return false;
    bny_ctrl_init(&ctx->ctrl, ctx->ctrl.stack.history, nullptr);
    return true;
}

bool pie_step(void* c, const float* obs45, const float* q0, float* q_target) {
    auto* ctx = static_cast<PieCtx*>(c);
    return bny_policy_step_pie(ctx->net, &ctx->pie, &ctx->ctrl, obs45, q0, q_target);
}

bool stub_step(void*, const float*, const float*, float*) {
    return false;
}

} // namespace

bool make_i8_policy(Policy& p, I8Ctx& ctx, const bny_policy_i8_t* net, uint8_t history, const float* raw_obs45) {
    if (!net || history == 0) return false;
    ctx.net = net;
    bny_ctrl_init(&ctx.ctrl, history, raw_obs45);
    p.ctx = &ctx;
    p.reset_fn = i8_reset;
    p.step_fn = i8_step;
    p.name = "i8-mlp (fw-common)";
    p.scratch_bytes = (uint32_t)sizeof(I8Ctx);
    return true;
}

bool make_i8_pie_policy(Policy& p, PieCtx& ctx, const bny_policy_i8_t* net, uint8_t history, const float* raw_obs45) {
    if (!net || history == 0) return false;
    ctx.net = net;
    bny_ctrl_init(&ctx.ctrl, history, raw_obs45);
    p.ctx = &ctx;
    p.reset_fn = pie_reset;
    p.step_fn = pie_step;
    p.name = "i8-pie-mlp (fw-common)";
    p.scratch_bytes = (uint32_t)sizeof(PieCtx);
    return true;
}

bool make_tflm_stub_policy(Policy& p, void* stub_ctx) {
    p.ctx = stub_ctx;
    p.reset_fn = nullptr;
    p.step_fn = stub_step;
    p.name = "tflm (not built)";
    p.scratch_bytes = 0;
    return false;
}

} // namespace bny
