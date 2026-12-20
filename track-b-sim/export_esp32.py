#!/usr/bin/env python3
"""Export a B.U.N.N.Y. ONNX policy to an ESP32-S31 column-factored INT8 header and verify FP32/INT8 parity."""

import argparse
import json
import logging
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
from bunny_env import OBS_DIM, BunnyEnv, ObsStack
from eval_policy import SKILLS
from onnx import numpy_helper

HERE = Path(__file__).resolve().parent
log = logging.getLogger(__name__)


def _run_action(session, observation):
    """One FP32 action row from the ONNX session (output is dense at runtime)."""
    return np.asarray(
        session.run(["action"], {"obs": observation[None, :]})[0], dtype=np.float64
    )[0]


def _extract_layers(onnx_path):
    """(weights[out, in], bias[out]) per Gemm node, in graph order."""
    model = onnx.load(str(onnx_path))
    initializers = {
        tensor.name: numpy_helper.to_array(tensor).astype(np.float32)
        for tensor in model.graph.initializer
    }
    layers = []
    for node in model.graph.node:
        if node.op_type == "Gemm":
            weights = initializers[node.input[1]]  # (in_dim, out_dim) as exported
            bias = initializers[node.input[2]]  # (out_dim,)
            layers.append(
                (weights.T.copy(), bias.copy())
            )  # row-major [out_dim, in_dim]
    return layers


def _quantize_factored(layers, input_offset):
    """Factor the L0 input column scale out before per-row INT8 quantization so fused obs_rms keeps full 8-bit range.

    input_offset is subtracted from the observation on the target; W0 @ input_offset moves into the L0 bias, so the
    float network is unchanged while the INT8 activation range of L0 no longer covers the constant gravity z column.
    """
    first_weights, first_bias = layers[0]
    input_scale = np.maximum(np.max(np.abs(first_weights), axis=0), 1e-6).astype(
        np.float32
    )
    folded_bias = first_bias.astype(np.float64) + first_weights.astype(
        np.float64
    ) @ input_offset.astype(np.float64)
    factored = [
        (first_weights / input_scale[None, :], folded_bias.astype(np.float32))
    ] + layers[1:]
    quantized_layers = []
    for weights, bias in factored:
        output_dim, input_dim = weights.shape
        scales = np.zeros(output_dim, dtype=np.float32)
        quantized_weights = np.zeros((output_dim, input_dim), dtype=np.int8)
        for row in range(output_dim):
            amax = float(np.max(np.abs(weights[row])))
            scale = amax / 127.0 if amax > 1e-8 else 1.0
            scales[row] = scale
            quantized_weights[row] = np.clip(
                np.round(weights[row] / scale), -127, 127
            ).astype(np.int8)
        quantized_layers.append((quantized_weights, scales, bias.astype(np.float32)))
    return input_scale, quantized_layers


def _quantize_activations(activations):
    """Per-tensor symmetric INT8 like bny_policy_pie.cpp: (q, dequant scale), round half to even."""
    amax = np.float32(np.max(np.abs(activations)))
    if not amax > 0.0:
        return np.zeros(activations.shape, dtype=np.int32), np.float32(0.0)
    inverse = np.float32(127.0) / amax
    return np.rint(activations * inverse).astype(np.int32), amax / np.float32(127.0)


def eval_i8_py(input_scale, input_offset, quantized_layers, observation, pie=True):
    """INT8 policy as the firmware runs it: pie=True quantizes every layer input (PieEvaluator, ELU exact instead of
    the 1.2e-4 LUT); pie=False keeps float activations (evaluate_reference)."""
    activations = (
        np.asarray(observation, dtype=np.float32) - input_offset
    ) * input_scale
    for index, (weights, scales, bias) in enumerate(quantized_layers):
        if pie:
            quantized, dequant = _quantize_activations(activations)
            dot = (weights.astype(np.int32) @ quantized).astype(np.float32)
            accumulated = dot * (dequant * scales) + bias
        else:
            accumulated = (weights.astype(np.float32) @ activations) * scales + bias
        if index + 1 == len(quantized_layers):
            activations = np.tanh(accumulated)
        else:
            activations = np.where(
                accumulated >= 0.0, accumulated, np.expm1(np.minimum(accumulated, 0.0))
            )
    return activations


def _calibration_offset(onnx_path, dr_scale=0.0):
    """Mean FP32-rollout observation (one episode per skill, seeds apart from the parity run)."""
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    history = max(1, int(session.get_inputs()[0].shape[1]) // OBS_DIM)
    observations = []
    for skill_index, skill in enumerate(SKILLS):
        env = BunnyEnv(
            xml=HERE / "bunny.xml",
            seed=700 + skill_index * 17,
            max_s=10.0,
            randomize=dr_scale > 0,
            task=skill,
            dr_scale=dr_scale,
        )
        stack = ObsStack(history, OBS_DIM)
        observation = stack.reset(env.reset())
        done = False
        while not done:
            observations.append(observation.copy())
            raw_observation, _reward, done, _info = env.step(
                _run_action(session, observation)
            )
            observation = stack.push(raw_observation)
    return np.mean(np.stack(observations), axis=0).astype(np.float32)


def _eval_mujoco_parity(
    onnx_path, input_scale, input_offset, quantized_layers, episodes=5, dr_scale=0.0
):
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    history = max(1, int(session.get_inputs()[0].shape[1]) // OBS_DIM)
    results = {}
    sample_observations = []
    for skill_index, skill in enumerate(SKILLS):
        row = {}
        for mode in ("f32", "i8"):
            env = BunnyEnv(
                xml=HERE / "bunny.xml",
                seed=300 + skill_index * 17,
                max_s=10.0,
                randomize=dr_scale > 0,
                task=skill,
                dr_scale=dr_scale,
            )
            stack = ObsStack(history, OBS_DIM)
            falls, returns = 0, []
            for episode in range(episodes):
                observation = stack.reset(env.reset())
                episode_return, step_index = 0.0, 0
                while True:
                    if mode == "f32" and episode == 0 and step_index % 20 == 0:
                        sample_observations.append(observation.copy())
                    action = (
                        _run_action(session, observation)
                        if mode == "f32"
                        else eval_i8_py(
                            input_scale, input_offset, quantized_layers, observation
                        )
                    )
                    raw_observation, reward, done, info = env.step(action)
                    observation = stack.push(raw_observation)
                    episode_return += reward
                    step_index += 1
                    if done:
                        if info.get("terminated", False):
                            falls += 1
                        break
                returns.append(episode_return)
            row[mode] = {
                "surv_pct": round(100.0 * (episodes - falls) / episodes, 1),
                "ret_mean": round(float(np.mean(returns)), 1),
            }
        results[skill] = row
    return results, np.stack(sample_observations)


def _output_differences(
    session, input_scale, input_offset, quantized_layers, observation_samples, pie=True
):
    """(max, mean) absolute difference between FP32 ONNX and INT8 python outputs."""
    fp32_outputs = np.vstack(
        [_run_action(session, sample) for sample in observation_samples]
    )
    int8_outputs = np.vstack(
        [
            eval_i8_py(input_scale, input_offset, quantized_layers, sample, pie=pie)
            for sample in observation_samples
        ]
    )
    differences = np.abs(fp32_outputs - int8_outputs)
    return float(np.max(differences)), float(np.mean(differences))


def _budget_estimate(layers, input_scale, quantized_layers):
    """Parameter/MAC counts, weight bytes, and scalar runtime estimate at 320 MHz (S31 rev v0.0 cpu_start log)."""
    parameters = sum(weights.size + bias.size for weights, bias in layers)
    multiply_accumulates = sum(weights.size for weights, _bias in layers)
    fp32_bytes = parameters * 4
    int8_bytes = input_scale.size * 8 + sum(
        ((weights.shape[1] + 15) // 16 * 16) * weights.shape[0]
        + scales.size * 4
        + bias.size * 4
        for weights, scales, bias in quantized_layers
    )
    estimated_scalar_ms = (multiply_accumulates * 10.0) / 320.0e6 * 1000.0
    return parameters, multiply_accumulates, fp32_bytes, int8_bytes, estimated_scalar_ms


def _fmt_array(name, dtype, arr, align=0):
    flat = arr.reshape(-1)
    if dtype == "std::int8_t":
        vals = [f"{int(v)}" for v in flat]
        per_line = 24
    else:
        vals = []
        for v in flat:
            s = f"{float(v):.8g}"
            if "." not in s and "e" not in s and "inf" not in s and "nan" not in s:
                s += ".0"  # bare "0f"/"1f" is not a valid float literal
            vals.append(f"{s}f")
        per_line = 10
    prefix = f"alignas({align}) " if align else ""
    lines = [f"{prefix}inline constexpr {dtype} {name}[{len(vals)}] = {{"]
    for i in range(0, len(vals), per_line):
        lines.append("    " + ", ".join(vals[i : i + per_line]) + ",")
    lines.append("};")
    return "\n".join(lines)


def write_header(out_path, in_scale, in_offset, q_layers, obs_dim, act_dim, q0):
    lines = [
        "// Auto-generated by track-b-sim/export_esp32.py; do not hand-edit.",
        "#pragma once",
        '#include "bny_policy.hpp"',
        "#include <cstdint>",
        "",
        "namespace bny::weights {",
        "",
        _fmt_array("kQ0Rad", "float", q0.astype(np.float32)),
        "",
        _fmt_array("kInScale", "float", in_scale),
        "",
        _fmt_array("kInOffset", "float", in_offset),
        "",
    ]
    layer_structs = []
    for idx, (W_q, scales, b) in enumerate(q_layers):
        out_d, in_d = W_q.shape
        # Pad rows to a 16 B stride with zeros so PIE dots stay 16 B-aligned
        # (measured on S31: n=135 unpadded 185 cyc/row vs n=144 padded 66).
        stride = (in_d + 15) // 16 * 16
        W_pad = np.zeros((out_d, stride), dtype=np.int8)
        W_pad[:, :in_d] = W_q
        lines.append(_fmt_array(f"kW{idx}", "std::int8_t", W_pad, align=16))
        lines.append(_fmt_array(f"kScale{idx}", "float", scales))
        lines.append(_fmt_array(f"kBias{idx}", "float", b))
        lines.append("")
        layer_structs.append(
            f"        {{{in_d}u, {out_d}u, kW{idx}, kScale{idx}, kBias{idx}, {stride}u}}"
        )

    lines += [
        "inline constexpr PolicyNetwork kNetwork = {",
        f"    .num_layers = {len(q_layers)}u,",
        f"    .obs_dim = {obs_dim}u,",
        f"    .act_dim = {act_dim}u,",
        "    .in_scale = kInScale,",
        "    .in_offset = kInOffset,",
        "    .layers = {{",
        ",\n".join(layer_structs),
        "    }},",
        "};",
        "",
        "} // namespace bny::weights",
        "",
    ]
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines))


def _log_export_summary(
    onnx_path, layers, budget, diffs, parity, sample_count, out_header
):
    parameters, multiply_accumulates, fp32_bytes, int8_bytes, estimated_scalar_ms = (
        budget
    )
    log.info("=== ESP32-S31 Policy Export (%s) ===", onnx_path)
    observation_dim = layers[0][0].shape[1]
    log.info(
        "Dims          : obs=%s (history=%s), act=%s, layers=%s",
        observation_dim,
        observation_dim // OBS_DIM,
        layers[-1][0].shape[0],
        [weights.shape for weights, _bias in layers],
    )
    log.info("Params / MACs : %s params, %s MACs", parameters, multiply_accumulates)
    log.info(
        "SRAM Weights  : FP32 %.1f KB -> INT8 %.1f KB (+ 1.4 KB scratch inside 512 KB HP SRAM)",
        fp32_bytes / 1024,
        int8_bytes / 1024,
    )
    log.info(
        "320MHz Budget : ~%.2f ms scalar worst-case (estimate) vs 20.0 ms (50 Hz) period",
        estimated_scalar_ms,
    )
    for name, (max_diff, mean_diff) in diffs.items():
        log.info(
            "Rollout Parity: %s max_abs_diff=%.5f, mean_abs_diff=%.5f (%s real obs)",
            name,
            max_diff,
            mean_diff,
            sample_count,
        )
    log.info(
        "MuJoCo Parity : %s",
        ", ".join(
            f"{skill}: {row['f32']['surv_pct']}%/{row['i8']['surv_pct']}%"
            for skill, row in parity.items()
        ),
    )
    log.info(
        "Wrote header  : %s (%.1f KB source)",
        out_header,
        Path(out_header).stat().st_size / 1024,
    )


def export_esp32(onnx_path, out_header, episodes=5, dr_scale=0.0):
    layers = _extract_layers(onnx_path)
    input_offset = _calibration_offset(onnx_path, dr_scale=dr_scale)
    input_scale, quantized_layers = _quantize_factored(layers, input_offset)
    observation_dim = layers[0][0].shape[1]
    action_dim = layers[-1][0].shape[0]

    mujoco_parity, observation_samples = _eval_mujoco_parity(
        onnx_path,
        input_scale,
        input_offset,
        quantized_layers,
        episodes=episodes,
        dr_scale=dr_scale,
    )
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    diffs = {
        name: _output_differences(
            session,
            input_scale,
            input_offset,
            quantized_layers,
            observation_samples,
            pie=pie,
        )
        for name, pie in (("pie", True), ("weights-only", False))
    }
    max_diff, mean_diff = diffs["pie"]
    budget = _budget_estimate(layers, input_scale, quantized_layers)
    parameters, multiply_accumulates, fp32_bytes, int8_bytes, estimated_scalar_ms = (
        budget
    )

    env = BunnyEnv(xml=HERE / "bunny.xml", seed=0, randomize=False, task="stand")
    write_header(
        out_header,
        input_scale,
        input_offset,
        quantized_layers,
        observation_dim,
        action_dim,
        env.q0,
    )
    _log_export_summary(
        onnx_path,
        layers,
        budget,
        diffs,
        mujoco_parity,
        len(observation_samples),
        out_header,
    )

    summary = {
        "obs_dim": int(observation_dim),
        "act_dim": int(action_dim),
        "params": int(parameters),
        "macs": int(multiply_accumulates),
        "f32_kb": round(fp32_bytes / 1024.0, 2),
        "i8_kb": round(int8_bytes / 1024.0, 2),
        "est_ms_scalar_320mhz": round(estimated_scalar_ms, 3),
        "max_abs_diff": round(max_diff, 5),
        "mean_abs_diff": round(mean_diff, 5),
        "mujoco_parity": mujoco_parity,
    }
    Path(out_header).with_suffix(".json").write_text(
        json.dumps(summary, indent=2) + "\n"
    )
    return summary


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("onnx", type=str)
    parser.add_argument(
        "--out",
        type=str,
        default=str(HERE / "runs" / "bunny" / "bny_policy_weights.hpp"),
    )
    parser.add_argument("--episodes", type=int, default=5)
    parser.add_argument("--dr-scale", type=float, default=0.0)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    export_esp32(args.onnx, args.out, episodes=args.episodes, dr_scale=args.dr_scale)


if __name__ == "__main__":
    main()
