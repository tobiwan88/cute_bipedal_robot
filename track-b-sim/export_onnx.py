#!/usr/bin/env python3
"""Export an MLP policy (weights as NumPy arrays, e.g. from MLX via np.array(param)) to ONNX for ST Edge AI.

    python export_onnx.py                  # writes dummy_policy.onnx (random weights) for the stedgeai toolchain test
    stedgeai generate -m dummy_policy.onnx --target stm32n6 --st-neural-art

From your trainer:
    from export_onnx import export_mlp
    export_mlp([(W1, b1), (W2, b2), (W3, b3)], "policy.onnx")   # W: (in, out), ELU hidden, linear+tanh out
"""
import numpy as np
import onnx
from onnx import TensorProto, helper, numpy_helper

OBS_DIM, ACT_DIM, HIDDEN = 45, 10, (128, 128, 64)


def export_mlp(layers, path, obs_dim=OBS_DIM, opset=13):
    nodes, inits = [], []
    x = "obs"
    for i, (W, b) in enumerate(layers):
        Wn, bn = f"W{i}", f"b{i}"
        inits += [numpy_helper.from_array(np.asarray(W, np.float32), Wn), numpy_helper.from_array(np.asarray(b, np.float32), bn)]
        y = f"h{i}"
        nodes += [helper.make_node("Gemm", [x, Wn, bn], [y])]
        last = i == len(layers) - 1
        z = "action" if last else f"a{i}"
        nodes += [helper.make_node("Tanh" if last else "Elu", [y], [z])]
        x = z
    out_dim = np.asarray(layers[-1][0]).shape[1]
    g = helper.make_graph(nodes, "pebble_policy",
                          [helper.make_tensor_value_info("obs", TensorProto.FLOAT, [1, obs_dim])],
                          [helper.make_tensor_value_info("action", TensorProto.FLOAT, [1, out_dim])], inits)
    model = helper.make_model(g, opset_imports=[helper.make_opsetid("", opset)], producer_name="pebble-walker")
    model.ir_version = 8          # conservative IR for ST Edge AI / older runtimes
    onnx.checker.check_model(model)
    onnx.save(model, path)
    return model


def random_layers(seed=0):
    rng = np.random.default_rng(seed)
    dims = (OBS_DIM, *HIDDEN, ACT_DIM)
    return [(rng.normal(0, 1 / np.sqrt(a), (a, b)), np.zeros(b)) for a, b in zip(dims[:-1], dims[1:])]


if __name__ == "__main__":
    import os
    export_mlp(random_layers(), "dummy_policy.onnx")
    n = sum(a * b + b for a, b in zip((OBS_DIM, *HIDDEN), (*HIDDEN, ACT_DIM)))
    print(f"dummy_policy.onnx: {n} params, {os.path.getsize('dummy_policy.onnx')/1024:.1f} KB (target < 200 KB)")
