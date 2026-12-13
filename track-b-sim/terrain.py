"""Procedural terrain generator (heightfield + obstacle box pool) for B.U.N.N.Y.

Provides CPU-fast rough ground (slopes, waves, bumps) and discrete obstacles
(cables/bars, curbs, stepping blocks, wedges) with analytical terrain_z(x, y)
and body-frame height-scan queries for the privileged critic.
"""

from __future__ import annotations

import math
from typing import Any

import mujoco as _mujoco_mod
import numpy as np

mujoco: Any = _mujoco_mod

TERRAIN_MODES = ("flat", "rough", "obstacles", "gauntlet")

# Heightfield geometry: 240x240 grid over 24m x 24m (10 cm/cell)
HF_NROW = 240
HF_NCOL = 240
HF_HALF_X = 12.0
HF_HALF_Y = 12.0
HF_Z_TOP = 0.80
HF_Z_BASE = 0.10

# Pre-allocated obstacle box pool in bunny.xml
NUM_OBSTACLES = 16
PARK_Z = -5.0

# Privileged critic local height scan grid in torso body frame (5 x 5 = 25 pts)
SCAN_XS = np.array([-0.16, -0.04, 0.08, 0.22, 0.36], dtype=np.float64)
SCAN_YS = np.array([-0.20, -0.10, 0.0, 0.10, 0.20], dtype=np.float64)
HEIGHT_SCAN_DIM = len(SCAN_XS) * len(SCAN_YS)


class TerrainManager:
    """Manages MuJoCo heightfield + obstacle pool and fast height queries."""

    def __init__(self, model, mode: str = "flat", level: float = 0.0):
        if mode not in TERRAIN_MODES:
            raise ValueError(f"terrain must be one of {TERRAIN_MODES}, got {mode!r}")
        self.m = model
        self.mode = mode
        self.level = float(np.clip(level, 0.0, 1.0))

        self.floor_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, "floor")
        self.hf_geom_id = mujoco.mj_name2id(
            model, mujoco.mjtObj.mjOBJ_GEOM, "terrain_hf"
        )
        self.hf_id = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_HFIELD, "terrain_hf")
        self.obs_ids: list[int] = []
        for i in range(NUM_OBSTACLES):
            gid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f"obs_{i:02d}")
            if gid >= 0:
                self.obs_ids.append(gid)

        self.terrain_geoms: set[int] = {self.floor_id}
        if self.hf_geom_id >= 0:
            self.terrain_geoms.add(self.hf_geom_id)
        self.terrain_geoms.update(self.obs_ids)

        # Cached elevation field in world Z (meters), shape (HF_NROW, HF_NCOL)
        # Row index corresponds to Y (-HF_HALF_Y..+HF_HALF_Y), col to X (-HF_HALF_X..+HF_HALF_X)
        self._z_grid = np.zeros((HF_NROW, HF_NCOL), dtype=np.float64)
        self._hf_active = False
        self._boxes: list[tuple[float, float, float, float, float, float]] = []
        # Each active box: (cx, cy, hx, hy, top_z, yaw)

        xs = np.linspace(-HF_HALF_X, HF_HALF_X, HF_NCOL)
        ys = np.linspace(-HF_HALF_Y, HF_HALF_Y, HF_NROW)
        self._gx, self._gy = np.meshgrid(xs, ys)

        # Precompute local scan offsets
        sx, sy = np.meshgrid(SCAN_XS, SCAN_YS, indexing="ij")
        self._scan_dx = sx.ravel()
        self._scan_dy = sy.ravel()

    @property
    def is_flat(self) -> bool:
        return self.mode == "flat" or self.level <= 1e-6

    def set_config(self, mode: str, level: float) -> None:
        if mode not in TERRAIN_MODES:
            raise ValueError(f"terrain must be one of {TERRAIN_MODES}, got {mode!r}")
        self.mode = mode
        self.level = float(np.clip(level, 0.0, 1.0))

    def reset(self, rng: np.random.Generator) -> None:
        """Generate a new terrain layout in-place on the MuJoCo model."""
        self._boxes.clear()
        if self.is_flat or self.hf_geom_id < 0 or self.hf_id < 0:
            self._set_flat()
            return

        lvl = self.level
        # Disable flat plane collision & visibility; enable heightfield
        self.m.geom_sameframe[self.floor_id] = 0
        self.m.geom_pos[self.floor_id, 2] = PARK_Z
        self.m.geom_contype[self.floor_id] = 0
        self.m.geom_conaffinity[self.floor_id] = 0
        self.m.geom_rgba[self.floor_id, 3] = 0.0
        self.m.geom_contype[self.hf_geom_id] = 1
        self.m.geom_conaffinity[self.hf_geom_id] = 3
        self.m.geom_rgba[self.hf_geom_id, 3] = 1.0
        self._hf_active = True

        # Build continuous elevation grid (rolling hills + undulations + fine roughness)
        z = np.zeros((HF_NROW, HF_NCOL), dtype=np.float64)
        use_hf = self.mode in ("rough", "gauntlet") or (
            self.mode == "obstacles" and lvl > 0.25
        )
        if use_hf:
            rough_scale = 0.55 if self.mode == "obstacles" else 1.0
            # Rolling hills (wavelength 4.0-7.5 m, combined max slope ~6-7 deg at level=1.0)
            for _ in range(2):
                wl = float(rng.uniform(4.0, 7.5))
                k = 2.0 * math.pi / wl
                ang = float(rng.uniform(0.0, 2.0 * math.pi))
                kx, ky = k * math.cos(ang), k * math.sin(ang)
                amp = float(rng.uniform(0.015, 0.035)) * lvl * rough_scale
                ph = float(rng.uniform(0.0, 2.0 * math.pi))
                z += amp * (np.sin(kx * self._gx + ky * self._gy + ph) - math.sin(ph))

            # Medium undulations (wavelength 1.4-2.8 m, ~4-10 mm bumps)
            for _ in range(2):
                amp = float(rng.uniform(0.003, 0.008)) * lvl * rough_scale
                kx = float(rng.uniform(2.2, 4.5)) * (
                    1.0 if rng.random() < 0.5 else -1.0
                )
                ky = float(rng.uniform(2.0, 4.0)) * (
                    1.0 if rng.random() < 0.5 else -1.0
                )
                ph = float(rng.uniform(0.0, 2.0 * math.pi))
                z += amp * (np.sin(kx * self._gx + ky * self._gy + ph) - math.sin(ph))

            # Smooth fine roughness (~5-8 mm bumps at level=1.0, double box-blurred)
            fine = rng.normal(0.0, 1.0, size=(HF_NROW, HF_NCOL))
            for _ in range(2):
                fine = (
                    fine
                    + np.roll(fine, 1, 0)
                    + np.roll(fine, -1, 0)
                    + np.roll(fine, 1, 1)
                    + np.roll(fine, -1, 1)
                ) / 5.0
            z += 0.009 * fine * lvl * rough_scale

        # Gentle smoothstep spawn pad (0.25..0.75 m) around (0, 0)
        r = np.sqrt(self._gx**2 + self._gy**2)
        t_pad = np.clip((r - 0.25) / 0.50, 0.0, 1.0)
        pad_blend = t_pad * t_pad * (3.0 - 2.0 * t_pad)
        z = z * pad_blend

        # Shift & normalize into MuJoCo hfield [0, 1] range
        z_min = float(z.min())
        z_max = float(z.max())
        span = max(z_max - z_min, 1e-4)
        if span > HF_Z_TOP * 0.9:
            z = z * (HF_Z_TOP * 0.9 / span)
            z_min = float(z.min())
        # Place hfield base at z_min so world_z = z_min + hfield_data * HF_Z_TOP
        hf_data = np.clip((z - z_min) / HF_Z_TOP, 0.0, 1.0).astype(np.float32)
        adr = int(self.m.hfield_adr[self.hf_id])
        self.m.hfield_data[adr : adr + HF_NROW * HF_NCOL] = hf_data.ravel()
        self.m.geom_pos[self.hf_geom_id] = [0.0, 0.0, z_min]
        self._z_grid = z_min + hf_data.astype(np.float64) * HF_Z_TOP

        # Park all obstacles first, then place active ones for obstacles/gauntlet
        for gid in self.obs_ids:
            self.m.geom_pos[gid] = [0.0, 0.0, PARK_Z]

        if self.mode in ("obstacles", "gauntlet") and self.obs_ids:
            self._place_obstacles(rng, lvl)

    def _set_flat(self) -> None:
        self._hf_active = False
        self._z_grid.fill(0.0)
        self.m.geom_pos[self.floor_id, 2] = 0.0
        self.m.geom_contype[self.floor_id] = 1
        self.m.geom_conaffinity[self.floor_id] = 3
        self.m.geom_rgba[self.floor_id, 3] = 1.0
        if self.hf_geom_id >= 0:
            self.m.geom_pos[self.hf_geom_id, 2] = PARK_Z
            self.m.geom_contype[self.hf_geom_id] = 0
            self.m.geom_conaffinity[self.hf_geom_id] = 0
            self.m.geom_rgba[self.hf_geom_id, 3] = 0.0
        for gid in self.obs_ids:
            self.m.geom_pos[gid] = [0.0, 0.0, PARK_Z]

    def _place_obstacles(self, rng: np.random.Generator, lvl: float) -> None:
        """Scatter bars/cables, low curbs, and stepping blocks along forward paths."""
        n_active = min(len(self.obs_ids), max(4, round(6 + 10 * lvl)))
        # Place obstacles along +X (primary run corridor) and around the arena
        x_cursor = 0.55
        for idx in range(n_active):
            gid = self.obs_ids[idx]
            if idx < n_active - 4:
                # Forward corridor obstacles (bars, curbs, stepping plates) out to ~9m
                cx = x_cursor + float(rng.uniform(-0.08, 0.14))
                x_cursor += float(rng.uniform(0.55, 0.85))
                cy = float(rng.uniform(-0.40, 0.40))
            else:
                # Off-axis obstacles for turning / drifting recovery
                ang = float(rng.uniform(0.0, 2.0 * math.pi))
                rad = float(rng.uniform(0.85, 5.5))
                cx = rad * math.cos(ang)
                cy = rad * math.sin(ang)

            kind = int(rng.integers(0, 3))
            if kind == 0:
                # Cable / threshold bar (thin in X, wide in Y, 6..16 mm high)
                hx = float(rng.uniform(0.025, 0.055))
                hy = float(rng.uniform(0.35, 0.70))
                h = float(rng.uniform(0.006, 0.016)) * (0.4 + 0.6 * lvl)
                yaw = float(rng.uniform(-0.25, 0.25))
            elif kind == 1:
                # Low curb / plank (0.14..0.28 m deep, 8..20 mm high)
                hx = float(rng.uniform(0.07, 0.15))
                hy = float(rng.uniform(0.30, 0.65))
                h = float(rng.uniform(0.008, 0.020)) * (0.4 + 0.6 * lvl)
                yaw = float(rng.uniform(-0.20, 0.20))
            else:
                # Stepping block / cobblestone pad (8..22 mm high)
                hx = float(rng.uniform(0.08, 0.16))
                hy = float(rng.uniform(0.08, 0.18))
                h = float(rng.uniform(0.008, 0.022)) * (0.4 + 0.6 * lvl)
                yaw = float(rng.uniform(-0.5, 0.5))

            base_z = self._hfield_z(cx, cy)
            hz = 0.5 * (h + 0.02)  # embed 20 mm into ground so no gaps on slopes
            cz = base_z + h - hz
            self.m.geom_size[gid] = [hx, hy, hz]
            self.m.geom_pos[gid] = [cx, cy, cz]
            self.m.geom_quat[gid] = [math.cos(0.5 * yaw), 0.0, 0.0, math.sin(0.5 * yaw)]
            self._boxes.append((cx, cy, hx, hy, base_z + h, yaw))

    def _hfield_z(self, x: float, y: float) -> float:
        if not self._hf_active:
            return 0.0
        u = (x + HF_HALF_X) / (2.0 * HF_HALF_X) * (HF_NCOL - 1)
        v = (y + HF_HALF_Y) / (2.0 * HF_HALF_Y) * (HF_NROW - 1)
        u = float(np.clip(u, 0.0, HF_NCOL - 1.001))
        v = float(np.clip(v, 0.0, HF_NROW - 1.001))
        c0 = int(u)
        r0 = int(v)
        du = u - c0
        dv = v - r0
        g = self._z_grid
        z00 = g[r0, c0]
        z10 = g[r0, c0 + 1]
        z01 = g[r0 + 1, c0]
        z11 = g[r0 + 1, c0 + 1]
        return float(
            (1.0 - dv) * ((1.0 - du) * z00 + du * z10)
            + dv * ((1.0 - du) * z01 + du * z11)
        )

    def terrain_z(self, x: float, y: float) -> float:
        """World-frame ground elevation at (x, y), including active obstacles."""
        if not self._hf_active and not self._boxes:
            return 0.0
        z = self._hfield_z(x, y)
        for cx, cy, hx, hy, top_z, yaw in self._boxes:
            dx = x - cx
            dy = y - cy
            if abs(dx) > hx + hy + 0.02 or abs(dy) > hx + hy + 0.02:
                continue
            cyaw = math.cos(-yaw)
            syaw = math.sin(-yaw)
            lx = cyaw * dx - syaw * dy
            ly = syaw * dx + cyaw * dy
            if abs(lx) <= hx and abs(ly) <= hy and top_z > z:
                z = top_z
        return z

    def height_scan(self, x: float, y: float, yaw: float, ref_z: float) -> np.ndarray:
        """25-D local ground height scan relative to ref_z in torso body frame."""
        if not self._hf_active and not self._boxes:
            return np.full(HEIGHT_SCAN_DIM, -ref_z, dtype=np.float32)
        cy = math.cos(yaw)
        sy = math.sin(yaw)
        wx = x + cy * self._scan_dx - sy * self._scan_dy
        wy = y + sy * self._scan_dx + cy * self._scan_dy
        out = np.empty(HEIGHT_SCAN_DIM, dtype=np.float32)
        for i in range(HEIGHT_SCAN_DIM):
            out[i] = float(self.terrain_z(float(wx[i]), float(wy[i])) - ref_z)
        return out
