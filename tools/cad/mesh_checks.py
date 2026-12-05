#!/usr/bin/env python3
"""Mesh geometry for the head checks of tools/cad/sc_build.py (standard library + numpy only).

STL reader, a bucketed ray caster and point-to-mesh distances on the exported meshes:
  wall(mesh, ...)        wall along the inward surface normal: a ray from each sample point along -n to the first
                         face it leaves through. A sample counts only when that exit face looks back along the ray
                         (cos >= EXIT_COS), i.e. the ray crossed the wall and did not leave through the side of an
                         opening or a rim (those samples are "edge" samples and are counted, not judged).
  crossings(mesh, ...)   surface crossings along a line (material along a boss axis, holes near a boss).
  min_distance(a, b)     smallest distance from sample points of one mesh to the faces of another (sweeps).
Method notes: Moller-Trumbore ray / triangle test; triangles bucketed on a grid with their box grown by the ray
length, so each ray is tested against the triangles of its own cell only. Point-triangle distance after Ericson,
Real-Time Collision Detection 5.1.5. Selftest: known answers on a box shell and on two spheres.
"""
import math
import struct
import sys
from pathlib import Path

import numpy as np

SLIVER_MM2 = 0.02        # faces below this area are not sampled (needle triangles at loft seams, normal unreliable)
EXIT_COS = 0.85           # exit face within ~32 deg of the ray: the ray crossed the wall (not an opening side)


def read_stl(path):
    """(n, 3, 3) float64 triangles from a binary or ASCII STL."""
    b = Path(path).read_bytes()
    if len(b) >= 84:
        n = struct.unpack("<I", b[80:84])[0]
        if 84 + 50 * n == len(b):
            rec = np.frombuffer(b, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)
            return rec["v"].astype(np.float64)
    v = [list(map(float, ln.split()[1:4])) for ln in b.decode(errors="replace").splitlines() if ln.strip().startswith("vertex")]
    return np.array(v, float).reshape(-1, 3, 3)


def write_stl(path, tris):
    tris = np.asarray(tris, np.float32)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    rec = np.zeros(len(tris), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    rec["n"], rec["v"] = n, tris
    Path(path).write_bytes(b"mesh_checks STL".ljust(80, b" ") + struct.pack("<I", len(tris)) + rec.tobytes())


class Mesh:
    def __init__(self, tris):
        self.t = np.asarray(tris, float)
        e1, e2 = self.t[:, 1] - self.t[:, 0], self.t[:, 2] - self.t[:, 0]
        c = np.cross(e1, e2)
        a2 = np.linalg.norm(c, axis=1)
        keep = a2 > 1e-12
        self.t, c, a2 = self.t[keep], c[keep], a2[keep]
        self.n = c / a2[:, None]
        self.area = a2 / 2
        self.lo, self.hi = self.t.min((0, 1)), self.t.max((0, 1))
        self._grid = None

    def transformed(self, R, p):
        return Mesh(self.t @ np.asarray(R).T + np.asarray(p))

    def samples(self, density=1.0, rng=None):
        """Area-uniform points (density per mm2, at least the centroid of every face) -> (points, normals, face idx)."""
        rng = rng or np.random.default_rng(1)
        k = rng.poisson(self.area * density)
        good = np.nonzero(self.area >= SLIVER_MM2)[0]          # sliver triangles of the tessellation: normal unreliable
        idx = np.concatenate([good, np.repeat(np.arange(len(self.t)), np.where(self.area >= SLIVER_MM2, k, 0))])
        u, v = rng.random(len(idx)), rng.random(len(idx))
        flip = u + v > 1
        u[flip], v[flip] = 1 - u[flip], 1 - v[flip]
        u[:len(good)], v[:len(good)] = 1 / 3, 1 / 3
        T = self.t[idx]
        p = T[:, 0] + u[:, None] * (T[:, 1] - T[:, 0]) + v[:, None] * (T[:, 2] - T[:, 0])
        return p, self.n[idx], idx

    # ------------------------------------------------------------------ bucketed ray cast
    def grid(self, reach):
        if self._grid and self._grid[0] >= reach:
            return self._grid
        cell = max(reach, 2.0)
        lo = self.lo - reach - 1e-6
        tl = np.floor((self.t.min(1) - reach - lo) / cell).astype(np.int64)
        th = np.floor((self.t.max(1) + reach - lo) / cell).astype(np.int64)
        dims = np.floor((self.hi + reach - lo) / cell).astype(np.int64) + 1
        span = th - tl + 1
        cnt = span.prod(1)
        ti = np.repeat(np.arange(len(self.t)), cnt)
        k = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        sy, sz = span[ti, 1], span[ti, 2]
        cx = tl[ti, 0] + k // (sy * sz)
        cy = tl[ti, 1] + (k // sz) % sy
        cz = tl[ti, 2] + k % sz
        key = (cx * dims[1] + cy) * dims[2] + cz
        o = np.argsort(key, kind="stable")
        key, ti = key[o], ti[o]
        uk, st = np.unique(key, return_index=True)
        self._grid = (reach, cell, lo, dims, uk, st, np.append(st[1:], len(key)), ti)
        return self._grid

    def first_hit(self, orig, d, tmax, skip=None):
        """Nearest crossing along each ray within (1e-6, tmax]: -> (t (inf = none), face index (-1))."""
        reach, cell, lo, dims, uk, st, en, ti = self.grid(tmax)
        orig, d = np.asarray(orig, float), np.asarray(d, float)
        c = np.floor((orig - lo) / cell).astype(np.int64)
        inside = np.all((c >= 0) & (c < dims), 1)
        key = (c[:, 0] * dims[1] + c[:, 1]) * dims[2] + c[:, 2]
        t_best = np.full(len(orig), np.inf)
        f_best = np.full(len(orig), -1)
        pos = np.searchsorted(uk, key)
        pos = np.clip(pos, 0, len(uk) - 1)
        has = inside & (uk[pos] == key)
        order = np.argsort(key[has], kind="stable")
        rid = np.nonzero(has)[0][order]
        rk = key[rid]
        ukr, rs = np.unique(rk, return_index=True)
        re_ = np.append(rs[1:], len(rk))
        for kk, a, b in zip(ukr, rs, re_):
            g = np.searchsorted(uk, kk)
            tris = ti[st[g]:en[g]]
            rr = rid[a:b]
            t, f = _mt(orig[rr], d[rr], self.t[tris], tmax, None if skip is None else (skip[rr], tris))
            ok = f >= 0
            t_best[rr[ok]] = t[ok]
            f_best[rr[ok]] = tris[f[ok]]
        return t_best, f_best


def _mt(o, d, T, tmax, skip):
    """Moller-Trumbore, rays (r) x triangles (m) -> nearest t and local triangle index per ray."""
    v0, e1, e2 = T[:, 0], T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]
    best_t = np.full(len(o), np.inf)
    best_f = np.full(len(o), -1)
    step = max(1, 400000 // max(len(T), 1))
    for s in range(0, len(o), step):
        oo, dd = o[s:s + step, None, :], d[s:s + step, None, :]
        p = np.cross(dd, e2[None])
        det = np.einsum("rmk,mk->rm", p, e1)
        ok = np.abs(det) > 1e-12
        inv = np.where(ok, 1.0 / np.where(ok, det, 1.0), 0.0)
        tv = oo - v0[None]
        u = np.einsum("rmk,rmk->rm", tv, p) * inv
        q = np.cross(tv, e1[None])
        v = np.einsum("rmk,rmk->rm", np.broadcast_to(dd, q.shape), q) * inv
        t = np.einsum("mk,rmk->rm", e2, q) * inv
        hit = ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-6) & (t <= tmax)
        if skip is not None:
            sf, tris = skip
            hit &= sf[s:s + step, None] != tris[None, :]
        t = np.where(hit, t, np.inf)
        j = np.argmin(t, 1)
        tb = t[np.arange(len(j)), j]
        best_t[s:s + step] = tb
        best_f[s:s + step] = np.where(np.isfinite(tb), j, -1)
    return best_t, best_f


def wall(mesh, tmax=8.0, density=1.0, select=None):
    """Wall along the inward normal at area-uniform samples.
    select(points, normals) -> bool mask of the samples to judge (default all).
    Returns dict: t (wall per judged sample, inf = thicker than tmax), p, n, edge (count of opening/rim samples)."""
    p, n, fi = mesh.samples(density)
    m = select(p, n) if select else np.ones(len(p), bool)
    p, n, fi = p[m], n[m], fi[m]
    t, f = mesh.first_hit(p - 1e-5 * n, -n, tmax, skip=fi)
    t = t + 1e-5                                    # origin was moved 1e-5 inside
    exit_cos = np.where(f >= 0, np.einsum("ij,ij->i", mesh.n[np.maximum(f, 0)], -n), 1.0)
    good = exit_cos >= EXIT_COS
    return {"t": t[good], "p": p[good], "n": n[good], "edge": int((~good).sum()), "n_samples": int(len(p))}


def crossings(mesh, orig, d, tmax):
    """All surface crossings along each ray (count) up to tmax (repeated first_hit with a moving origin)."""
    orig, d = np.array(orig, float), np.asarray(d, float)
    count = np.zeros(len(orig), int)
    left = np.full(len(orig), float(tmax))
    act = np.ones(len(orig), bool)
    for _ in range(64):
        if not act.any():
            break
        idx = np.nonzero(act)[0]
        t, f = mesh.first_hit(orig[idx], d[idx], min(float(left[idx].max()), tmax))
        hit = np.isfinite(t) & (t <= left[idx])
        count[idx[hit]] += 1
        orig[idx[hit]] += d[idx[hit]] * (t[hit, None] + 1e-5)
        left[idx[hit]] -= t[hit] + 1e-5
        act[idx[~hit]] = False
    return count


def point_tri_dist(P, T):
    """Distance from points P (k, 3) to triangles T (m, 3, 3): (k, m) (Ericson 5.1.5, vectorised)."""
    a, b, c = T[None, :, 0], T[None, :, 1], T[None, :, 2]
    p = P[:, None, :]
    ab, ac, ap = b - a, c - a, p - a
    d1, d2 = (ab * ap).sum(-1), (ac * ap).sum(-1)
    bp = p - b
    d3, d4 = (ab * bp).sum(-1), (ac * bp).sum(-1)
    cp = p - c
    d5, d6 = (ab * cp).sum(-1), (ac * cp).sum(-1)
    va, vb, vc = d3 * d6 - d5 * d4, d5 * d2 - d1 * d6, d1 * d4 - d3 * d2
    den = np.where(np.abs(va + vb + vc) > 1e-18, va + vb + vc, 1e-18)
    v, w = vb / den, vc / den
    q = a + ab * v[..., None] + ac * w[..., None]                       # face region
    def edge(x0, e, t):
        return x0 + e * np.clip(t, 0, 1)[..., None]
    sab = np.where(np.abs((ab * ab).sum(-1)) > 1e-18, d1 / np.maximum((ab * ab).sum(-1), 1e-18), 0)
    sac = np.where(np.abs((ac * ac).sum(-1)) > 1e-18, d2 / np.maximum((ac * ac).sum(-1), 1e-18), 0)
    bc = c - b
    sbc = ((p - b) * bc).sum(-1) / np.maximum((bc * bc).sum(-1), 1e-18)
    cand = [q, edge(a, ab, sab), edge(a, ac, sac), edge(b, bc, sbc)]
    inside = (va >= 0) & (vb >= 0) & (vc >= 0)
    dist = [np.linalg.norm(p - x, axis=-1) for x in cand]
    dface = np.where(inside, dist[0], np.inf)
    return np.minimum.reduce([dface, dist[1], dist[2], dist[3]])


def min_distance(points, mesh, cap=20.0):
    """Smallest distance from each point to the mesh surface, capped at `cap` (grid buckets of size cap)."""
    reach, cell, lo, dims, uk, st, en, ti = mesh.grid(cap)
    points = np.asarray(points, float)
    c = np.floor((points - lo) / cell).astype(np.int64)
    ok = np.all((c >= 0) & (c < dims), 1)
    key = (c[:, 0] * dims[1] + c[:, 1]) * dims[2] + c[:, 2]
    out = np.full(len(points), cap)
    pos = np.clip(np.searchsorted(uk, key), 0, len(uk) - 1)
    has = ok & (uk[pos] == key)
    rid = np.nonzero(has)[0]
    rid = rid[np.argsort(key[rid], kind="stable")]
    rk = key[rid]
    ukr, rs = np.unique(rk, return_index=True)
    re_ = np.append(rs[1:], len(rk))
    for kk, a, b in zip(ukr, rs, re_):
        g = np.searchsorted(uk, kk)
        tris = mesh.t[ti[st[g]:en[g]]]
        rr = rid[a:b]
        step = max(1, 300000 // max(len(tris), 1))
        for s0 in range(0, len(rr), step):
            r = rr[s0:s0 + step]
            out[r] = np.minimum(out[r], point_tri_dist(points[r], tris).min(1))
    return out


def inside(mesh, points, d=(0.0123, 0.0456, 0.9987), tmax=1000.0):
    """Point in closed mesh (odd crossing count along a slanted ray)."""
    d = np.asarray(d, float) / np.linalg.norm(d)
    return crossings(mesh, points, np.tile(d, (len(points), 1)), tmax) % 2 == 1


# ---------------------------------------------------------------------- test shapes
def box_tris(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([[lo[0] if i & 1 == 0 else hi[0], lo[1] if i & 2 == 0 else hi[1], lo[2] if i & 4 == 0 else hi[2]] for i in range(8)])
    f = [[0, 2, 1], [1, 2, 3], [4, 5, 6], [5, 7, 6], [0, 1, 4], [1, 5, 4], [2, 6, 3], [3, 6, 7], [0, 4, 2], [2, 4, 6], [1, 3, 5], [3, 7, 5]]
    return v[np.array(f)]


def sphere_tris(r, c=(0, 0, 0), n=48, inward=False):
    th = np.linspace(0, math.pi, n + 1)
    ph = np.linspace(0, 2 * math.pi, 2 * n + 1)
    P = lambda i, j: np.array([r * math.sin(th[i]) * math.cos(ph[j]), r * math.sin(th[i]) * math.sin(ph[j]), r * math.cos(th[i])]) + c
    out = []
    for i in range(n):
        for j in range(2 * n):
            a, b, cc, d = P(i, j), P(i + 1, j), P(i + 1, j + 1), P(i, j + 1)
            if i > 0:
                out.append([a, b, d] if not inward else [a, d, b])
            if i < n - 1:
                out.append([b, cc, d] if not inward else [b, d, cc])
    return np.array(out)


def selftest():
    # hollow box 40^3 with a 2.0 mm wall: wall samples read 2.0 (rays at the inner corners exit sideways: edge)
    outer, inner = box_tris([-20] * 3, [20] * 3), box_tris([-18] * 3, [18] * 3)[:, ::-1]
    m = Mesh(np.concatenate([outer, inner]))
    w = wall(m, tmax=8.0, density=0.5)
    assert abs(np.median(w["t"]) - 2.0) < 1e-6 and w["t"].min() > 2.0 - 1e-6, (w["t"].min(), np.median(w["t"]))
    # sphere shell r 20 / 18.5 -> wall 1.5 (chord error of the n=48 mesh ~0.02 mm)
    s = Mesh(np.concatenate([sphere_tris(20.0), sphere_tris(18.5, inward=True)]))
    ws = wall(s, tmax=8.0, density=0.3)
    assert abs(np.median(ws["t"]) - 1.5) < 0.05, np.median(ws["t"])
    # distance: point 5 mm above the box top
    d = min_distance(np.array([[0.0, 0.0, 25.0], [0.0, 0.0, 19.0]]), Mesh(outer), cap=20.0)
    assert abs(d[0] - 5.0) < 1e-9 and abs(d[1] - 1.0) < 1e-9, d
    # crossings: a line through the hollow box crosses 4 faces; inside test
    c = crossings(m, [[0.1, 0.2, -30.0]], np.array([[0, 0, 1.0]]), 100.0)
    assert c[0] == 4, c
    assert list(inside(Mesh(outer), np.array([[0, 0, 0.0], [0, 0, 30.0]]))) == [True, False]
    print("mesh_checks selftest: OK")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else 0)
