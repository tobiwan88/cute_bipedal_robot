"""Numerical model of the P08 outer skin and its inner offset (used by gen_shell.py and gen_head.py).

Outer skin = superellipse sections x = a sgn(cos t)|cos t|^(2/n), y = b sgn(sin t)|sin t|^(2/n) at height z, with
a(z), b(z) from the eight config sections of gen_shell.py (rim, widest line, face, crown f(t), cap) joined by a
natural cubic spline over the chord length of each profile (the SolidCraft loft follows that within ~0.1 mm,
measured on the 0.55 export) and n(z) a monotone C1 cubic through the section exponents (a kink makes the kernel loft wiggle). The loft is built through dense
sections of this model (gap <= SECTION_GAP), so the kernel surface and the model agree closely.
Inner skin: the outer surface moved in by the wall along its 3D normal (grad of |x/a|^n + |y/b|^n at fixed z,
z-derivative numerical), cut at each inner section height and fitted with a superellipse that stays inside the
offset curve (a, b at the axes; the largest exponent with every offset point on or outside it). numpy only.
"""
import json
import math
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..", "..", "..")
# The kernel loft through the dense sections still differs from this model by up to ~0.05 mm in wall (0.55 export,
# z 6.6 and z 80 corners): the inner offset uses wall + FIT_MARGIN so the measured wall stays >= wall (head check 1).
FIT_MARGIN = 0.06         # mm, modelling allowance, not a design size
SECTION_GAP = 5.0        # mm, largest gap between loft sections (D47: wall along the normal on every station)


def load_cfg():
    return json.load(open(os.path.join(ROOT, "config", "pebble_walker.json")))


def _pchip(xs, ys):
    """Monotone cubic (Fritsch-Carlson): C1, no overshoot, flat where the data is flat (plan exponent n(z))."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    h, dl = np.diff(xs), np.diff(ys) / np.diff(xs)
    m = np.zeros(len(xs))
    for i in range(1, len(xs) - 1):
        if dl[i - 1] * dl[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / dl[i - 1] + w2 / dl[i])
    m[0], m[-1] = (dl[0] if len(dl) else 0), (dl[-1] if len(dl) else 0)
    if dl[0] * dl[min(1, len(dl) - 1)] <= 0:
        m[0] = 0.0
    if dl[-1] * dl[max(-2, -len(dl))] <= 0:
        m[-1] = 0.0

    def ev(x):
        x = np.asarray(x, float)
        i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
        t = np.clip((x - xs[i]) / h[i], 0, 1)
        h00, h10, h01, h11 = 2 * t ** 3 - 3 * t ** 2 + 1, t ** 3 - 2 * t ** 2 + t, -2 * t ** 3 + 3 * t ** 2, t ** 3 - t ** 2
        return h00 * ys[i] + h10 * h[i] * m[i] + h01 * ys[i + 1] + h11 * h[i] * m[i + 1]
    return ev


def _nat_spline(xs, ys):
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    n, h = len(xs) - 1, np.diff(xs)
    M = np.zeros((n + 1, n + 1))
    r = np.zeros(n + 1)
    M[0, 0] = M[n, n] = 1
    for i in range(1, n):
        M[i, i - 1], M[i, i], M[i, i + 1] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        r[i] = 3 * ((ys[i + 1] - ys[i]) / h[i] - (ys[i] - ys[i - 1]) / h[i - 1])
    c = np.linalg.solve(M, r)

    def ev(x):
        x = np.asarray(x, float)
        i = np.clip(np.searchsorted(xs, x) - 1, 0, n - 1)
        dx = x - xs[i]
        b = (ys[i + 1] - ys[i]) / h[i] - h[i] * (2 * c[i] + c[i + 1]) / 3
        d = (c[i + 1] - c[i]) / (3 * h[i])
        return ys[i] + b * dx + c[i] * dx ** 2 + d * dx ** 3
    return ev


class ShellModel:
    def __init__(self, C=None):
        C = C or load_cfg()
        S, PV = C["shell"], C["pelvis"]
        self.S = S
        H, zw, ce = S["height"], S["z_widest"], S["crown_exp"]
        self.H, self.zw = H, zw
        a0, b0 = PV["depth_x"] / 2 + S["rim_offset"], PV["width_y"] / 2 + S["rim_offset"]
        am, bm = S["depth_x"] / 2, S["width_y"] / 2
        zf = S["face_z_frac"] * H
        f = lambda t: (1 - t ** ce) ** (1 / ce)
        T = [None, None, None, (zf - zw) / (H - zw), 0.5, 0.75, 0.9, None]
        self.Z = [0, zw / 2, zw, zf] + [zw + t * (H - zw) for t in T[4:7]] + [H]
        self.A = [a0, am - (am - a0) * 0.25, am] + [am * f(t) for t in T[3:7]] + [S["cap_d"][1] / 2]
        self.B = [b0, bm - (bm - b0) * 0.25, bm] + [bm * f(t) for t in T[3:7]] + [S["cap_d"][0] / 2]
        nr, nl, nh = S["plan_n_rim"], S["plan_n_low"], S["plan_n_high"]
        self.N = [nr, (nr + nl) / 2, nl, nl, nh, nh, nh, nh]
        self._n = _pchip(self.Z, self.N)    # C1 in z: a kink in n(z) makes the kernel loft wiggle (0.2 mm at z 78)
        self._prof = []
        for R in (self.A, self.B):          # chord-length spline of each profile (z, R)
            s = np.concatenate([[0], np.cumsum(np.hypot(np.diff(self.Z), np.diff(R)))])
            sz, sr = _nat_spline(s, self.Z), _nat_spline(s, R)
            ss = np.linspace(0, s[-1], 40001)
            self._prof.append((sz(ss), sr(ss)))

    # ---- outer model
    def abn(self, z):
        z = np.asarray(z, float)
        a = np.interp(z, *self._prof[0])
        b = np.interp(z, *self._prof[1])
        n = self._n(np.clip(z, self.Z[0], self.Z[-1]))
        return a, b, n

    def outer_z(self):
        """Section heights: the eight config sections plus even fill-ins so no gap exceeds SECTION_GAP."""
        zs = []
        for z0, z1 in zip(self.Z[:-1], self.Z[1:]):
            k = max(1, math.ceil((z1 - z0) / SECTION_GAP - 1e-9))
            zs += [z0 + (z1 - z0) * i / k for i in range(k)]
        return zs + [self.Z[-1]]

    @staticmethod
    def curve(a, b, n, t):
        c, s = np.cos(t), np.sin(t)
        return a * np.sign(c) * np.abs(c) ** (2 / n), b * np.sign(s) * np.abs(s) ** (2 / n)

    def G(self, x, y, z):
        a, b, n = self.abn(z)
        return np.abs(x / a) ** n + np.abs(y / b) ** n - 1

    def normal(self, x, y, z, dz=0.05):
        a, b, n = self.abn(z)
        gx = n * np.sign(x) * np.abs(x) ** (n - 1) / a ** n
        gy = n * np.sign(y) * np.abs(y) ** (n - 1) / b ** n
        z1, z0 = np.minimum(z + dz, self.H), z - dz            # below the rim the model is the rim section (vertical)
        gz = (self.G(x, y, z1) - self.G(x, y, z0)) / (z1 - z0)
        g = np.stack([gx, gy, gz], -1)
        return g / np.linalg.norm(g, axis=-1, keepdims=True)

    def point_on(self, x, z, side=1):
        """Outer skin point (x, y, z) with y on the given side (|x| < a(z))."""
        a, b, n = self.abn(z)
        y = b * max(1 - abs(x / a) ** n, 0.0) ** (1 / n)
        return np.array([x, side * y, z])

    def ray_hit(self, p0, d, s_max=200.0):
        """First crossing of the line p0 + s d (s >= 0, going from inside out) with the outer skin (bisection on G)."""
        p0, d = np.asarray(p0, float), np.asarray(d, float) / np.linalg.norm(d)
        g = lambda s: float(self.G(*(p0 + s * d)[:2], np.clip((p0 + s * d)[2], 0, self.H)))
        lo, hi = 0.0, s_max
        if g(lo) > 0:
            raise ValueError("ray start is outside the skin")
        ss = np.linspace(0, s_max, 2001)
        for s in ss[1:]:
            if g(s) > 0:
                hi = s
                break
            lo = s
        for _ in range(60):
            m = (lo + hi) / 2
            lo, hi = (m, hi) if g(m) <= 0 else (lo, m)
        return p0 + hi * d

    # ---- inner offset
    def inner_sections(self, wall, z_list, nt=721, nz=1200):
        """[(z, a, b, n)] superellipses inside the inner offset surface at each height in z_list."""
        t = np.linspace(0, math.pi / 2, nt)            # one quadrant (both planes are symmetry planes)
        zs = np.linspace(-2 * wall - 2, self.H, nz)
        a, b, n = self.abn(zs)
        X = a[:, None] * np.cos(t)[None] ** (2 / n[:, None])
        Y = b[:, None] * np.sin(t)[None] ** (2 / n[:, None])
        Zg = np.broadcast_to(zs[:, None], X.shape)
        N = self.normal(X, Y, Zg)
        Q = np.stack([X, Y, Zg], -1) - (wall + FIT_MARGIN) * N
        # the flat cap: its offset is the plane H - wall (inner points from the top section moved straight down)
        out = []
        for zi in z_list:
            pts = []
            for j in range(nt):
                qz = Q[:, j, 2]
                k = np.nonzero((qz[:-1] - zi) * (qz[1:] - zi) <= 0)[0]
                if len(k):
                    k = k[-1]
                    w = (zi - qz[k]) / (qz[k + 1] - qz[k]) if qz[k + 1] != qz[k] else 0.0
                    pts.append(Q[k, j, :2] + w * (Q[k + 1, j, :2] - Q[k, j, :2]))
            pts = np.array(pts)
            if len(pts) < nt // 2:
                raise ValueError(f"inner section z {zi}: offset surface not found")
            ai = pts[:, 0].max()
            bi = pts[:, 1].max()
            px, py = np.clip(pts[:, 0] / ai, 0, 1), np.clip(pts[:, 1] / bi, 0, 1)
            lo, hi = 1.2, 12.0
            ok = lambda nn: np.min(px ** nn + py ** nn) >= 1 - 1e-9
            if not ok(lo):
                raise ValueError(f"inner section z {zi}: no superellipse fits")
            for _ in range(50):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if ok(m) else (lo, m)
            out.append((zi, float(ai), float(bi), float(lo)))
        return out
