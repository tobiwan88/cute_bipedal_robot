#pragma once
#include "bny_policy.h"

namespace bny::detail {
inline bool valid_shape(const bny_policy_i8_t& net) {
    if (!net.num_layers || net.num_layers > BNY_MAX_LAYERS || !net.obs_dim || net.obs_dim > BNY_MAX_WIDTH ||
        net.act_dim > BNY_ACT_DIM)
        return false;
    auto width = net.obs_dim;
    for (unsigned i = 0; i < net.num_layers; ++i) {
        const auto& layer = net.layers[i];
        if (!layer.w || !layer.scale || !layer.bias || layer.in_dim != width || !layer.out_dim ||
            layer.out_dim > BNY_MAX_WIDTH || (layer.stride && layer.stride < width) || layer.stride > BNY_MAX_STRIDE)
            return false;
        width = layer.out_dim;
    }
    return width == net.act_dim;
}
} // namespace bny::detail
