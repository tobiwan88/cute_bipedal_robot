"""Unified 6-skill environment for B.U.N.N.Y. (stand, squat, walk, turn, bounce, run).

Control: policy at CONTROL_HZ (DECIM physics steps each); actions are offsets from the standing pose scaled by
ACTION_SCALE (config policy.action_scale_rad) and low-passed with policy.action_filter_new, sent to position
actuators with torque-speed clipping (O41).
Observation (45): projected gravity(3), body gyro(3), command(3), q - q0 (10), qd (10), last action(10),
gait phase sin/cos(2), cmd_dh(1), cmd_bounce(1), 2 spare zeros (43..44 keep ONNX input dim 45 fixed).
Privileged obs (PRIV_DIM): obs(45), v_body(3), foot_contacts(2), com_offset(3), imu_euler_err(3),
torso_mass_scale(1), floor_friction(1), terrain height scan(HEIGHT_SCAN_DIM), shin_contacts(2).
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

import mujoco
import numpy as np
from terrain import HEIGHT_SCAN_DIM, TERRAIN_MODES, TerrainManager
from walk_gen import (
    ACTION_FILTER_NEW,
    ACTION_SCALE,
    BOUNCE_FREQ_HZ,
    FOOT_LEN,
    MOVING_ABOVE_M_S,
    NOMINAL_Z,
    RUN_ABOVE_M_S,
    TURN_FREQ_HZ,
    Z_RUN,
    Z_TURN,
    Z_WALK,
    run_reference,
    run_schedule,
    squat_reference,
    turn_reference,
    walk_reference,
    walk_schedule,
)

HERE = Path(__file__).resolve().parent
OBS_DIM, PRIV_DIM, ACT_DIM = 45, 58 + HEIGHT_SCAN_DIM + 2, 10
CONTROL_HZ = 50
CONTROL_DT = 1.0 / CONTROL_HZ
DECIM = 10  # physics steps per control step (MJCF timestep = CONTROL_DT / DECIM)
STALL_TORQUE = 2.94  # N·m (STS3215 12 V)
MAX_SPEED = 5.0  # rad/s
PUSH_AFTER_STEP, PUSH_EVERY_STEPS, PUSH_MAX_M_S = 50, 200, 0.12
CMD_RESAMPLE_STEPS = {"all": 100, "squat": 150}
CMD_RESAMPLE_DEFAULT_STEPS = 250
TASKS = ("stand", "squat", "walk", "turn", "bounce", "run", "all")
DR_AXES = (
    "friction",
    "mass_inertia",
    "com_offset",
    "imu_mount",
    "imu_noise",
    "joint_offset",
    "actuator_pd",
    "latency",
    "pushes",
)


def _wrap_angle(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


class ObsStack:
    def __init__(self, history=1, obs_dim=OBS_DIM):
        self.h = int(history)
        self.d = int(obs_dim)
        self.buf = np.zeros(self.h * self.d, dtype=np.float32)

    def reset(self, obs):
        self.buf = np.tile(np.asarray(obs, dtype=np.float32), self.h)
        return self.buf.copy()

    def push(self, obs):
        if self.h > 1:
            self.buf[self.d :] = self.buf[: -self.d]
        self.buf[: self.d] = obs
        return self.buf.copy()


def _euler_xyz_to_mat(rx, ry, rz):
    cx, sx = math.cos(rx), math.sin(rx)
    cy, sy = math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    Rx = np.array([[1.0, 0.0, 0.0], [0.0, cx, -sx], [0.0, sx, cx]])
    Ry = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]])
    Rz = np.array([[cz, -sz, 0.0], [sz, cz, 0.0], [0.0, 0.0, 1.0]])
    return Rz @ Ry @ Rx


REWARD_CFG_PATH = HERE / "reward_config.json"


def load_reward_config(path=None):
    cfg = {
        "walk": {
            "ref_track_w": 2.8,
            "stride_td_w": 8.0,
            "lift_td_w": 6.0,
            "swing_air_w": 2.5,
            "energy_pwr_coef": 0.008,
            "action_d1_coef": 0.25,
            "action_d2_coef": 0.15,
            "alive_r": 6.5,
        },
        "turn": {
            "ref_track_w": 5.5,
            "swing_clr_w": 7.0,
            "lift_td_w": 5.0,
            "air_time_w": 3.0,
            "touchdown_air_w": 3.0,
            "track_yaw_w": 7.0,
            "heading_w": 5.0,
            "energy_pwr_coef": 0.025,
            "alive_r": 11.0,
        },
        "run": {
            "ref_track_w": 2.2,
            "swing_clr_w": 2.5,
            "stride_td_w": 8.0,
            "lift_td_w": 6.0,
            "dbl_flight_w": 1.5,
            "air_time_w": 3.0,
            "touchdown_air_w": 2.5,
            "track_yaw_w": 3.5,
            "heading_w": 4.5,
            "energy_pwr_coef": 0.025,
            "alive_r": 11.5,
        },
        "stand": {
            "still_w": 4.5,
            "heading_w": 4.0,
            "height_w": 2.5,
            "q_off_w": 2.5,
            "energy_pwr_coef": 0.08,
            "alive_r": 6.5,
        },
        "squat": {
            "height_w": 9.0,
            "depth_w": 3.5,
            "speed_w": 2.5,
            "gait_prior_w": 2.5,
            "energy_pwr_coef": 0.008,
            "alive_r": 11.0,
        },
        "bounce": {
            "height_w": 8.0,
            "vz_w": 5.0,
            "osc_w": 6.5,
            "gait_prior_w": 3.5,
            "energy_pwr_coef": 0.015,
            "alive_r": 5.5,
        },
        "general": {
            "progress_w": 4.5,
            "straight_w": 3.5,
            "fall_penalty": -25.0,
        },
    }
    p = Path(path) if path else REWARD_CFG_PATH
    if p.exists():
        loaded = json.loads(p.read_text())
        for k, sec_cfg in cfg.items():
            if k in loaded:
                sec_cfg.update(loaded[k])
        gen = loaded.get("general", {})
        legacy_map = (
            ("squat_depth_w", "squat", "depth_w"),
            ("bounce_osc_w", "bounce", "osc_w"),
            ("stand_alive_r", "stand", "alive_r"),
            ("squat_alive_r", "squat", "alive_r"),
            ("bounce_alive_r", "bounce", "alive_r"),
            ("turn_alive_r", "turn", "alive_r"),
            ("run_alive_r", "run", "alive_r"),
        )
        for old_k, sec, new_k in legacy_map:
            if old_k in gen and new_k not in loaded.get(sec, {}):
                cfg[sec][new_k] = gen[old_k]
    return cfg


@dataclass
class StepFacts:
    """What one control step measured; inputs to the reward terms."""

    torque_rms: float = 0.0
    torque_peak: float = 0.0
    power_w: float = 0.0
    air_bonus: float = 0.0
    touchdown_air: float = 0.0
    touchdown_walk_air: float = 0.0
    step_len: float | None = None  # validated touchdown, along the commanded direction
    step_leg: int | None = None
    step_peak_z: float | None = None


class BunnyEnv:
    def __init__(
        self,
        xml=HERE / "bunny.xml",
        seed=0,
        max_s=20.0,
        randomize=True,
        task="all",
        dr_scale=1.0,
        dr_mask=None,
        reward_config=None,
        terrain="flat",
        terrain_level=0.0,
    ):
        if task not in TASKS:
            raise ValueError(f"task must be one of {TASKS}, got {task!r}")
        if terrain not in TERRAIN_MODES:
            raise ValueError(f"terrain must be one of {TERRAIN_MODES}, got {terrain!r}")
        self.dr_mask = set(DR_AXES) if dr_mask is None else set(dr_mask)
        unknown = self.dr_mask - set(DR_AXES)
        if unknown:
            raise ValueError(f"unknown dr_mask axes: {sorted(unknown)}")
        self.m = mujoco.MjModel.from_xml_path(str(xml))
        if abs(self.m.opt.timestep * DECIM - CONTROL_DT) > 1e-9:
            raise ValueError(
                f"MJCF timestep {self.m.opt.timestep} * DECIM != {CONTROL_DT}"
            )
        self.d = mujoco.MjData(self.m)
        self.rng = np.random.default_rng(seed)
        self.randomize = randomize
        self.task = task
        self.dr_scale = float(np.clip(dr_scale, 0.0, 1.0)) if randomize else 0.0
        self.terrain_mgr = TerrainManager(self.m, mode=terrain, level=terrain_level)
        self.max_steps = int(max_s * CONTROL_HZ)
        mujoco.mj_resetDataKeyframe(self.m, self.d, 0)
        self.q0 = self.d.qpos[7:].copy()
        self.base = {
            "friction": self.m.geom_friction.copy(),
            "mass": self.m.body_mass.copy(),
            "inertia": self.m.body_inertia.copy(),
            "ipos": self.m.body_ipos.copy(),
            "kp": self.m.actuator_gainprm[:, 0].copy(),
            "bias": self.m.actuator_biasprm.copy(),
            "forcerange": self.m.actuator_forcerange.copy(),
            "frictionloss": self.m.dof_frictionloss.copy(),
        }
        self.torso = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_BODY, "torso")
        self.feet = [
            mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, n)
            for n in ("l_sole", "r_sole")
        ]
        self.shins = [
            gid
            for n in ("l_shin_col", "r_shin_col")
            if (gid := mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, n)) >= 0
        ]
        self.foot_sites = [
            mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_SITE, n)
            for n in ("l_foot_site", "r_foot_site")
        ]
        self.floor = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self._contact_wrench = np.zeros(6, dtype=np.float64)
        self._jacp = np.zeros((3, self.m.nv))
        self.cmd = np.zeros(3)
        self.cmd_dh = 0.0
        self.cmd_bounce = 0.0
        self.gait_freq = 0.0
        self.step_len_des = FOOT_LEN
        self.phase = 0.0
        self.target_yaw = 0.0
        self.anchor_xy = (0.0, 0.0)
        self.air_time = np.zeros(2)
        self.swing_peak_z = np.zeros(2)
        self.prev_contacts = [True, True]
        self.step_scored = [False, False]
        self.last_act = np.zeros(ACT_DIM)
        self.prev_last_act = np.zeros(ACT_DIM)
        self.prev_v_body = np.zeros(3)
        self.rw = load_reward_config(reward_config)
        self._reset_dr_state()

    def _reset_dr_state(self):
        self.com_offset = np.zeros(3)
        self.imu_euler_err = np.zeros(3)
        self.R_imu_err = np.eye(3)
        self.gyro_noise_std = 0.0
        self.grav_noise_std = 0.0
        self.gyro_bias = np.zeros(3)
        self.q_offset = np.zeros(ACT_DIM)
        self.tau_scale = 1.0
        self.latency = 0

    def _torso_yaw(self):
        R = self._rot()
        return math.atan2(float(R[1, 0]), float(R[0, 0]))

    def set_command(
        self, vx, vy, wz, dh=0.0, bounce=0.0, freq=None, reset_heading=False
    ):
        self.cmd = np.array([vx, vy, wz], dtype=float)
        self.cmd_dh = float(dh)
        self.cmd_bounce = float(bounce)
        v_mag = math.hypot(float(vx), float(vy))
        if vx > RUN_ABOVE_M_S:
            self.step_len_des, auto_freq = run_schedule(vx, vy)
        elif abs(wz) > 0.30 and v_mag < MOVING_ABOVE_M_S:
            self.step_len_des = FOOT_LEN
            auto_freq = TURN_FREQ_HZ
        elif v_mag > MOVING_ABOVE_M_S or (
            self.task == "walk" and (v_mag > 0.03 or abs(wz) > 0.05)
        ):
            self.step_len_des, auto_freq = walk_schedule(vx, vy)
        else:
            self.step_len_des = FOOT_LEN
            auto_freq = 1.67
        if freq is None:
            if bounce > 0.005:
                freq = BOUNCE_FREQ_HZ
            elif vx > RUN_ABOVE_M_S or v_mag > 0.03 or abs(wz) > 0.05:
                freq = auto_freq
            else:
                freq = 0.0
        self.gait_freq = float(freq)
        if self.gait_freq == 0.0:
            self.phase = 0.0
        if reset_heading:
            self.target_yaw = self._torso_yaw()
            self.anchor_xy = (float(self.d.qpos[0]), float(self.d.qpos[1]))

    def _randomize(self):
        m, b, r = self.m, self.base, self.rng
        m.geom_friction[:] = b["friction"]
        m.body_mass[:] = b["mass"]
        m.body_inertia[:] = b["inertia"]
        m.body_ipos[:] = b["ipos"]
        m.actuator_gainprm[:, 0] = b["kp"]
        m.actuator_biasprm[:] = b["bias"]
        m.actuator_forcerange[:] = b["forcerange"]
        m.dof_frictionloss[:] = b["frictionloss"]
        self._reset_dr_state()

        s = self.dr_scale if self.randomize else 0.0
        if s <= 0.0 or not self.dr_mask:
            return

        if "friction" in self.dr_mask:
            m.geom_friction[:, 0] = b["friction"][:, 0] * r.uniform(
                1.0 - 0.4 * s, 1.0 + 0.2 * s
            )
        if "mass_inertia" in self.dr_mask:
            m_scale = r.uniform(1.0 - 0.15 * s, 1.0 + 0.15 * s, size=m.nbody - 1)
            m.body_mass[1:] = b["mass"][1:] * m_scale
            m.body_inertia[1:] = b["inertia"][1:] * m_scale[:, None]
            m.body_mass[self.torso] += r.uniform(-0.08 * s, 0.15 * s)
        if "com_offset" in self.dr_mask:
            self.com_offset = (
                np.array(
                    [
                        r.uniform(-0.010, 0.010),
                        r.uniform(-0.010, 0.010),
                        r.uniform(-0.010, 0.015),
                    ]
                )
                * s
            )
            m.body_ipos[self.torso] = b["ipos"][self.torso] + self.com_offset
        if "imu_mount" in self.dr_mask:
            self.imu_euler_err = np.radians(r.uniform(-3.0 * s, 3.0 * s, size=3))
            self.R_imu_err = _euler_xyz_to_mat(*self.imu_euler_err)
        if "imu_noise" in self.dr_mask:
            self.gyro_noise_std = float(r.uniform(0.01, 0.06) * s)
            self.gyro_bias = r.uniform(-0.04 * s, 0.04 * s, size=3)
            self.grav_noise_std = float(r.uniform(0.01, 0.05) * s)
        if "joint_offset" in self.dr_mask:
            self.q_offset = r.uniform(-0.025 * s, 0.025 * s, size=ACT_DIM)
        if "actuator_pd" in self.dr_mask:
            kp_s = r.uniform(1.0 - 0.25 * s, 1.0 + 0.25 * s, size=m.nu)
            kv_s = r.uniform(1.0 - 0.30 * s, 1.0 + 0.30 * s, size=m.nu)
            m.actuator_gainprm[:, 0] = b["kp"] * kp_s
            m.actuator_biasprm[:, 1] = b["bias"][:, 1] * kp_s
            m.actuator_biasprm[:, 2] = b["bias"][:, 2] * kv_s
            m.dof_frictionloss[6:] = b["frictionloss"][6:] * r.uniform(
                1.0 - 0.5 * s, 1.0 + 1.0 * s, size=ACT_DIM
            )
            self.tau_scale = float(r.uniform(1.0 - 0.15 * s, 1.0 + 0.05 * s))
        if "latency" in self.dr_mask:
            self.latency = int(r.integers(0, 3))

    def _sample_command(self):
        r = self.rng
        mode = self.task
        if mode == "all":
            mode = r.choice(
                ("stand", "squat", "walk", "turn", "bounce", "run"),
                p=(0.17, 0.16, 0.24, 0.13, 0.14, 0.16),
            )
        if mode == "stand":
            self.set_command(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, reset_heading=True)
        elif mode == "squat":
            dh = 0.0 if r.random() < 0.25 else float(r.uniform(-0.052, -0.015))
            self.set_command(
                0.0, 0.0, 0.0, dh, 0.0, 0.0, reset_heading=(getattr(self, "t", 0) == 0)
            )
        elif mode == "walk":
            vx = float(r.uniform(0.16, 0.25))
            vy = float(r.uniform(-0.04, 0.04))
            wz = float(r.uniform(-0.30, 0.30))
            _, freq = walk_schedule(vx, vy)
            self.set_command(vx, vy, wz, 0.0, 0.0, freq, reset_heading=True)
        elif mode == "turn":
            wz_sign = 1.0 if r.random() < 0.5 else -1.0
            self.set_command(
                0.0,
                0.0,
                float(wz_sign * r.uniform(0.35, 1.0)),
                0.0,
                0.0,
                TURN_FREQ_HZ,
                reset_heading=True,
            )
        elif mode == "bounce":
            self.set_command(
                0.0,
                0.0,
                0.0,
                0.0,
                float(r.uniform(0.025, 0.032)),
                BOUNCE_FREQ_HZ,
                reset_heading=True,
            )
        else:
            vx_r = float(r.uniform(0.32, 0.50))
            vy_r = float(r.uniform(-0.06, 0.06))
            wz_r = float(r.uniform(-0.25, 0.25))
            _, freq_r = run_schedule(vx_r, vy_r)
            self.set_command(vx_r, vy_r, wz_r, 0.0, 0.0, freq_r, reset_heading=True)

    def set_terrain(self, terrain: str, level: float) -> None:
        self.terrain_mgr.set_config(terrain, level)

    def _terrain_z(self, x: float, y: float) -> float:
        return self.terrain_mgr.terrain_z(x, y)

    @property
    def _rough_level(self) -> float:
        return 0.0 if self.terrain_mgr.is_flat else self.terrain_mgr.level

    def reset(self):
        self._randomize()
        self.terrain_mgr.reset(self.rng)
        mujoco.mj_resetDataKeyframe(self.m, self.d, 0)
        if not self.terrain_mgr.is_flat:
            tz = self._terrain_z(float(self.d.qpos[0]), float(self.d.qpos[1]))
            self.d.qpos[2] += tz + 0.002
        if self.dr_scale > 0.0 and self.dr_mask:
            self.d.qpos[7:] += self.rng.normal(0.0, 0.02 * self.dr_scale, ACT_DIM)
        mujoco.mj_forward(self.m, self.d)
        self.phase = 0.0
        self.air_time = np.zeros(2)
        self.swing_peak_z = np.zeros(2)
        self.prev_contacts = [True, True]
        self.step_scored = [False, False]
        self.t = 0
        self.anchor_xy = (float(self.d.qpos[0]), float(self.d.qpos[1]))
        self._sample_command()
        self.last_act = np.zeros(ACT_DIM)
        self.prev_last_act = np.zeros(ACT_DIM)
        self.prev_v_body = np.zeros(3)
        self.act_buf = [np.zeros(ACT_DIM)] * 3
        return self._obs()

    def step(self, action, auto_cmd=True):
        a = self._apply_action(action)
        self._apply_push()
        torque_rms, torque_peak, power_w = self._run_physics()
        self._advance_clock(auto_cmd)
        contacts = self._foot_contacts()
        facts = self._track_steps(contacts)
        facts.torque_rms, facts.torque_peak, facts.power_w = (
            torque_rms,
            torque_peak,
            power_w,
        )
        fallen = self._fallen()
        rew, info = self._reward(a, facts, contacts, fallen)
        info["terminated"] = fallen
        self.prev_last_act = self.last_act
        self.last_act = a
        self.prev_v_body = (self._rot().T @ self.d.qvel[0:3]).copy()
        done = fallen or self.t >= self.max_steps
        return self._obs(), rew, done, info

    def _apply_action(self, action):
        a = np.clip(np.asarray(action, dtype=float), -1.0, 1.0)
        a_filt = ACTION_FILTER_NEW * a + (1.0 - ACTION_FILTER_NEW) * self.last_act
        self.act_buf = [a_filt] + self.act_buf[:-1]
        self.d.ctrl[:] = self.q0 + ACTION_SCALE * self.act_buf[self.latency]
        return a_filt

    def _apply_push(self):
        if (
            self.dr_scale > 0.0
            and "pushes" in self.dr_mask
            and self.t > PUSH_AFTER_STEP
            and self.t % PUSH_EVERY_STEPS == 0
        ):
            self.d.qvel[0:2] += (
                self.rng.uniform(-PUSH_MAX_M_S, PUSH_MAX_M_S, size=2) * self.dr_scale
            )

    def _run_physics(self):
        """DECIM physics steps with the speed-dependent torque limit; returns (torque_rms, torque_peak, power_w)."""
        tau_max = STALL_TORQUE * self.tau_scale
        sq_sum = power_sum = peak = 0.0
        for _ in range(DECIM):
            w = self.d.qvel[6:]
            self.m.actuator_forcerange[:, 1] = np.clip(
                tau_max * (1.0 - w / MAX_SPEED), 0.05, tau_max
            )
            self.m.actuator_forcerange[:, 0] = -np.clip(
                tau_max * (1.0 + w / MAX_SPEED), 0.05, tau_max
            )
            mujoco.mj_step(self.m, self.d)
            f = self.d.actuator_force
            sq_sum += float(np.sum(f * f))
            power_sum += float(np.sum(np.abs(f * self.d.qvel[6:])))
            peak = max(peak, float(np.max(np.abs(f))))
        return math.sqrt(sq_sum / (DECIM * ACT_DIM)), peak, power_sum / DECIM

    def _advance_clock(self, auto_cmd):
        self.t += 1
        self.target_yaw = _wrap_angle(self.target_yaw + self.cmd[2] * CONTROL_DT)
        if self.gait_freq > 0.0:
            self.phase = (self.phase + 2.0 * math.pi * self.gait_freq * CONTROL_DT) % (
                2.0 * math.pi
            )
        period = CMD_RESAMPLE_STEPS.get(self.task, CMD_RESAMPLE_DEFAULT_STEPS)
        if auto_cmd and self.t % period == 0:
            self._sample_command()

    def _track_steps(self, contacts):
        """Per-foot air time, mid-swing-touch disqualification and validated touchdowns."""
        facts = StepFacts()
        air_thresh = 0.08 if self.gait_freq >= 2.2 else 0.09
        cmd_speed = math.hypot(float(self.cmd[0]), float(self.cmd[1]))
        u_cmd_body = (
            np.array([self.cmd[0] / cmd_speed, self.cmd[1] / cmd_speed])
            if cmd_speed > 0.05
            else np.array([1.0, 0.0])
        )
        u_cmd_world = self._rot()[:2, :2] @ u_cmd_body
        p_legs = (
            (self.phase % (2.0 * math.pi)) / (2.0 * math.pi),
            ((self.phase + math.pi) % (2.0 * math.pi)) / (2.0 * math.pi),
        )
        for k in range(2):
            if 0.06 <= p_legs[k] < 0.14:
                self.step_scored[k] = False
            if not contacts[k]:
                self.air_time[k] += CONTROL_DT
                pos = self.d.site_xpos[self.foot_sites[k]]
                z_rel_f = float(pos[2]) - self._terrain_z(float(pos[0]), float(pos[1]))
                self.swing_peak_z[k] = max(self.swing_peak_z[k], z_rel_f)
                continue
            if 0.08 <= p_legs[k] < 0.36:
                self.step_scored[k] = (
                    True  # mid-swing touch forfeits this cycle's bonus
                )
            if not self.prev_contacts[k]:
                facts.touchdown_air += float(self.air_time[k])
                facts.air_bonus += float(
                    np.clip(self.air_time[k] - air_thresh, -0.10, 0.35)
                )
                if (
                    (not self.step_scored[k])
                    and p_legs[k] >= 0.32
                    and self.air_time[k] >= 0.16
                ):
                    dp = (
                        self.d.site_xpos[self.foot_sites[k]][:2]
                        - self.d.site_xpos[self.foot_sites[1 - k]][:2]
                    )
                    facts.step_len = float(np.dot(dp, u_cmd_world))
                    facts.step_leg = k
                    facts.step_peak_z = float(self.swing_peak_z[k])
                    facts.touchdown_walk_air += max(0.0, float(self.air_time[k]) - 0.12)
                    self.step_scored[k] = True
            self.air_time[k] = 0.0
            self.swing_peak_z[k] = 0.0
        self.prev_contacts = contacts
        return facts

    def _quat(self):
        return self.d.qpos[3:7]

    def _rot(self):
        R = np.zeros(9)
        mujoco.mju_quat2Mat(R, self._quat())
        return R.reshape(3, 3)

    def _gravity_body(self):
        return self._rot().T @ np.array([0.0, 0.0, -1.0])

    def _foot_site_state(self):
        R = self._rot()
        zs, xs_body, ys_body, v_xy2, up_zs = [], [], [], [], []
        for sid in self.foot_sites:
            pos = self.d.site_xpos[sid]
            zs.append(float(pos[2]) - self._terrain_z(float(pos[0]), float(pos[1])))
            p_body = R.T @ (pos - self.d.qpos[0:3])
            xs_body.append(float(p_body[0]))
            ys_body.append(float(p_body[1]))
            up_zs.append(float(self.d.site_xmat[sid, 8]))
            mujoco.mj_jacSite(self.m, self.d, self._jacp, None, sid)
            v = self._jacp @ self.d.qvel
            v_xy2.append(float(v[0] * v[0] + v[1] * v[1]))
        return zs, ys_body, v_xy2, up_zs, xs_body

    def _obs(self):
        d = self.d
        s = self.dr_scale if self.randomize else 0.0
        g_meas = self.R_imu_err @ self._gravity_body()
        if self.grav_noise_std > 0.0:
            g_meas = g_meas + self.rng.normal(0.0, self.grav_noise_std, 3)
        gyro_meas = self.R_imu_err @ d.qvel[3:6] + self.gyro_bias
        if self.gyro_noise_std > 0.0:
            gyro_meas = gyro_meas + self.rng.normal(0.0, self.gyro_noise_std, 3)
        q_meas = (d.qpos[7:] - self.q0) + self.q_offset
        qd_meas = d.qvel[6:].copy()
        if s > 0.0 and "joint_offset" in self.dr_mask:
            q_meas = q_meas + self.rng.normal(0.0, 0.005 * s, ACT_DIM)
            qd_meas = qd_meas + self.rng.normal(0.0, 0.05 * s, ACT_DIM)
        o = np.concatenate(
            [
                g_meas,
                gyro_meas,
                self.cmd,
                q_meas,
                qd_meas,
                self.last_act,
                [
                    math.sin(self.phase),
                    math.cos(self.phase),
                    self.cmd_dh,
                    self.cmd_bounce,
                    0.0,
                    0.0,
                ],
            ]
        )
        return o.astype(np.float32)

    def privileged_obs(self, obs=None):
        if obs is None:
            obs = self._obs()
        R = self._rot()
        v_body = R.T @ self.d.qvel[0:3]
        contacts = np.array(self._foot_contacts(), dtype=np.float32)
        shin_hits = np.array(self._shin_contacts(), dtype=np.float32)
        mass_scale = np.array(
            [self.m.body_mass[self.torso] / self.base["mass"][self.torso]],
            dtype=np.float32,
        )
        friction = np.array([self.m.geom_friction[self.floor, 0]], dtype=np.float32)
        yaw = math.atan2(float(R[1, 0]), float(R[0, 0]))
        h_scan = self.terrain_mgr.height_scan(
            float(self.d.qpos[0]),
            float(self.d.qpos[1]),
            yaw,
            float(self.d.qpos[2]),
        )
        return np.concatenate(
            [
                obs,
                v_body.astype(np.float32),
                contacts,
                self.com_offset.astype(np.float32),
                self.imu_euler_err.astype(np.float32),
                mass_scale,
                friction,
                h_scan,
                shin_hits,
            ]
        ).astype(np.float32)

    def _foot_contacts(self):
        c = [False, False]
        t_geoms = self.terrain_mgr.terrain_geoms
        for i in range(self.d.ncon):
            con = self.d.contact[i]
            g1, g2 = con.geom1, con.geom2
            for k, fid in enumerate(self.feet):
                if (g1 == fid and g2 in t_geoms) or (g2 == fid and g1 in t_geoms):
                    c[k] = True
        return c

    def _shin_contacts(self):
        if not self.shins or self.terrain_mgr.is_flat:
            return [False, False]
        c = [False, False]
        t_geoms = self.terrain_mgr.terrain_geoms
        for i in range(self.d.ncon):
            con = self.d.contact[i]
            g1, g2 = con.geom1, con.geom2
            for k, sid in enumerate(self.shins):
                if (g1 == sid and g2 in t_geoms) or (g2 == sid and g1 in t_geoms):
                    c[k] = True
        return c

    def _terrain_clear_penalty(self) -> float:
        if self.terrain_mgr.is_flat:
            return 0.0
        shin_hits = self._shin_contacts()
        stumble = 0.0
        t_geoms = self.terrain_mgr.terrain_geoms
        for i in range(self.d.ncon):
            con = self.d.contact[i]
            g1, g2 = con.geom1, con.geom2
            is_foot = any(
                (g1 == fid and g2 in t_geoms) or (g2 == fid and g1 in t_geoms)
                for fid in self.feet
            )
            if not is_foot:
                continue
            mujoco.mj_contactForce(self.m, self.d, i, self._contact_wrench)
            fn = float(self._contact_wrench[0])
            ft = math.hypot(
                float(self._contact_wrench[1]), float(self._contact_wrench[2])
            )
            if fn > 0.5 and ft > 1.25 * fn:
                stumble += min((ft - 1.25 * fn) / max(fn, 1.0), 2.0)
        return -2.5 * float(sum(shin_hits)) - 1.2 * stumble

    @staticmethod
    def _foot_sep_reward(xs_body, x_ref, sep_sigma: float, pos_var: float) -> float:
        dx_err = (xs_body[0] - xs_body[1]) - (x_ref[0] - x_ref[1])
        pos_err = (xs_body[0] - x_ref[0]) ** 2 + (xs_body[1] - x_ref[1]) ** 2
        return 2.0 * math.exp(-((dx_err / sep_sigma) ** 2)) + 1.5 * math.exp(
            -(pos_err / pos_var)
        )

    def _swing_clearance_reward(
        self,
        zs,
        z_ref,
        c_ref,
        contacts,
        p_legs,
        *,
        weight: float,
        sigma: float,
        floor_pen: float,
        floor_frac: float,
        air_bonus_w: float = 0.0,
        drop_start: float | None = None,
        drop_end: float | None = None,
        drop_thresh: float = 0.005,
        vault_scale: float = 1.0,
    ) -> float:
        total = 0.0
        for k in range(2):
            if c_ref[k]:
                continue
            rel_z = zs[k] - min(zs[1 - k], 0.005)
            clr = weight * math.exp(-(((rel_z - z_ref[k]) / sigma) ** 2))
            air = (
                air_bonus_w * float(np.clip(self.air_time[k] / 0.22, 0.0, 1.0))
                if (air_bonus_w > 0.0 and not contacts[k])
                else 0.0
            )
            drop = (
                2.0
                if (
                    drop_start is not None
                    and drop_end is not None
                    and drop_start <= p_legs[k] < drop_end
                    and self.swing_peak_z[k] > 0.014
                    and zs[k] < self.swing_peak_z[k] - drop_thresh
                )
                else 0.0
            )
            total += (
                vault_scale * (clr + air)
                - floor_pen * max(0.0, floor_frac * z_ref[k] - zs[k])
                - drop
            )
        return total

    def _build_reward_info(self, terms, f, heading_err, lin_err, height_err, v_body):
        d = self.d
        return {
            "terms": terms,
            "torque_rms": f.torque_rms,
            "torque_peak": f.torque_peak,
            "power_w": f.power_w,
            "heading_err_deg": abs(math.degrees(heading_err)),
            "touchdown_air_s": f.touchdown_air,
            "step_len_meas": f.step_len,
            "step_fl": (f.step_len / FOOT_LEN) if f.step_len is not None else None,
            "step_leg": f.step_leg,
            "step_peak_z_mm": (
                f.step_peak_z * 1000.0 if f.step_peak_z is not None else None
            ),
            "lin_vel_err": math.sqrt(lin_err),
            "height_err": abs(height_err),
            "pos_xy": (float(d.qpos[0]), float(d.qpos[1])),
            "v_fwd": float(v_body[0]),
        }

    def _reward_walk(
        self, a, f, contacts, fallen, v_body, lin_err, yaw_err, heading_err
    ):
        d = self.d
        tz = self._terrain_z(float(d.qpos[0]), float(d.qpos[1]))
        z_rel = float(d.qpos[2]) - tz
        height_err = float(z_rel - Z_WALK)
        rough_lvl = self._rough_level
        g = self._gravity_body()
        cl, cr = contacts
        zs, ys_body, v_xy2, up_zs, xs_body = self._foot_site_state()
        q = d.qpos[7:]
        ref = walk_reference(self.phase, self.cmd[0], self.cmd[1], self.cmd[2])
        q_ref, z_ref, x_ref, c_ref = (
            ref["q_ref"],
            ref["z_ref"],
            ref["x_ref"],
            ref["contact_ref"],
        )
        if rough_lvl > 0.0:
            z_ref = [
                (z + 0.010 * rough_lvl if not c_ref[k] else z)
                for k, z in enumerate(z_ref)
            ]
        w_j = np.array([0.8, 2.5, 2.0, 2.0, 1.0] * 2)
        ref_err = float(np.sum(w_j * ((q - q_ref) ** 2)))

        c_sched = 0.0
        c_match = 0
        p_legs_w = (
            (self.phase % (2.0 * math.pi)) / (2.0 * math.pi),
            ((self.phase + math.pi) % (2.0 * math.pi)) / (2.0 * math.pi),
        )
        early_pen = -4.5 * (1.0 - 0.55 * rough_lvl)
        for k in range(2):
            if bool(contacts[k]) == bool(c_ref[k]):
                c_sched += 1.2
                c_match += 1
            elif c_ref[k] and (not contacts[k] or zs[k] > 0.005):
                c_sched -= 1.8 * (1.0 - 0.4 * rough_lvl)
            elif (
                not c_ref[k]
                and contacts[k]
                and (0.08 <= p_legs_w[k] < 0.38 or z_ref[k] > 0.006)
            ):
                c_sched += early_pen
            else:
                c_sched -= 0.4

        vault_scale = 1.0 if z_rel <= Z_WALK + 0.010 else 0.35
        sw_clr = self._swing_clearance_reward(
            zs,
            z_ref,
            c_ref,
            contacts,
            p_legs_w,
            weight=7.5,
            sigma=0.012,
            floor_pen=50.0,
            floor_frac=0.72,
            air_bonus_w=1.20,
            drop_start=0.08,
            drop_end=0.36,
            drop_thresh=0.005,
            vault_scale=vault_scale,
        )
        foot_sep_r = self._foot_sep_reward(xs_body, x_ref, 0.040, 0.0025)
        sway_r = 0.8 * math.exp(
            -(
                (
                    (
                        0.5 * (ys_body[0] + ys_body[1])
                        - 0.020 * math.sin(self.phase + 0.30)
                    )
                    / 0.020
                )
                ** 2
            )
        )
        hdg_gate = math.exp(-(heading_err**2) / 0.05)
        stride_ratio = (
            float(np.clip(f.step_len / max(self.step_len_des, 0.05), 0.0, 1.15))
            if f.step_len is not None
            else 0.0
        )
        rw_w = self.rw["walk"]
        rw_g = self.rw["general"]
        stride_td = (
            (hdg_gate * rw_w["stride_td_w"] * (stride_ratio**2))
            if f.step_len is not None
            else 0.0
        )
        lift_ratio = (
            float(np.clip((f.step_peak_z or 0.0) / 0.032, 0.0, 1.15))
            if f.step_len is not None
            else 0.0
        )
        lift_td = (
            (hdg_gate * rw_w["lift_td_w"] * (lift_ratio**2))
            if f.step_len is not None
            else 0.0
        )
        h_over = max(0.0, abs(height_err) - 0.006)
        dvx_pen = -350.0 * min(
            (float(v_body[0]) - float(self.prev_v_body[0])) ** 2, 0.015
        )
        d1 = float(np.sum((a - self.last_act) ** 2))
        d2 = float(np.sum((a - 2.0 * self.last_act + self.prev_last_act) ** 2))
        terms = {
            "track_vel": hdg_gate
            * (0.4 + 0.6 * (0.5 * c_match))
            * (6.5 * math.exp(-lin_err / 0.004) + 2.2 * math.exp(-yaw_err / 0.020))
            - 15.0 * min(lin_err, 0.15)
            - 1.2 * min(yaw_err, 1.5)
            + dvx_pen,
            "ref_track": rw_w["ref_track_w"] * math.exp(-ref_err / 0.18),
            "stride_len": foot_sep_r + stride_td,
            "contact_sched": c_sched,
            "swing_clear": sw_clr
            + rw_w["swing_air_w"] * f.touchdown_walk_air
            + lift_td,
            "upright_hdg": (
                4.5 * math.exp(-(heading_err**2) / 0.010)
                - 12.0 * min(heading_err**2, 0.15)
                - 4.0 * float(g[0] ** 2)
                - 8.0 * float(g[1] ** 2)
                - 0.45 * float(d.qvel[3] ** 2 + d.qvel[4] ** 2)
                - 0.4 * float(d.qvel[2] ** 2)
                + 2.0 * math.exp(-(height_err**2) / 0.0004)
                - 100.0 * min(h_over**2, 0.01)
                - 6.0 * float((q[1] - q[6]) ** 2)
                + sway_r
            ),
            "foot_clean": -3.5
            * (1.0 - 0.65 * rough_lvl)
            * ((1.0 - up_zs[0]) + (1.0 - up_zs[1]))
            - 0.3 * (float(cl) * v_xy2[0] + float(cr) * v_xy2[1])
            + self._terrain_clear_penalty(),
            "smooth_eff": -rw_w["action_d1_coef"] * d1
            - rw_w["action_d2_coef"] * d2
            - rw_w["energy_pwr_coef"] * f.power_w
            - 1.0e-3 * float(np.sum(d.actuator_force**2)),
            "alive": rw_w["alive_r"],
            "fall": rw_g["fall_penalty"] if fallen else 0.0,
        }
        info = self._build_reward_info(
            terms, f, heading_err, lin_err, height_err, v_body
        )
        return sum(terms.values()), info

    def _reward_height_profile(self, bouncing, squatting, moving_loco, cmd_speed):
        d = self.d
        z_rel = float(d.qpos[2]) - self._terrain_z(float(d.qpos[0]), float(d.qpos[1]))
        if bouncing:
            rw_b = self.rw["bounce"]
            amp_eff = min(self.cmd_bounce, 0.029)
            target_z = NOMINAL_Z - 0.024 + amp_eff * math.sin(self.phase)
            height_err = float(z_rel - target_z)
            vz_ref = amp_eff * 2.0 * math.pi * self.gait_freq * math.cos(self.phase)
            vz_r = rw_b["vz_w"] * math.exp(
                -((float(d.qvel[2]) - vz_ref) ** 2) / 0.025
            ) - (2.5 if abs(float(d.qvel[2])) < 0.04 and abs(vz_ref) > 0.12 else 0.0)
            osc_r = rw_b["osc_w"] * float(
                np.clip(
                    (z_rel - (NOMINAL_Z - 0.024))
                    * math.sin(self.phase)
                    / max(amp_eff, 0.01),
                    -0.5,
                    1.2,
                )
            )
            height_r = (
                rw_b["height_w"] * math.exp(-(height_err**2) / 0.00025)
                - 90.0 * min(height_err**2, 0.006)
                + vz_r
                + osc_r
            )
            return height_r, height_err, target_z

        if squatting:
            rw_q = self.rw["squat"]
            target_z = float(
                np.clip(NOMINAL_Z + self.cmd_dh, NOMINAL_Z - 0.057, NOMINAL_Z + 0.005)
            )
            height_err = float(z_rel - target_z)
            depth_bonus = (
                rw_q["depth_w"]
                * float(np.clip((NOMINAL_Z - z_rel) / 0.065, 0.0, 1.0))
                * math.exp(-(height_err**2) / 0.0005)
            )
            speed_bonus = (
                rw_q["speed_w"]
                * float(
                    np.clip(
                        -math.copysign(1.0, height_err) * float(d.qvel[2]) / 0.15,
                        -0.5,
                        1.0,
                    )
                )
                if abs(height_err) > 0.006
                else 0.0
            )
            height_r = (
                rw_q["height_w"] * math.exp(-(height_err**2) / 0.00025)
                - 60.0 * min(height_err**2, 0.003)
                + depth_bonus
                + speed_bonus
            )
            if z_rel > NOMINAL_Z - 0.012:
                height_r -= 5.0
            return height_r, height_err, target_z

        target_z = (
            Z_RUN
            if (moving_loco and self.cmd[0] > RUN_ABOVE_M_S)
            else (
                Z_TURN
                if (
                    moving_loco
                    and abs(self.cmd[2]) > 0.30
                    and cmd_speed < MOVING_ABOVE_M_S
                )
                else NOMINAL_Z
            )
        )
        height_err = float(z_rel - target_z)
        height_r = -40.0 * (height_err**2) + (
            1.5 * math.exp(-(height_err**2) / 0.0005) if moving_loco else 0.0
        )
        return height_r, height_err, target_z

    def _reward_loco_skill(
        self,
        turn_only,
        contacts,
        zs,
        xs_body,
        q,
        v_body,
        drift_sq,
        heading_err,
        f,
    ):
        cl, cr = contacts
        p_legs = (
            (self.phase % (2.0 * math.pi)) / (2.0 * math.pi),
            ((self.phase + math.pi) % (2.0 * math.pi)) / (2.0 * math.pi),
        )
        if turn_only:
            rw_t = self.rw["turn"]
            ref = turn_reference(self.phase, self.cmd[2])
            q_ref, z_ref, c_ref = ref["q_ref"], ref["z_ref"], ref["contact_ref"]
            w_j = np.array([2.0, 2.0, 1.8, 1.5, 1.0] * 2)
            ref_err = float(np.sum(w_j * ((q - q_ref) ** 2)))
            gait_prior_r = rw_t["ref_track_w"] * math.exp(-ref_err / 0.25)
            sw_clr = self._swing_clearance_reward(
                zs,
                z_ref,
                c_ref,
                contacts,
                p_legs,
                weight=rw_t["swing_clr_w"],
                sigma=0.012,
                floor_pen=55.0,
                floor_frac=0.72,
                drop_start=0.10,
                drop_end=0.32,
                drop_thresh=0.006,
            )
            lift_t = (
                float(np.clip((f.step_peak_z or 0.0) / 0.034, 0.0, 1.15))
                if f.step_peak_z is not None
                else 0.0
            )
            swing_r = sw_clr + (
                rw_t["lift_td_w"] * (lift_t**2) if f.step_peak_z is not None else 0.0
            )
            c_turn = 0.0
            for k in range(2):
                if bool(contacts[k]) == bool(c_ref[k]):
                    c_turn += 1.2
                elif c_ref[k] and (not contacts[k] or zs[k] > 0.005):
                    c_turn -= 2.0
                elif (not c_ref[k]) and contacts[k] and z_ref[k] > 0.006:
                    c_turn -= 3.0
                else:
                    c_turn -= 0.6
            contact_r = 0.8 * float(cl != cr) + c_turn
            air_time_r = (
                rw_t["air_time_w"] * f.air_bonus
                + rw_t["touchdown_air_w"] * f.touchdown_walk_air
            )
            sym_r = -4.0 * float((q[1] - q[6]) ** 2) - 0.2 * float(
                q[1] ** 2 + q[6] ** 2
            )
            d_excess = max(0.0, math.sqrt(drift_sq) - 0.04)
            x_center_pen = -25.0 * min(float(xs_body[0] ** 2 + xs_body[1] ** 2), 0.01)
            stand_r = (
                2.5 * math.exp(-drift_sq / 0.0016)
                - 80.0 * min(d_excess**2, 0.25)
                - 16.0 * min(d_excess, 0.40)
                - 30.0 * min(float(np.sum(v_body[:2] ** 2)), 0.25)
                + x_center_pen
            )
            return (
                gait_prior_r,
                swing_r,
                contact_r,
                air_time_r,
                sym_r,
                stand_r,
                rw_t["alive_r"],
            )

        rw_r = self.rw["run"]
        rough_lvl = self._rough_level
        running = self.cmd[0] > RUN_ABOVE_M_S
        ref = run_reference(self.phase, self.cmd[0], self.cmd[1], self.cmd[2])
        q_ref, z_ref, x_ref, c_ref = (
            ref["q_ref"],
            ref["z_ref"],
            ref["x_ref"],
            ref["contact_ref"],
        )
        if rough_lvl > 0.0:
            z_ref = [
                (z + 0.012 * rough_lvl if not c_ref[k] else z)
                for k, z in enumerate(z_ref)
            ]
        w_j = np.array([0.8, 2.0, 2.0, 2.0, 1.0] * 2)
        ref_err = float(np.sum(w_j * ((q - q_ref) ** 2)))
        gait_prior_r = (
            rw_r["ref_track_w"] * (1.0 - 0.35 * rough_lvl) * math.exp(-ref_err / 0.22)
        )
        sw_clr = self._swing_clearance_reward(
            zs,
            z_ref,
            c_ref,
            contacts,
            p_legs,
            weight=rw_r["swing_clr_w"] * (1.0 + 0.5 * rough_lvl),
            sigma=0.014,
            floor_pen=45.0,
            floor_frac=0.65,
        )
        foot_sep_r = self._foot_sep_reward(xs_body, x_ref, 0.050, 0.0035)
        stride_r = (
            float(np.clip(f.step_len / max(self.step_len_des, 0.05), 0.0, 1.20))
            if f.step_len is not None
            else 0.0
        )
        lift_r = (
            float(np.clip((f.step_peak_z or 0.0) / 0.036, 0.0, 1.20))
            if f.step_len is not None
            else 0.0
        )
        hdg_g = math.exp(-(heading_err**2) / 0.025)
        stride_td = (
            (hdg_g * rw_r["stride_td_w"] * (stride_r**2))
            if f.step_len is not None
            else 0.0
        )
        lift_td = (
            (hdg_g * rw_r["lift_td_w"] * (lift_r**2)) if f.step_len is not None else 0.0
        )
        dbl_flight_r = (
            (rw_r["dbl_flight_w"] * hdg_g * float((not cl) and (not cr)))
            if (not c_ref[0] and not c_ref[1])
            else 0.0
        )
        swing_r = sw_clr + (
            foot_sep_r + stride_td + lift_td + dbl_flight_r if running else 0.0
        )
        cmis_pen = -1.0 * (1.0 - 0.50 * rough_lvl)
        contact_r = 0.4 * float(cl != cr) + sum(
            0.4 if bool(contacts[k]) == bool(c_ref[k]) else cmis_pen for k in range(2)
        )
        air_time_r = (
            rw_r["air_time_w"] * f.air_bonus
            + rw_r["touchdown_air_w"] * f.touchdown_walk_air
        )
        sym_r = -3.0 * float((q[1] - q[6]) ** 2) - 0.8 * float(q[0] ** 2 + q[5] ** 2)
        return (
            gait_prior_r,
            swing_r,
            contact_r,
            air_time_r,
            sym_r,
            0.0,
            rw_r["alive_r"],
        )

    def _reward_static_skill(
        self,
        a,
        q,
        v_body,
        zs,
        xs_body,
        v_xy2,
        contacts,
        bouncing,
        squatting,
        standing_still,
        target_z,
        height_err,
        heading_err,
        drift_sq,
    ):
        d = self.d
        cl, cr = contacts
        v_xy_sq = float(np.sum(v_body[:2] ** 2))
        contact_r = (
            (1.0 * float(cl == cr) - 1.5 * float(cl != cr))
            if bouncing
            else 1.0 * float(cl and cr)
        )
        sym_r = (
            -5.0 * float((q[1] - q[6]) ** 2)
            - 0.5 * float(q[1] ** 2 + q[6] ** 2)
            - 2.0 * float(q[0] ** 2 + q[5] ** 2)
            - 3.0 * float(np.sum((q[2:5] - q[7:10]) ** 2))
        )
        if squatting:
            rw_q = self.rw["squat"]
            q_squat = squat_reference(self.cmd_dh)["q_ref"]
            gait_prior_r = rw_q["gait_prior_w"] * math.exp(
                -float(np.sum((q - q_squat) ** 2)) / 0.30
            )
            stand_r = (
                3.0
                * float(cl and cr)
                * math.exp(-drift_sq / 0.0002)
                * math.exp(-(heading_err**2) / 0.002)
                * math.exp(-v_xy_sq / 0.004)
                - 2.5 * min(drift_sq, 0.04)
                - 4.0 * min(heading_err**2, 0.25)
                - 2.0 * min(v_xy_sq, 0.25)
                - 0.5 * (v_xy2[0] + v_xy2[1])
                - (0.8 if not (cl and cr) else 0.0)
            )
            return gait_prior_r, 0.0, contact_r, 0.0, sym_r, stand_r, rw_q["alive_r"]

        if bouncing:
            rw_b = self.rw["bounce"]
            q_bounce = squat_reference(target_z - NOMINAL_Z, lean_scale=0.0)["q_ref"]
            gait_prior_r = rw_b["gait_prior_w"] * math.exp(
                -float(np.sum((q - q_bounce) ** 2)) / 0.18
            )
            stand_r = (
                3.0
                * float(cl and cr)
                * math.exp(-drift_sq / 0.0002)
                * math.exp(-(heading_err**2) / 0.002)
                * math.exp(-v_xy_sq / 0.005)
                - 6.0 * min(drift_sq, 0.05)
                - 16.0 * min(heading_err**2, 0.25)
                - 4.0 * min(v_xy_sq, 0.25)
                - 0.8 * (v_xy2[0] + v_xy2[1])
                - 8.0 * float((zs[0] - zs[1]) ** 2)
                - 20.0 * float((xs_body[0] - xs_body[1]) ** 2)
            )
            return gait_prior_r, 0.0, contact_r, 0.0, sym_r, stand_r, rw_b["alive_r"]

        rw_s = self.rw["stand"]
        qd_sq = float(np.sum(d.qvel[6:] ** 2))
        q_off_sq = float(np.sum((q - self.q0) ** 2))
        stand_r = (
            rw_s["still_w"]
            * float(cl and cr)
            * (0.5 * math.exp(-qd_sq / 6.0) + 0.5 * math.exp(-qd_sq / 0.30))
            * math.exp(-v_xy_sq / 0.008)
            + rw_s["heading_w"] * math.exp(-(heading_err**2) / 0.003)
            + rw_s["height_w"] * math.exp(-(height_err**2) / 0.0004)
            + rw_s["q_off_w"] * math.exp(-q_off_sq / 0.15)
            - 8.0 * v_xy_sq
            - 15.0 * drift_sq
            - 25.0 * (heading_err**2)
            - 0.08 * qd_sq
            - 1.5 * float(np.sum(a**2))
            - 1.5 * q_off_sq
            - 3.0 * float(q[0] ** 2 + q[5] ** 2)
            - 1.0 * (v_xy2[0] + v_xy2[1])
            - (0.8 if not (cl and cr) else 0.0)
        )
        alive_r = rw_s["alive_r"] if standing_still else 0.5
        return 0.0, 0.0, contact_r, 0.0, sym_r, stand_r, alive_r

    def _reward(self, a, f, contacts, fallen=False):
        d = self.d
        v_body = self._rot().T @ d.qvel[0:3]
        lin_err = float(np.sum((v_body[:2] - self.cmd[:2]) ** 2))
        yaw_err = float((d.qvel[5] - self.cmd[2]) ** 2)
        heading_err = _wrap_angle(self._torso_yaw() - self.target_yaw)
        cmd_speed = float(math.hypot(self.cmd[0], self.cmd[1]))
        moving_lin = cmd_speed > 0.05
        bouncing = self.cmd_bounce > 0.005
        squatting = self.cmd_dh < -0.015
        moving_loco = (self.gait_freq > 0.0) and (not bouncing)
        standing_still = (not moving_loco) and (not squatting) and (not bouncing)
        turn_only = (
            moving_loco and (abs(self.cmd[2]) > 0.30) and (cmd_speed < MOVING_ABOVE_M_S)
        )

        if moving_loco and (not turn_only) and self.cmd[0] <= RUN_ABOVE_M_S:
            return self._reward_walk(
                a, f, contacts, fallen, v_body, lin_err, yaw_err, heading_err
            )

        rw_g = self.rw["general"]
        height_r, height_err, target_z = self._reward_height_profile(
            bouncing, squatting, moving_loco, cmd_speed
        )
        if moving_lin:
            ux, uy = self.cmd[0] / cmd_speed, self.cmd[1] / cmd_speed
            v_proj = float(v_body[0] * ux + v_body[1] * uy)
            v_perp = float(-v_body[0] * uy + v_body[1] * ux)
            progress_r = (
                rw_g["progress_w"]
                * float(np.clip(v_proj, -0.2, cmd_speed))
                / max(cmd_speed, 0.15)
            )
            if v_proj < 0.35 * cmd_speed:
                progress_r -= 1.5
            straight_r = -rw_g["straight_w"] * (v_perp**2)
            dvx_pen_run = (
                -120.0
                * min((float(v_body[0]) - float(self.prev_v_body[0])) ** 2, 0.015)
                if self.cmd[0] > RUN_ABOVE_M_S
                else 0.0
            )
            track_lin_r = 4.5 * math.exp(-lin_err / 0.014) - 6.0 * lin_err + dvx_pen_run
        else:
            progress_r = 0.0
            straight_r = 0.0
            track_lin_r = 1.5 * math.exp(-lin_err / 0.03) - 1.5 * lin_err

        if moving_loco:
            if turn_only:
                track_yaw_r = self.rw["turn"]["track_yaw_w"] * math.exp(
                    -yaw_err / 0.10
                ) - 3.0 * min(yaw_err, 2.0)
            elif self.cmd[0] > RUN_ABOVE_M_S:
                track_yaw_r = self.rw["run"]["track_yaw_w"] * math.exp(
                    -yaw_err / 0.06
                ) - 2.0 * min(yaw_err, 1.5)
            else:
                track_yaw_r = 2.5 * math.exp(-yaw_err / 0.12) - 0.8 * yaw_err
            if abs(self.cmd[2]) > 0.30 and math.copysign(1.0, self.cmd[2]) * float(
                d.qvel[5]
            ) < 0.3 * abs(self.cmd[2]):
                track_yaw_r -= 1.0
        else:
            track_yaw_r = -0.8 * yaw_err

        if self.cmd[0] > 0.25:
            heading_r = self.rw["run"]["heading_w"] * math.exp(
                -(heading_err**2) / 0.010
            ) - 40.0 * min(heading_err**2, 0.25)
        elif turn_only:
            heading_r = self.rw["turn"]["heading_w"] * math.exp(
                -(heading_err**2) / 0.012
            ) - 25.0 * min(heading_err**2, 0.25)
        else:
            hdg_pen = 3.0 if abs(self.cmd[2]) > 0.30 else (18.0 if bouncing else 10.0)
            heading_r = 1.5 * math.exp(-(heading_err**2) / 0.04) - hdg_pen * min(
                heading_err**2, 0.25
            )

        g = self._gravity_body()
        if self.cmd[0] > 0.25:
            g_target_x = 0.12
        elif squatting:
            g_target_x = 0.15 * float(np.clip(abs(self.cmd_dh) / 0.064, 0.0, 1.0))
        else:
            g_target_x = 0.0
        cl, cr = contacts
        zs, ys_body, v_xy2, up_zs, xs_body = self._foot_site_state()
        rough_lvl = self._rough_level
        spacing_r = -2.0 * ((abs(ys_body[0] - ys_body[1]) - 0.12) ** 2)
        foot_flat_r = (
            -2.5 * (1.0 - 0.65 * rough_lvl) * ((1.0 - up_zs[0]) + (1.0 - up_zs[1]))
            + self._terrain_clear_penalty()
        )
        torso_angvel_r = (-0.50 if turn_only else -0.20) * float(
            d.qvel[3] ** 2 + d.qvel[4] ** 2
        )
        drift_sq = (float(d.qpos[0]) - self.anchor_xy[0]) ** 2 + (
            float(d.qpos[1]) - self.anchor_xy[1]
        ) ** 2
        q = d.qpos[7:]

        if moving_loco:
            gait_prior_r, swing_r, contact_r, air_time_r, sym_r, stand_r, alive_r = (
                self._reward_loco_skill(
                    turn_only,
                    contacts,
                    zs,
                    xs_body,
                    q,
                    v_body,
                    drift_sq,
                    heading_err,
                    f,
                )
            )
        else:
            gait_prior_r, swing_r, contact_r, air_time_r, sym_r, stand_r, alive_r = (
                self._reward_static_skill(
                    a,
                    q,
                    v_body,
                    zs,
                    xs_body,
                    v_xy2,
                    contacts,
                    bouncing,
                    squatting,
                    standing_still,
                    target_z,
                    height_err,
                    heading_err,
                    drift_sq,
                )
            )

        slip_r = -0.20 * (float(cl) * v_xy2[0] + float(cr) * v_xy2[1])
        energy_pwr_coef = (
            self.rw["stand"]["energy_pwr_coef"]
            if standing_still
            else (
                self.rw["bounce"]["energy_pwr_coef"]
                if bouncing
                else (
                    self.rw["squat"]["energy_pwr_coef"]
                    if squatting
                    else (
                        self.rw["turn"]["energy_pwr_coef"]
                        if turn_only
                        else self.rw["run"]["energy_pwr_coef"]
                    )
                )
            )
        )
        torque_sq_coef = 0.5e-3 if squatting else (1.0e-3 if bouncing else 3.0e-3)
        energy_r = -energy_pwr_coef * f.power_w - torque_sq_coef * float(
            np.sum(d.actuator_force**2)
        )
        d1 = float(np.sum((a - self.last_act) ** 2))
        d2 = float(np.sum((a - 2.0 * self.last_act + self.prev_last_act) ** 2))
        ar_mult = 1.5 if standing_still else 1.0
        action_rate_r = ar_mult * (-0.10 * d1 - 0.06 * d2)
        upright_coef = 2.0 if turn_only else 3.5
        if moving_loco and (not turn_only) and self.cmd[0] > RUN_ABOVE_M_S:
            g_run_x = 0.12 * (1.0 - 0.60 * rough_lvl)
            upright_term = (
                2.5 * math.exp(-((g[0] - g_run_x) ** 2) / 0.004)
                - 12.0 * min((g[0] - g_run_x) ** 2, 0.10)
                - 6.0 * float(g[1] ** 2)
                + torso_angvel_r
            )
        else:
            upright_term = (
                -upright_coef * float((g[0] - g_target_x) ** 2 + g[1] ** 2)
                + torso_angvel_r
            )

        terms = {
            "progress": progress_r,
            "straight": straight_r,
            "heading": heading_r,
            "track_lin": track_lin_r,
            "track_yaw": track_yaw_r,
            "upright": upright_term,
            "height": height_r,
            "gait_prior": gait_prior_r,
            "swing": swing_r,
            "contact": contact_r,
            "air_time": air_time_r,
            "spacing": spacing_r,
            "foot_flat": foot_flat_r,
            "slip": slip_r,
            "sym": sym_r,
            "stand": stand_r,
            "energy": energy_r,
            "action_rate": action_rate_r,
            "joint_vel": -2e-4 * float(np.sum(d.qvel[6:] ** 2)),
            "alive": alive_r,
            "fall": rw_g["fall_penalty"] * (1.0 + 2.0 * rough_lvl) if fallen else 0.0,
        }
        info = self._build_reward_info(
            terms, f, heading_err, lin_err, height_err, v_body
        )
        return sum(terms.values()), info

    def _fallen(self):
        g = self._gravity_body()
        z_rel = float(self.d.qpos[2]) - self._terrain_z(
            float(self.d.qpos[0]), float(self.d.qpos[1])
        )
        return z_rel < NOMINAL_Z - 0.095 or g[2] > -0.7


def selftest():
    """Config policy contract reaches the env, and every task survives a random-action smoke rollout."""
    policy = json.loads((HERE.parent / "config" / "bunny.json").read_text())["policy"]
    gait = policy["gait"]
    new = policy["action_filter_new"]
    env = BunnyEnv(seed=1, task="stand", randomize=False)
    env.reset()
    env.step(np.ones(ACT_DIM))
    want = np.tile(policy["action_scale_rad"], 2) * new
    assert np.allclose(env.d.ctrl - env.q0, want), (
        "ACTION_SCALE or action filter not from config"
    )
    env.set_command(0.0, 0.0, 0.8)
    assert env.gait_freq == gait["turn_freq_hz"]
    env.set_command(0.0, 0.0, 0.0, bounce=0.03)
    assert env.gait_freq == gait["bounce_freq_hz"]
    for v, g in ((0.16, gait["walk"]), (0.5, gait["run"])):
        env.set_command(v, 0.0, 0.0)
        lo, hi = g["freq_hz"]
        assert lo <= env.gait_freq <= hi and env.step_len_des <= g["step_len_max_m"]
    rng = np.random.default_rng(0)
    for task in TASKS:
        env = BunnyEnv(seed=1, task=task)
        o = env.reset()
        assert o.shape == (OBS_DIM,) and env.privileged_obs(o).shape == (PRIV_DIM,)
        for _ in range(200):
            o, r, done, _ = env.step(rng.uniform(-1.0, 1.0, ACT_DIM))
            assert np.isfinite(o).all() and math.isfinite(r)
            if done:
                env.reset()
    print("bunny_env selftest: PASS")


if __name__ == "__main__":
    selftest()
