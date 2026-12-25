#!/usr/bin/env python3
"""Mac-native asymmetric PPO trainer for B.U.N.N.Y. (parallel CPU MuJoCo + PyTorch).

Actor:  [45, 128, 128, 64, 10] ELU hidden, Tanh output (exported to ONNX).
Critic: [58, 256, 256, 128, 1] ELU hidden, privileged obs (never exported).
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import subprocess
import time
from pathlib import Path

import numpy as np
import torch
from bunny_env import (
    ACT_DIM,
    OBS_DIM,
    PRIV_DIM,
    TASKS,
    BunnyEnv,
    ObsStack,
    load_reward_config,
)
from export_onnx import export_mlp
from terrain import TERRAIN_MODES
from torch import nn
from torch.distributions import Normal
from walk_gen import POLICY

HERE = Path(__file__).resolve().parent


def _worker(
    conn,
    xml_path,
    seed,
    task,
    dr_scale,
    dr_mask,
    history,
    max_s,
    reward_config,
    terrain,
    terrain_level,
):
    env = BunnyEnv(
        xml=xml_path,
        seed=seed,
        max_s=max_s,
        randomize=dr_scale > 0,
        task=task,
        dr_scale=dr_scale,
        dr_mask=dr_mask,
        reward_config=reward_config,
        terrain=terrain,
        terrain_level=terrain_level,
    )
    stack = ObsStack(history, OBS_DIM)
    while True:
        cmd, data = conn.recv()
        if cmd == "set_terrain":
            t_mode, t_lvl = data
            env.set_terrain(t_mode, t_lvl)
        elif cmd == "reset":
            raw = env.reset()
            o = stack.reset(raw)
            p = np.concatenate([env.privileged_obs(raw), o[OBS_DIM:]]).astype(
                np.float32
            )
            conn.send((o, p))
        elif cmd == "step":
            raw, r, done, info = env.step(data)
            term = bool(info.get("terminated", done))
            if done:
                trunc_priv = (
                    np.concatenate(
                        [env.privileged_obs(raw), stack.push(raw)[OBS_DIM:]]
                    ).astype(np.float32)
                    if not term
                    else None
                )
                raw = env.reset()
                o = stack.reset(raw)
            else:
                trunc_priv = None
                o = stack.push(raw)
            p = np.concatenate([env.privileged_obs(raw), o[OBS_DIM:]]).astype(
                np.float32
            )
            conn.send(
                (
                    o,
                    p,
                    float(r),
                    bool(done),
                    term,
                    trunc_priv,
                    info["lin_vel_err"],
                    info["height_err"],
                    info["torque_peak"],
                )
            )
        elif cmd == "close":
            conn.close()
            break


class VecBunnyEnv:
    def __init__(
        self,
        num_envs,
        xml_path,
        seed,
        task,
        dr_scale,
        dr_mask=None,
        history=POLICY["history"],
        max_s=20.0,
        reward_config=None,
        terrain="flat",
        terrain_level=0.0,
    ):
        ctx = mp.get_context("spawn")
        self.conns, self.procs = [], []
        for i in range(num_envs):
            parent, child = ctx.Pipe()
            p = ctx.Process(
                target=_worker,
                args=(
                    child,
                    str(xml_path),
                    seed + i * 101,
                    task,
                    dr_scale,
                    dr_mask,
                    history,
                    max_s,
                    reward_config,
                    terrain,
                    terrain_level,
                ),
                daemon=True,
            )
            p.start()
            child.close()
            self.conns.append(parent)
            self.procs.append(p)
        self.num_envs = num_envs

    def set_terrain(self, terrain: str, level: float, spread: bool = False) -> None:
        n = max(1, len(self.conns))
        for i, c in enumerate(self.conns):
            lvl_i = (
                float(level) * (0.35 + 0.65 * (i / max(1, n - 1)))
                if (spread and n > 1)
                else float(level)
            )
            c.send(("set_terrain", (terrain, lvl_i)))

    def reset(self):
        for c in self.conns:
            c.send(("reset", None))
        res = [c.recv() for c in self.conns]
        return np.stack([r[0] for r in res]), np.stack([r[1] for r in res])

    def step(self, actions):
        for c, a in zip(self.conns, actions):
            c.send(("step", a))
        res = [c.recv() for c in self.conns]
        obs = np.stack([r[0] for r in res])
        priv = np.stack([r[1] for r in res])
        rew = np.array([r[2] for r in res], dtype=np.float32)
        done = np.array([r[3] for r in res], dtype=bool)
        term = np.array([r[4] for r in res], dtype=bool)
        trunc_priv = [r[5] for r in res]
        metrics = np.array([[r[6], r[7], r[8]] for r in res], dtype=np.float32)
        return obs, priv, rew, done, term, trunc_priv, metrics

    def close(self):
        for c in self.conns:
            c.send(("close", None))
        for p in self.procs:
            p.join(timeout=2)


class RunningRMS:
    def __init__(self, shape):
        self.mean = np.zeros(shape, dtype=np.float64)
        self.var = np.ones(shape, dtype=np.float64)
        self.count = 1e-4

    def update(self, x):
        x = np.asarray(x, dtype=np.float64)
        b_mean = x.mean(axis=0)
        b_var = x.var(axis=0)
        b_n = x.shape[0]
        delta = b_mean - self.mean
        tot = self.count + b_n
        self.mean = self.mean + delta * b_n / tot
        m_a = self.var * self.count
        m_b = b_var * b_n
        M2 = m_a + m_b + (delta**2) * self.count * b_n / tot
        self.var = M2 / tot
        self.count = tot

    def params(self):
        active = self.var > 1e-6
        inv_std = np.where(active, 1.0 / np.sqrt(self.var + 1e-8), 1.0)
        mean = np.where(active, self.mean, 0.0)
        return mean.astype(np.float32), inv_std.astype(np.float32)

    def normalize(self, x):
        mean, inv_std = self.params()
        return np.clip((x - mean) * inv_std, -10.0, 10.0).astype(np.float32)


def _build_mirror_tables(history):
    """Exact sagittal Y -> -Y reflection permutation & signs for 45-dim*history obs and 10-dim actions."""
    leg_sign = [-1.0, -1.0, 1.0, 1.0, 1.0]
    perm45 = list(range(OBS_DIM))
    for base in (9, 19, 29):  # q_meas, qd_meas, last_act
        perm45[base : base + 5] = list(range(base + 5, base + 10))
        perm45[base + 5 : base + 10] = list(range(base, base + 5))
    sign45 = (
        [1.0, -1.0, 1.0]  # g_meas
        + [-1.0, 1.0, -1.0]  # gyro_meas
        + [1.0, -1.0, -1.0]  # cmd (vx, vy, wz)
        + leg_sign * 2  # q_meas
        + leg_sign * 2  # qd_meas
        + leg_sign * 2  # last_act
        + [1.0, 1.0]  # sin/cos phase flipped dynamically only for anti-phase skills
        + [1.0, 1.0, 1.0, 1.0]  # cmd_dh, cmd_bounce, 0, 0
    )
    obs_perm = np.array(
        [f * OBS_DIM + p for f in range(history) for p in perm45], dtype=np.int64
    )
    obs_sign = np.array(sign45 * history, dtype=np.float32)
    act_perm = np.array([5, 6, 7, 8, 9, 0, 1, 2, 3, 4], dtype=np.int64)
    act_sign = np.array(leg_sign * 2, dtype=np.float32)
    return obs_perm, obs_sign, act_perm, act_sign


def _mirror_obs_np(obs_raw, obs_perm, obs_sign, history):
    xm = obs_raw[:, obs_perm] * obs_sign
    for f in range(history):
        off = f * OBS_DIM
        anti = (
            (np.abs(obs_raw[:, off + 6]) > 0.03)
            | (np.abs(obs_raw[:, off + 7]) > 0.03)
            | (np.abs(obs_raw[:, off + 8]) > 0.05)
        ) & (obs_raw[:, off + 42] <= 0.005)
        if np.any(anti):
            xm[anti, off + 39] *= -1.0
            xm[anti, off + 40] *= -1.0
    return xm


def _mirror_obs_norm_torch(
    obs_norm, obs_perm_t, obs_sign_t, mean_t, inv_std_t, history
):
    raw = obs_norm / inv_std_t + mean_t
    xm = raw[:, obs_perm_t] * obs_sign_t
    for f in range(history):
        off = f * OBS_DIM
        anti = (
            (raw[:, off + 6].abs() > 0.03)
            | (raw[:, off + 7].abs() > 0.03)
            | (raw[:, off + 8].abs() > 0.05)
        ) & (raw[:, off + 42] <= 0.005)
        if torch.any(anti):
            xm[anti, off + 39] = -xm[anti, off + 39]
            xm[anti, off + 40] = -xm[anti, off + 40]
    return (xm - mean_t) * inv_std_t


def _ortho_init(layer, gain=1.0):
    nn.init.orthogonal_(layer.weight, gain=gain)
    nn.init.zeros_(layer.bias)
    return layer


class AsymmetricAC(nn.Module):
    def __init__(self, obs_dim=OBS_DIM, priv_dim=PRIV_DIM, actor_hidden=(128, 128, 64)):
        super().__init__()
        h0, h1, h2 = actor_hidden
        self.actor = nn.Sequential(
            _ortho_init(nn.Linear(obs_dim, h0), np.sqrt(2)),
            nn.ELU(),
            _ortho_init(nn.Linear(h0, h1), np.sqrt(2)),
            nn.ELU(),
            _ortho_init(nn.Linear(h1, h2), np.sqrt(2)),
            nn.ELU(),
            _ortho_init(nn.Linear(h2, ACT_DIM), 0.01),
        )
        self.log_std = nn.Parameter(torch.full((ACT_DIM,), -1.0))
        self.critic = nn.Sequential(
            _ortho_init(nn.Linear(priv_dim, 256), np.sqrt(2)),
            nn.ELU(),
            _ortho_init(nn.Linear(256, 256), np.sqrt(2)),
            nn.ELU(),
            _ortho_init(nn.Linear(256, 128), np.sqrt(2)),
            nn.ELU(),
            _ortho_init(nn.Linear(128, 1), 1.0),
        )

    def act(self, obs, priv):
        mu = torch.tanh(self.actor(obs))
        std = torch.exp(self.log_std.clamp(-4.0, 0.5))
        dist = Normal(mu, std)
        a = dist.sample()
        return a, dist.log_prob(a).sum(-1), self.critic(priv).squeeze(-1)

    def evaluate(self, obs, priv, act):
        mu = torch.tanh(self.actor(obs))
        std = torch.exp(self.log_std.clamp(-4.0, 0.5))
        dist = Normal(mu, std)
        return (
            dist.log_prob(act).sum(-1),
            dist.entropy().sum(-1),
            self.critic(priv).squeeze(-1),
        )


def export_actor_onnx(model, obs_rms, out_path, obs_dim=OBS_DIM):
    import onnxruntime as ort

    linears = [m for m in model.actor if isinstance(m, nn.Linear)]
    layers = [
        (l.weight.detach().cpu().numpy().T.copy(), l.bias.detach().cpu().numpy().copy())
        for l in linears
    ]
    mean, inv_std = obs_rms.params()
    W0, b0 = layers[0]
    layers[0] = (
        (inv_std[:, None] * W0).astype(np.float32),
        (b0 - (mean * inv_std) @ W0).astype(np.float32),
    )
    export_mlp(layers, str(out_path), obs_dim=obs_dim)

    size_kb = out_path.stat().st_size / 1024.0
    req = json.loads((HERE.parent / "config" / "requirements.json").read_text())
    max_kb = req["policy"]["onnx_max_kb"]
    if size_kb >= max_kb:
        raise RuntimeError(f"ONNX size {size_kb:.1f} KB >= limit {max_kb} KB")

    sess = ort.InferenceSession(str(out_path), providers=["CPUExecutionProvider"])
    x_raw = np.random.default_rng(42).normal(0, 0.5, (1, obs_dim)).astype(np.float32)
    ort_out = sess.run(["action"], {"obs": x_raw})[0]
    with torch.no_grad():
        x_norm = torch.from_numpy((x_raw - mean) * inv_std)
        pt_out = torch.tanh(model.actor(x_norm)).numpy()
    diff = float(np.max(np.abs(ort_out - pt_out)))
    if diff > 1e-4:
        raise RuntimeError(f"ONNX vs PyTorch mismatch: max abs diff {diff:.2e}")
    return size_kb, diff


def _git_hash():
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"], cwd=HERE.parent, text=True
        ).strip()
    except (subprocess.SubprocessError, OSError):
        return "unknown"


GAMMA, GAE_LAMBDA, CLIP_EPS = 0.99, 0.95, 0.2
CURRICULUM_MIN_LEVEL = 0.30


class Mirror:
    """L/R reflection tables (numpy + torch) for the symmetry loss."""

    def __init__(self, history):
        self.history = history
        self.obs_perm, self.obs_sign, act_perm, act_sign = _build_mirror_tables(history)
        self.obs_perm_t = torch.from_numpy(self.obs_perm)
        self.obs_sign_t = torch.from_numpy(self.obs_sign)
        self.act_perm_t = torch.from_numpy(act_perm)
        self.act_sign_t = torch.from_numpy(act_sign)

    def obs(self, raw):
        return _mirror_obs_np(raw, self.obs_perm, self.obs_sign, self.history)

    def symmetrize_rms(self, rms):
        rms.mean = 0.5 * (rms.mean + self.obs(rms.mean[None, :])[0])
        rms.var = 0.5 * (rms.var + rms.var[self.obs_perm])


class Rollout:
    """T x N transition buffers plus running episode statistics."""

    def __init__(self, T, N, obs_dim, priv_dim):
        self.T, self.N = T, N
        self.obs = np.zeros((T, N, obs_dim), dtype=np.float32)
        self.priv = np.zeros((T, N, priv_dim), dtype=np.float32)
        self.act = np.zeros((T, N, ACT_DIM), dtype=np.float32)
        self.logp = np.zeros((T, N), dtype=np.float32)
        self.rew = np.zeros((T, N), dtype=np.float32)
        self.val = np.zeros((T, N), dtype=np.float32)
        self.term = np.zeros((T, N), dtype=np.float32)
        self.ep_ret = np.zeros(N, dtype=np.float64)
        self.ep_len = np.zeros(N, dtype=np.int32)
        self.recent_rets, self.recent_lens, self.recent_terms = [], [], []

    def collect(self, vec, ac, obs_rms, priv_rms, obs, priv, mirror):
        """Run T steps; returns (obs, priv, per-step metrics). Observation RMS updates include mirrored obs."""
        step_metrics = []
        for t in range(self.T):
            obs_rms.update(
                obs
                if mirror is None
                else np.concatenate([obs, mirror.obs(obs)], axis=0)
            )
            priv_rms.update(priv)
            o_n = obs_rms.normalize(obs)
            p_n = priv_rms.normalize(priv)
            self.obs[t], self.priv[t] = o_n, p_n

            with torch.no_grad():
                a_t, lp_t, v_t = ac.act(torch.from_numpy(o_n), torch.from_numpy(p_n))
            a_np = a_t.numpy()
            self.act[t] = a_np
            self.logp[t] = lp_t.numpy()
            self.val[t] = v_t.numpy()

            next_obs, next_priv, rew, done, term, trunc_priv, metrics = vec.step(
                np.clip(a_np, -1.0, 1.0)
            )
            step_metrics.append(metrics)

            rew_boot = rew.copy()
            for i in range(self.N):
                if trunc_priv[i] is not None:
                    with torch.no_grad():
                        tp_n = priv_rms.normalize(trunc_priv[i][None, :])
                        v_trunc = float(ac.critic(torch.from_numpy(tp_n)).item())
                    rew_boot[i] += GAMMA * v_trunc
            self.rew[t] = rew_boot
            self.term[t] = term.astype(np.float32)

            self.ep_ret += rew
            self.ep_len += 1
            for i in range(self.N):
                if done[i]:
                    self.recent_rets.append(float(self.ep_ret[i]))
                    self.recent_lens.append(int(self.ep_len[i]))
                    self.recent_terms.append(1.0 if term[i] else 0.0)
                    self.ep_ret[i] = 0.0
                    self.ep_len[i] = 0
            obs, priv = next_obs, next_priv
        return obs, priv, step_metrics

    def advantages(self, last_v):
        adv = np.zeros((self.T, self.N), dtype=np.float32)
        gae = np.zeros(self.N, dtype=np.float32)
        for t in reversed(range(self.T)):
            nxt_v = last_v if t == self.T - 1 else self.val[t + 1]
            non_term = 1.0 - self.term[t]
            delta = self.rew[t] + GAMMA * nxt_v * non_term - self.val[t]
            gae = delta + GAMMA * GAE_LAMBDA * non_term * gae
            adv[t] = gae
        return adv, adv + self.val


def _init_terrain_level(args):
    if args.terrain == "flat":
        return 0.0
    return CURRICULUM_MIN_LEVEL if args.terrain_curriculum else args.terrain_level


def _write_run_meta(args, out_dir, obs_dim, priv_dim, terrain_level, reward_cfg):
    cfg = json.loads((HERE.parent / "config" / "bunny.json").read_text())
    meta = {
        "git_hash": _git_hash(),
        "config_revision": cfg["revision"],
        "seed": args.seed,
        "task": args.task,
        "terrain": args.terrain,
        "terrain_level": terrain_level,
        "terrain_curriculum": args.terrain_curriculum,
        "dr_scale": args.dr_scale,
        "dr_mask": args.dr_mask,
        "history": args.history,
        "obs_dim": obs_dim,
        "priv_dim": priv_dim,
        "num_envs": args.num_envs,
        "total_steps": args.total_steps,
        "n_steps": args.n_steps,
        "lr": args.lr,
        "resume": args.resume,
        "reward_config_path": args.reward_config,
        "reward_config": reward_cfg,
    }
    (out_dir / "run_meta.json").write_text(json.dumps(meta, indent=2) + "\n")


def _actor_hidden(args):
    if args.actor_hidden:
        return tuple(int(x) for x in args.actor_hidden.split(","))
    return (128, 96, 64) if args.history >= 5 else (128, 128, 64)


def _build_model(args, obs_dim, priv_dim, actor_hidden):
    """Policy plus observation normalizers; warm-starts from --resume (actor only if the critic shape changed)."""
    ac = AsymmetricAC(obs_dim=obs_dim, priv_dim=priv_dim, actor_hidden=actor_hidden)
    obs_rms = RunningRMS(obs_dim)
    priv_rms = RunningRMS(priv_dim)
    if not args.resume:
        return ac, obs_rms, priv_rms
    ckpt = torch.load(args.resume, map_location="cpu", weights_only=False)
    sd = ckpt["model"]
    if sd["critic.0.weight"].shape == ac.state_dict()["critic.0.weight"].shape:
        ac.load_state_dict(sd)
        priv_rms = ckpt["priv_rms"]
    else:
        actor_sd = {k: v for k, v in sd.items() if not k.startswith("critic.")}
        ac.load_state_dict(actor_sd, strict=False)
        print(f"warm-started actor from {args.resume} (fresh {priv_dim}-D critic)")
    with torch.no_grad():
        if args.init_std is not None:
            ac.log_std.fill_(math.log(args.init_std))
        else:
            ac.log_std.clamp_(min=math.log(0.08 if args.terrain != "flat" else 0.06))
    print(
        f"resumed weights from {args.resume} (std {ac.log_std.exp().mean().item():.3f})"
    )
    return ac, ckpt["obs_rms"], priv_rms


def _ppo_update(args, ac, opt, roll, adv, ret, obs_rms, mirror, ent_coef):
    batch = roll.T * roll.N
    b_obs = torch.from_numpy(roll.obs.reshape(batch, -1))
    b_priv = torch.from_numpy(roll.priv.reshape(batch, -1))
    b_act = torch.from_numpy(roll.act.reshape(batch, ACT_DIM))
    b_logp = torch.from_numpy(roll.logp.reshape(batch))
    b_adv = torch.from_numpy(adv.reshape(batch))
    b_ret = torch.from_numpy(ret.reshape(batch))
    b_val = torch.from_numpy(roll.val.reshape(batch))
    b_adv = (b_adv - b_adv.mean()) / (b_adv.std() + 1e-8)

    idx = np.arange(batch)
    rms_m_np, rms_s_np = obs_rms.params()
    mean_t = torch.from_numpy(rms_m_np)
    inv_std_t = torch.from_numpy(rms_s_np)
    for _ in range(args.epochs):
        np.random.shuffle(idx)
        for s in range(0, batch, args.minibatch):
            mb = idx[s : s + args.minibatch]
            new_lp, ent, v_pred = ac.evaluate(b_obs[mb], b_priv[mb], b_act[mb])
            ratio = torch.exp(new_lp - b_logp[mb])
            pg1 = -b_adv[mb] * ratio
            pg2 = -b_adv[mb] * torch.clamp(ratio, 1.0 - CLIP_EPS, 1.0 + CLIP_EPS)
            pg_loss = torch.max(pg1, pg2).mean()
            v_clip = b_val[mb] + torch.clamp(v_pred - b_val[mb], -CLIP_EPS, CLIP_EPS)
            v_loss = (
                0.5
                * torch.max((v_pred - b_ret[mb]) ** 2, (v_clip - b_ret[mb]) ** 2).mean()
            )
            loss = pg_loss + 0.5 * v_loss - ent_coef * ent.mean()
            if mirror is not None:
                mu_orig = torch.tanh(ac.actor(b_obs[mb]))
                obs_m = _mirror_obs_norm_torch(
                    b_obs[mb],
                    mirror.obs_perm_t,
                    mirror.obs_sign_t,
                    mean_t,
                    inv_std_t,
                    mirror.history,
                )
                mu_mirr = torch.tanh(ac.actor(obs_m))
                mu_mirr_back = mu_mirr[:, mirror.act_perm_t] * mirror.act_sign_t
                loss = loss + args.sym_coef * ((mu_orig - mu_mirr_back) ** 2).mean()

            opt.zero_grad()
            loss.backward()
            nn.utils.clip_grad_norm_(ac.parameters(), 0.5)
            opt.step()


def _terrain_curriculum_step(args, vec, roll, level, mean_len):
    """Raise the terrain level on high survival, lower it on collapse; returns the new level."""
    surv = 1.0 - float(np.mean(roll.recent_terms[-24:]))
    new_lvl = level
    if (surv >= 0.65 or mean_len >= 550.0) and level < 1.0:
        new_lvl = min(1.0, round(level + 0.15, 2))
    elif surv < 0.20 and mean_len < 200.0 and level > CURRICULUM_MIN_LEVEL:
        new_lvl = max(CURRICULUM_MIN_LEVEL, round(level - 0.05, 2))
    if new_lvl != level:
        vec.set_terrain(args.terrain, new_lvl, spread=True)
        roll.recent_terms.clear()
        print(
            f"  [curriculum] terrain={args.terrain} level -> {new_lvl:.2f} (surv {surv * 100:.0f}%, len {mean_len:.0f})"
        )
    return new_lvl


def _save_checkpoint(path, ac, obs_rms, priv_rms):
    torch.save(
        {"model": ac.state_dict(), "obs_rms": obs_rms, "priv_rms": priv_rms}, path
    )


def _export_policies(out_dir, ac, obs_rms, obs_dim, priv_dim, actor_hidden):
    size_kb, diff = export_actor_onnx(
        ac, obs_rms, out_dir / "policy.onnx", obs_dim=obs_dim
    )
    if (out_dir / "best.pt").exists():
        best_ckpt = torch.load(
            out_dir / "best.pt", map_location="cpu", weights_only=False
        )
        best_ac = AsymmetricAC(
            obs_dim=obs_dim, priv_dim=priv_dim, actor_hidden=actor_hidden
        )
        best_ac.load_state_dict(best_ckpt["model"])
        export_actor_onnx(
            best_ac,
            best_ckpt["obs_rms"],
            out_dir / "best_policy.onnx",
            obs_dim=obs_dim,
        )
    print(
        f"saved {out_dir / 'policy.onnx'} ({size_kb:.1f} KB, ORT max diff {diff:.2e})"
    )


def train(args):
    torch.set_num_threads(min(4, args.num_envs))
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    obs_dim = OBS_DIM * args.history
    priv_dim = PRIV_DIM + (args.history - 1) * OBS_DIM
    init_t_level = _init_terrain_level(args)
    reward_cfg = load_reward_config(args.reward_config)
    _write_run_meta(args, out_dir, obs_dim, priv_dim, init_t_level, reward_cfg)

    actor_hidden = _actor_hidden(args)
    ac, obs_rms, priv_rms = _build_model(args, obs_dim, priv_dim, actor_hidden)
    mirror = Mirror(args.history) if args.sym_coef > 0.0 else None
    if mirror is not None and args.resume:
        mirror.symmetrize_rms(obs_rms)

    dr_mask = (
        [s.strip() for s in args.dr_mask.split(",") if s.strip()]
        if args.dr_mask
        else None
    )
    opt = torch.optim.Adam(ac.parameters(), lr=args.lr, eps=1e-5)
    vec = VecBunnyEnv(
        args.num_envs,
        HERE / "bunny.xml",
        args.seed,
        args.task,
        args.dr_scale,
        dr_mask=dr_mask,
        history=args.history,
        reward_config=args.reward_config,
        terrain=args.terrain,
        terrain_level=init_t_level,
    )
    if args.terrain != "flat" and args.num_envs > 1:
        vec.set_terrain(args.terrain, init_t_level, spread=True)

    roll = Rollout(args.n_steps, args.num_envs, obs_dim, priv_dim)
    batch = roll.T * roll.N
    iters = max(1, (args.total_steps + batch - 1) // batch)
    obs, priv = vec.reset()
    level = best_level = init_t_level
    best_ret = -1e9
    t0 = time.time()

    try:
        for it in range(1, iters + 1):
            frac = 1.0 - (it - 1) / iters
            for g in opt.param_groups:
                g["lr"] = max(3e-5, args.lr * frac)

            obs, priv, step_metrics = roll.collect(
                vec, ac, obs_rms, priv_rms, obs, priv, mirror
            )
            with torch.no_grad():
                last_v = (
                    ac.critic(torch.from_numpy(priv_rms.normalize(priv)))
                    .squeeze(-1)
                    .numpy()
                )
            adv, ret = roll.advantages(last_v)
            ent_coef = 0.002 * (1.0 - 0.75 * (it - 1) / iters)
            _ppo_update(args, ac, opt, roll, adv, ret, obs_rms, mirror, ent_coef)

            total_done = it * batch
            m_arr = np.concatenate(step_metrics, axis=0)
            mean_ret = (
                float(np.mean(roll.recent_rets[-40:]))
                if roll.recent_rets
                else float(roll.rew.mean() * roll.T)
            )
            mean_len = (
                float(np.mean(roll.recent_lens[-40:]))
                if roll.recent_lens
                else float(roll.T)
            )
            sps = total_done / max(1e-6, time.time() - t0)

            if (
                args.terrain != "flat"
                and args.terrain_curriculum
                and len(roll.recent_terms) >= 8
                and it % 3 == 0
            ):
                level = _terrain_curriculum_step(args, vec, roll, level, mean_len)

            if it == 1 or it % 5 == 0 or it == iters:
                lvl_str = f" | lvl {level:.2f}" if args.terrain != "flat" else ""
                print(
                    f"it {it:3d}/{iters} | steps {total_done:7d} | sps {sps:5.0f} | "
                    f"ret {mean_ret:7.1f} | len {mean_len:5.0f} | "
                    f"v_err {m_arr[:, 0].mean():.3f} | h_err {m_arr[:, 1].mean():.3f} | "
                    f"tau_pk {m_arr[:, 2].max():.2f} | std {ac.log_std.exp().mean().item():.3f}{lvl_str}"
                )

            if it >= 3 and (
                level > best_level or (level == best_level and mean_ret > best_ret)
            ):
                best_level, best_ret = level, mean_ret
                _save_checkpoint(out_dir / "best.pt", ac, obs_rms, priv_rms)

        _save_checkpoint(out_dir / "checkpoint.pt", ac, obs_rms, priv_rms)
        _export_policies(out_dir, ac, obs_rms, obs_dim, priv_dim, actor_hidden)
    finally:
        vec.close()


def main():
    p = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Suggested training stages (use --out runs/bunny throughout).
Start with --task walk --dr-scale 0 --total-steps 1500000.
For each remaining stage use --task all --resume runs/bunny/checkpoint.pt with
  --dr-scale 0 --total-steps 1500000
  --dr-scale 0.5 --total-steps 1000000
  --dr-scale 1 --total-steps 1500000
  --dr-mask latency,imu_mount,actuator_pd --lr 2e-4 --total-steps 800000
  --lr 1.5e-4 --total-steps 1200000""",
    )
    p.add_argument("--task", choices=TASKS, default="all")
    p.add_argument("--total-steps", type=int, default=400_000)
    p.add_argument("--num-envs", type=int, default=8)
    p.add_argument("--n-steps", type=int, default=512)
    p.add_argument("--minibatch", type=int, default=512)
    p.add_argument("--epochs", type=int, default=5)
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--dr-scale", type=float, default=1.0)
    p.add_argument(
        "--dr-mask",
        type=str,
        default=None,
        help="comma-separated DR axes (default: all)",
    )
    p.add_argument(
        "--history",
        type=int,
        default=POLICY["history"],
        help="observation history stack length",
    )
    p.add_argument(
        "--actor-hidden",
        type=str,
        default=None,
        help="comma-separated 3 actor hidden dims (default: 128,128,64 or 128,96,64 for history>=5)",
    )
    p.add_argument(
        "--sym-coef",
        type=float,
        default=0.0,
        help="L/R sagittal mirror symmetry loss weight",
    )
    p.add_argument(
        "--reward-config",
        type=str,
        default=None,
        help="optional path to reward_config.json",
    )
    p.add_argument(
        "--terrain",
        choices=TERRAIN_MODES,
        default="flat",
        help="terrain profile (flat, rough, obstacles, gauntlet)",
    )
    p.add_argument(
        "--terrain-level",
        type=float,
        default=1.0,
        help="terrain difficulty in [0, 1] when --terrain != flat",
    )
    p.add_argument(
        "--terrain-curriculum",
        action="store_true",
        help="auto-ramp terrain difficulty from 0.15 to 1.0 based on survival",
    )
    p.add_argument(
        "--init-std",
        type=float,
        default=None,
        help="optional override for initial action std on resume",
    )
    p.add_argument("--resume", type=str, default=None)
    p.add_argument("--out", type=str, default=str(HERE / "runs" / "latest"))
    train(p.parse_args())


if __name__ == "__main__":
    main()
