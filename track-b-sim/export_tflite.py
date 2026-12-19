#!/usr/bin/env python3
"""Export the trained B.U.N.N.Y. ONNX policy to an INT8 TFLite model for the fw-idf bench (D66/O37).

Transplants the ONNX Gemm weights 1:1 into an equivalent Keras MLP (ELU hidden, Tanh out),
verifies float parity against the ONNX runtime, then converts FULLY_INT8 (int8 in/out).
Writes: runs/bunny/policy.tflite + track-c-hw-fw/fw-idf/main/bny_model_tflm.h (both generated).

Requires TensorFlow (not in requirements.txt; macOS: `uv pip install --python .venv/bin/python tensorflow`).
The representative dataset is sim-collected by default: the ONNX policy is rolled out in
MuJoCo (BunnyEnv + ObsStack) across all six skills with per-episode constant commands and
moderate domain randomization, and evenly subsampled stacked observations calibrate the
quantization ranges. `--representative noise` keeps the previous synthetic-normal fallback.
`bunny.xml` (next to this script) must exist for sim mode; generate it with
`gen_mjcf.py` if missing.
"""

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import onnx
import onnxruntime as ort
from onnx import numpy_helper

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def extract_layers(onnx_path):
    """(W[in,out], b) per Gemm node, in graph order (same reading as export_esp32.py)."""
    m = onnx.load(str(onnx_path))
    inits = {
        t.name: numpy_helper.to_array(t).astype(np.float32) for t in m.graph.initializer
    }
    layers = []
    for node in m.graph.node:
        if node.op_type == "Gemm":
            layers.append((inits[node.input[1]], inits[node.input[2]]))
    return layers


def build_keras(layers):
    from tensorflow import keras  # ty: ignore[missing-module-member] (TF resolves keras dynamically)

    acts = ["elu"] * (len(layers) - 1) + ["tanh"]
    model = keras.Sequential([keras.layers.Input(shape=(layers[0][0].shape[0],))])
    for (W, b), act in zip(layers, acts, strict=True):
        d = keras.layers.Dense(W.shape[1], activation=act)
        model.add(d)
        d.set_weights([W, b])
    return model


_SIM_TASKS = ("stand", "squat", "walk", "turn", "bounce", "run")
_SIM_EPISODE_S = 8.0  # at the 50 Hz policy rate -> 400 steps per episode
_SIM_TARGET_CANDIDATES = 12000
_SIM_YIELD_SAMPLES = 3000
_SIM_MAX_ROUNDS = 12  # ceiling (72 episodes) if episodes fall early
_SIM_DR_SCALE = 0.5


def _apply_episode_command(env: Any, task: str, rng: np.random.Generator) -> None:
    """Set one constant, task-appropriate command for an episode.

    Ranges mirror BunnyEnv._sample_command (the training/eval ranges), widened
    slightly at the edges for calibration coverage. `freq=None` lets
    set_command derive the gait frequency (walk/run schedules).
    """
    if task == "stand":
        env.set_command(0.0, 0.0, 0.0, 0.0, 0.0, freq=0.0, reset_heading=True)
    elif task == "squat":
        dh = 0.0 if rng.random() < 0.20 else float(rng.uniform(-0.055, -0.012))
        env.set_command(0.0, 0.0, 0.0, dh, 0.0, freq=0.0, reset_heading=True)
    elif task == "walk":
        env.set_command(
            float(rng.uniform(0.12, 0.28)),
            float(rng.uniform(-0.05, 0.05)),
            float(rng.uniform(-0.35, 0.35)),
            reset_heading=True,
        )
    elif task == "turn":
        sign = 1.0 if rng.random() < 0.5 else -1.0
        env.set_command(
            0.0,
            0.0,
            float(sign * rng.uniform(0.30, 1.05)),
            freq=0.90,
            reset_heading=True,
        )
    elif task == "bounce":
        env.set_command(
            0.0,
            0.0,
            0.0,
            0.0,
            float(rng.uniform(0.020, 0.035)),
            freq=1.5,
            reset_heading=True,
        )
    else:  # run
        env.set_command(
            float(rng.uniform(0.32, 0.55)),
            float(rng.uniform(-0.07, 0.07)),
            float(rng.uniform(-0.30, 0.30)),
            reset_heading=True,
        )


def _collect_sim_samples(onnx_path: Path, input_dim: int, seed: int) -> np.ndarray:
    """Roll the ONNX policy in MuJoCo; return stacked obs rows (newest-first).

    One env per task, reused across rounds; each episode gets a constant
    command via _apply_episode_command and no auto command resampling, so
    every stacked sample carries that episode's command. Collected samples
    are evenly subsampled to _SIM_YIELD_SAMPLES.
    """
    xml = HERE / "bunny.xml"
    if not xml.exists():
        raise SystemExit(
            f"sim representative data needs {xml}, which is missing; "
            "generate it first: .venv/bin/python track-b-sim/gen_mjcf.py"
        )
    from bunny_env import OBS_DIM, BunnyEnv, ObsStack

    if input_dim % OBS_DIM:
        raise SystemExit(
            f"input dim {input_dim} is not a multiple of OBS_DIM {OBS_DIM}"
        )
    history = input_dim // OBS_DIM
    max_steps = int(_SIM_EPISODE_S * 50)
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    rng_cmd = np.random.default_rng(seed + 101)
    envs = {
        task: BunnyEnv(
            xml=xml,
            seed=seed + 1000 * idx,
            max_s=_SIM_EPISODE_S,
            randomize=True,
            task=task,
            dr_scale=_SIM_DR_SCALE,
        )
        for idx, task in enumerate(_SIM_TASKS)
    }
    samples: list[np.ndarray] = []
    episodes = 0
    for _round in range(_SIM_MAX_ROUNDS):
        if len(samples) >= _SIM_TARGET_CANDIDATES:
            break
        for task in _SIM_TASKS:
            env = envs[task]
            env.reset()
            _apply_episode_command(env, task, rng_cmd)
            episodes += 1
            stack = ObsStack(history, OBS_DIM)
            # Refresh obs after overriding the reset-sampled command, so the
            # stacked sample carries this episode's command throughout.
            obs = stack.reset(env._obs())
            samples.append(obs.copy())
            for _step in range(max_steps):
                act = np.asarray(
                    sess.run(["action"], {"obs": obs[None, :]})[0], dtype=np.float32
                )[0]
                raw, _rew, done, _info = env.step(act, auto_cmd=False)
                obs = stack.push(raw)
                samples.append(obs.copy())
                if done:
                    break
            if len(samples) >= _SIM_TARGET_CANDIDATES:
                break
    if len(samples) < 2000:
        raise SystemExit(
            f"sim collection yielded only {len(samples)} stacked obs (< 2000); "
            "check the policy/MJCF before recalibrating"
        )
    collected = np.stack(samples).astype(np.float32)
    if len(collected) > _SIM_YIELD_SAMPLES:
        idx = np.linspace(0, len(collected) - 1, _SIM_YIELD_SAMPLES).round().astype(int)
        collected = collected[idx]
    print(
        f"sim representative: collected {len(samples)} stacked obs, "
        f"yielding {len(collected)} (tasks={_SIM_TASKS}, episodes={episodes}, "
        f"dr_scale={_SIM_DR_SCALE}, max_steps/ep={max_steps})"
    )
    return collected


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("onnx", type=Path, help="trained policy.onnx")
    p.add_argument("--out-tflite", type=Path, default=HERE / "runs/bunny/policy.tflite")
    p.add_argument(
        "--out-header",
        type=Path,
        default=ROOT / "track-c-hw-fw/fw-idf/main/bny_model_tflm.h",
    )
    p.add_argument("--seed", type=int, default=7)
    p.add_argument(
        "--io",
        choices=("int8", "float"),
        default="int8",
        help="inference IO types: int8 (fully quantized edges) or float (float in/out, int8 internals)",
    )
    p.add_argument(
        "--representative",
        choices=("sim", "noise"),
        default="sim",
        help="calibration data: MuJoCo rollouts (sim, default) or synthetic noise (noise)",
    )
    args = p.parse_args()

    layers = extract_layers(args.onnx)
    dims = [layers[0][0].shape[0]] + [W.shape[1] for W, _ in layers]
    print(f"dims: {dims}")

    rng = np.random.default_rng(args.seed)
    probe = rng.standard_normal((64, dims[0]), dtype=np.float32).astype(np.float32)

    model = build_keras(layers)
    tf_out = model(probe, training=False).numpy()
    sess = ort.InferenceSession(str(args.onnx), providers=["CPUExecutionProvider"])
    ort_out = np.vstack(
        [
            np.asarray(sess.run(["action"], {"obs": x[None, :]})[0], dtype=np.float32)[
                0
            ]
            for x in probe
        ]
    )
    max_diff = float(np.max(np.abs(tf_out - ort_out)))
    print(f"TF vs ONNX float parity: max_abs_diff={max_diff:.3e}")
    if max_diff > 1e-4:
        raise SystemExit("weight transplant mismatch - aborting conversion")

    sim_samples = (
        _collect_sim_samples(args.onnx, dims[0], args.seed)
        if args.representative == "sim"
        else None
    )
    rep_count = len(sim_samples) if sim_samples is not None else 1000

    def representative():
        if sim_samples is not None:
            for x in sim_samples:
                yield [x[None, :].astype(np.float32)]
            return
        r = np.random.default_rng(args.seed + 1)
        for _ in range(1000):
            x = np.clip(r.standard_normal((1, dims[0])) * 1.5, -4.0, 4.0).astype(
                np.float32
            )
            yield [x]

    import tensorflow as tf

    conv = tf.lite.TFLiteConverter.from_keras_model(model)
    conv.optimizations = [tf.lite.Optimize.DEFAULT]
    conv.representative_dataset = representative
    conv.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    io_type = tf.int8 if args.io == "int8" else tf.float32
    conv.inference_input_type = io_type
    conv.inference_output_type = io_type
    tflite = conv.convert()
    args.out_tflite.parent.mkdir(parents=True, exist_ok=True)
    args.out_tflite.write_bytes(tflite)
    print(f"tflite: {len(tflite)} B -> {args.out_tflite}")

    rep_desc = (
        f"sim-collected MuJoCo obs (dr_scale={_SIM_DR_SCALE}, seed={args.seed}, "
        f"n={rep_count})"
        if args.representative == "sim"
        else "synthetic normal noise fallback (n=1000)"
    )
    lines = [
        "/* Auto-generated by track-b-sim/export_tflite.py - do not hand-edit.",
        f" * TFLite actor (FULLY_INT8 internals, {args.io} in/out [1,135]->[1,10]) for the fw-idf bench.",
        f" * Representative data: {rep_desc}.",
        " * Regenerate: .venv/bin/python track-b-sim/export_tflite.py track-b-sim/runs/bunny/policy.onnx",
        " */",
        "#pragma once",
        "#include <cstddef>",
        "#include <cstdint>",
        "",
        f"static const uint8_t kBunnyPolicyTflm[{len(tflite)}] = {{",
    ]
    for i in range(0, len(tflite), 16):
        lines.append("    " + ", ".join(str(b) for b in tflite[i : i + 16]) + ",")
    lines.append("};")
    lines.append(f"static constexpr std::size_t kBunnyPolicyTflmLen = {len(tflite)};")
    args.out_header.write_text("\n".join(lines) + "\n")
    print(f"header: {args.out_header} ({args.out_header.stat().st_size} B)")

    meta = {
        "dims": dims,
        "tflite_bytes": len(tflite),
        "tf_onnx_max_diff": max_diff,
        "representative": args.representative,
        "representative_samples": rep_count,
        "io": args.io,
    }
    args.out_header.with_suffix(".json").write_text(json.dumps(meta, indent=2) + "\n")
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
