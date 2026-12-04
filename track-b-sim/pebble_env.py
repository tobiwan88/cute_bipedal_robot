#!/usr/bin/env python3
"""Velocity-tracking environment for Pebble-Walker (framework-agnostic, NumPy + MuJoCo).

Plug it into any PPO trainer (Mujoco-mlx, your own MLX PPO, SB3 for a quick check):
    env = PebbleWalkerEnv(seed=0)
    obs = env.reset()
    obs, reward, done, info = env.step(action)        # action in [-1, 1]^10

Control: policy at 50 Hz (10 physics steps of 2 ms), actions are offsets from the standing pose
scaled by ACTION_SCALE, sent to the position actuators (the real STS3215 does the same thing).
Observation (45): projected gravity(3), body gyro(3), command(3), q - q0 (10), qd (10), last action(10),
gait phase sin/cos(2), plus 4 spare zeros kept so the ONNX input size never changes later.

Sim-to-real hooks are marked DR: friction, payload mass, servo kp, action latency, IMU noise.
Replace the actuator model with the one fitted from the bench rig in week 3-4.
"""
import math
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).resolve().parent
OBS_DIM, ACT_DIM = 45, 10
ACTION_SCALE = 0.35          # rad
DECIM = 10                   # 2 ms * 10 = 20 ms = 50 Hz
GAIT_PERIOD = 0.6            # s


class PebbleWalkerEnv:
    def __init__(self, xml=HERE / "pebble_walker.xml", seed=0, max_s=20.0, randomize=True):
        self.m = mujoco.MjModel.from_xml_path(str(xml))
        self.d = mujoco.MjData(self.m)
        self.rng = np.random.default_rng(seed)
        self.randomize = randomize
        self.max_steps = int(max_s * 50)
        mujoco.mj_resetDataKeyframe(self.m, self.d, 0)
        self.q0 = self.d.qpos[7:].copy()
        self.base = dict(friction=self.m.geom_friction.copy(), mass=self.m.body_mass.copy(),
                         kp=self.m.actuator_gainprm[:, 0].copy(), bias=self.m.actuator_biasprm.copy())
        self.torso = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_BODY, "torso")
        self.feet = [mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, n) for n in ("l_sole", "r_sole")]
        self.floor = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, "floor")

    # ------------------------------------------------------------------ domain randomization
    def _randomize(self):
        m, b, r = self.m, self.base, self.rng
        m.geom_friction[:] = b["friction"]; m.body_mass[:] = b["mass"]
        m.actuator_gainprm[:, 0] = b["kp"]; m.actuator_biasprm[:] = b["bias"]
        if not self.randomize:
            self.latency = 0
            return
        m.geom_friction[:, 0] = b["friction"][:, 0] * r.uniform(0.6, 1.2)                 # DR: floor/rug friction
        m.body_mass[self.torso] = b["mass"][self.torso] + r.uniform(-0.05, 0.15)           # DR: payload
        s = r.uniform(0.8, 1.2, self.m.nu)                                                 # DR: servo stiffness
        m.actuator_gainprm[:, 0] = b["kp"] * s
        m.actuator_biasprm[:, 1] = b["bias"][:, 1] * s
        self.latency = int(r.integers(0, 3))                                               # DR: 0-2 control steps (0-40 ms)

    def _command(self):
        r = self.rng
        return np.array([r.uniform(-0.10, 0.25), r.uniform(-0.08, 0.08), r.uniform(-0.6, 0.6)])

    # ------------------------------------------------------------------ api
    def reset(self):
        self._randomize()
        mujoco.mj_resetDataKeyframe(self.m, self.d, 0)
        self.d.qpos[7:] += self.rng.normal(0, 0.02, ACT_DIM)
        mujoco.mj_forward(self.m, self.d)
        self.cmd = self._command()
        self.last_act = np.zeros(ACT_DIM)
        self.act_buf = [np.zeros(ACT_DIM)] * 3
        self.t = 0
        return self._obs()

    def step(self, action):
        a = np.clip(np.asarray(action, float), -1, 1)
        self.act_buf = [a] + self.act_buf[:-1]
        applied = self.act_buf[self.latency]
        self.d.ctrl[:] = self.q0 + ACTION_SCALE * applied
        for _ in range(DECIM):
            mujoco.mj_step(self.m, self.d)
        self.t += 1
        if self.t % 250 == 0:
            self.cmd = self._command()
        rew, info = self._reward(a)
        self.last_act = a
        done = self._fallen() or self.t >= self.max_steps
        return self._obs(), rew, done, info

    # ------------------------------------------------------------------ internals
    def _quat(self):
        return self.d.qpos[3:7]

    def _gravity_body(self):
        R = np.zeros(9); mujoco.mju_quat2Mat(R, self._quat())
        return R.reshape(3, 3).T @ np.array([0, 0, -1.0])

    def _obs(self):
        d = self.d
        noise = self.rng.normal(0, 0.02, 3) if self.randomize else 0                      # DR: IMU noise
        ph = 2 * math.pi * (self.t * 0.02 / GAIT_PERIOD)
        o = np.concatenate([self._gravity_body() + noise, d.qvel[3:6], self.cmd,
                            d.qpos[7:] - self.q0, d.qvel[6:], self.last_act,
                            [math.sin(ph), math.cos(ph)], np.zeros(4)])
        return o.astype(np.float32)

    def _foot_contacts(self):
        c = [False, False]
        for i in range(self.d.ncon):
            g = {self.d.contact[i].geom1, self.d.contact[i].geom2}
            for k, fid in enumerate(self.feet):
                if fid in g and self.floor in g:
                    c[k] = True
        return c

    def _reward(self, a):
        d = self.d
        R = np.zeros(9); mujoco.mju_quat2Mat(R, self._quat()); R = R.reshape(3, 3)
        v_body = R.T @ d.qvel[0:3]
        lin_err = np.sum((v_body[:2] - self.cmd[:2]) ** 2)
        yaw_err = (d.qvel[5] - self.cmd[2]) ** 2
        g = self._gravity_body()
        cl, cr = self._foot_contacts()
        ph = (self.t * 0.02 / GAIT_PERIOD) % 1.0
        want_l = ph < 0.5                                   # simple alternating-stance prior
        terms = dict(
            track_lin=1.5 * math.exp(-lin_err / 0.01),
            track_yaw=0.6 * math.exp(-yaw_err / 0.1),
            upright=-2.0 * float(g[0] ** 2 + g[1] ** 2),
            height=-20.0 * (d.qpos[2] - 0.255) ** 2,
            torque=-2e-3 * float(np.sum(d.actuator_force ** 2)),
            action_rate=-0.05 * float(np.sum((a - self.last_act) ** 2)),
            gait=0.3 * (float(cl == want_l) + float(cr != want_l)) / 2 if np.linalg.norm(self.cmd) > 0.05 else 0.0,
            alive=0.2,
        )
        return sum(terms.values()), terms

    def _fallen(self):
        g = self._gravity_body()
        return self.d.qpos[2] < 0.17 or g[2] > -0.7          # >45 deg tilt


if __name__ == "__main__":
    env = PebbleWalkerEnv(seed=1)
    o = env.reset()
    tot, n = 0.0, 0
    for _ in range(500):
        o, r, done, info = env.step(np.zeros(ACT_DIM))       # zero action = hold standing pose
        tot += r; n += 1
        if done:
            break
    print(f"obs dim {o.shape[0]}, survived {n} steps ({n*0.02:.1f} s) with zero action, mean reward {tot/n:.3f}")
