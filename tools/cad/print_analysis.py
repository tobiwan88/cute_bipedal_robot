#!/usr/bin/env python3
"""Print-weakness analysis of the track A STLs in their print orientation (trimesh + numpy + matplotlib).

    .venv/bin/python tools/cad/print_analysis.py                 # every part with a recipe and an STL
    .venv/bin/python tools/cad/print_analysis.py P04 P06_foot    # parts whose name starts with these
    .venv/bin/python tools/cad/print_analysis.py --selftest      # known answer: a 2.5 mm walled box

Per part (track-a-cad/out/<part>.stl, orientation from config print.parts.<part>.orient):
  - wall thickness: a ray from each face centre along the inward normal to the first other face ("ray method";
    per-face map) and the same from area-uniform surface samples (statistics: min, 5th percentile, area below
    1.2 mm = 3 perimeters at 0.4 nozzle, area below the perimeter-only wall 2 x (outer + (walls-1) x inner line width),
    area below config print.wall). Rays stop at T_MAX; thicker reads as T_MAX. A ray that leaves through a
    thin edge or a corner under-reads, so single faces at sharp corners read thin: the 5th percentile is the robust figure.
  - overhang in the print frame: down-facing faces steeper than 45 deg from vertical (normal z < -sin 45), build-plate
    faces excluded; flat ceilings (normal z < -0.98) grouped into regions, bridge span estimate = the short side of the
    region's minimum-area rectangle (a one-sided ceiling is a cantilever, so the span is an estimate).
  - first-layer contact area, height in print orientation, thin tall features (connected near-vertical faces thinner
    than the perimeter-only wall: height / thickness), layer direction vs the part's main load directions
    (LOADS below, from docs/research/2026-12-03-dfm.md and spec section 3): in-layer when the stress direction is
    square to the print-up axis.
Outputs: docs/drawings/<part>_thickness.png, <part>_overhang.png, docs/drawings/print_analysis.json,
docs/drawings/README.md (table; links to the drawings of tools/cad/sc_drawings.py). Last line `print_analysis: OK|FAILED`.
Numbers only; judging reinforcements is the DFM reviewer's job.
"""
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np
import trimesh

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import sc_params  # noqa: E402

OUT = ROOT / "track-a-cad/out"
DOCS = ROOT / "docs/drawings"
T_MAX = 15.0              # mm, ray length; thicker reads as T_MAX
THIN_3P = 1.2             # mm, 3 perimeters at a 0.4 nozzle (task definition)
OVERHANG_DEG = 45.0       # from vertical
N_SAMPLES = 120000        # area-uniform samples (statistics and the PNG maps), about 2 per mm2
MIN_COS = 0.2             # ignore grazing hits (ray nearly parallel to the hit face)

# Print-frame rotation, the same as tools/cad/slice_mass.orient_stl (x_down: +X face on the bed, y_down: -Y face, flip: +Z face).
ORIENT = {"z_up": np.eye(3),
          "x_down": np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]], float),   # (x, y, z) -> (z, y, -x)
          "y_down": np.array([[1, 0, 0], [0, 0, -1], [0, 1, 0]], float),   # (x, y, z) -> (x, -z, y)
          "flip": np.diag([1.0, -1.0, -1.0])}                               # (x, y, z) -> (x, -y, -z)
BED_FACE = {"z_up": "-Z face", "x_down": "+X face", "y_down": "-Y face", "flip": "+Z face"}

# Main load directions per part (stress direction in the part frame), DFM 2026-12-03 and spec section 3.
LOADS = {
    "P04_thigh": [("link bending about the joint axis (sigma along the link, Z)", [0, 0, 1], "DFM B6/B7, spine bending"),
                  ("horn torque, clevis plate root in-plane bending (sigma_z)", [0, 0, 1], "DFM B7 'clevis in-plane root at stall'"),
                  ("lateral fall load, plate/bridge pry (sigma_y)", [0, 1, 0], "DFM B7 bridge strip")],
    "P06_foot": [("foot tab bending, lateral load at the tab root (sigma_z)", [0, 0, 1], "DFM B1"),
                 ("toe/heel plate bending (sigma_x)", [1, 0, 0], "DFM section 3 beam")],
    "P01_pelvis_base": [("plate roll bending at the pocket edge (sigma_y)", [0, 1, 0], "DFM B11"),
                        ("yaw pocket wall / boss column, leg load (sigma_z)", [0, 0, 1], "DFM B9")],
    "P01c_yaw_servo_cap": [("cap plate bending under the leg load (sigma_x, along the ribs)", [1, 0, 0], "DFM B9, part_checks cap bending")],
    "P08_shell": [("shell wall, handling / drop on the crown (sigma_z; load UNVERIFIED)", [0, 0, 1], "no DFM load case")],
    "P11a_bench_clamp": [("C-frame clamp bending (sigma_x)", [1, 0, 0], "DFM C4"),
                         ("C-frame clamp bending (sigma_z)", [0, 0, 1], "DFM C4")],
    "P11b_bench_leg_mount": [("leg weight on the socket block (sigma_z; load UNVERIFIED)", [0, 0, 1], "no DFM load case")],
}
LOADS["P05_shin"] = LOADS["P04_thigh"]


# ---------------------------------------------------------------- ray casting with a uniform grid
class Caster:
    """First hit of rays on a triangle mesh: uniform grid of triangle AABBs + Moeller-Trumbore (numpy only)."""

    def __init__(self, tri, cell=2.0):
        self.tri = tri
        self.cell = cell
        lo = tri.min(axis=1)
        hi = tri.max(axis=1)
        self.o = lo.min(axis=0) - 1e-6
        a = np.floor((lo - self.o) / cell).astype(int)
        b = np.floor((hi - self.o) / cell).astype(int)
        self.dims = b.max(axis=0) + 1
        keys, ids = [], []
        for i in range(len(tri)):
            xs = np.arange(a[i, 0], b[i, 0] + 1)
            ys = np.arange(a[i, 1], b[i, 1] + 1)
            zs = np.arange(a[i, 2], b[i, 2] + 1)
            g = np.stack(np.meshgrid(xs, ys, zs, indexing="ij"), -1).reshape(-1, 3)
            keys.append(self._key(g))
            ids.append(np.full(len(g), i))
        keys = np.concatenate(keys)
        ids = np.concatenate(ids)
        order = np.argsort(keys, kind="stable")
        self.keys = keys[order]
        self.ids = ids[order]
        self.ukeys, self.start = np.unique(self.keys, return_index=True)
        self.end = np.append(self.start[1:], len(self.keys))
        self.e1 = tri[:, 1] - tri[:, 0]
        self.e2 = tri[:, 2] - tri[:, 0]
        nn = np.cross(self.e1, self.e2)
        self.n = nn / np.maximum(np.linalg.norm(nn, axis=1), 1e-12)[:, None]

    def _key(self, g):
        return (g[:, 0] * self.dims[1] + g[:, 1]) * self.dims[2] + g[:, 2]

    def first_hit(self, p, d, tmax, skip=-1, index=False):
        """Distance to the first face along d (tmax when none); with index=True (distance, face index or -1)."""
        n = int(math.ceil(tmax / (self.cell * 0.5))) + 1
        pts = p + d * np.linspace(0, tmax, n)[:, None]
        g = np.floor((pts - self.o) / self.cell).astype(int)
        # neighbours along the walk cover a ray passing a cell corner
        g = np.unique(np.concatenate([g + np.array(o) for o in
                                      [(0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]]), axis=0)
        ok = np.all((g >= 0) & (g < self.dims), axis=1)
        k = self._key(g[ok])
        pos = np.searchsorted(self.ukeys, k)
        valid = pos < len(self.ukeys)
        pos, k = pos[valid], k[valid]
        pos = pos[self.ukeys[pos] == k]
        if not len(pos):
            return (tmax, -1) if index else tmax
        cand = np.unique(np.concatenate([self.ids[self.start[j]:self.end[j]] for j in pos]))
        cand = cand[cand != skip]
        if not len(cand):
            return (tmax, -1) if index else tmax
        e1, e2, v0 = self.e1[cand], self.e2[cand], self.tri[cand, 0]
        h = np.cross(d, e2)
        a = np.einsum("ij,ij->i", e1, h)
        m = np.abs(a) > 1e-12
        f = np.zeros_like(a)
        f[m] = 1.0 / a[m]
        s = p - v0
        u = f * np.einsum("ij,ij->i", s, h)
        q = np.cross(s, e1)
        v = f * (q @ d)
        t = f * np.einsum("ij,ij->i", e2, q)
        # a hit on a face nearly parallel to the ray (|cos| < MIN_COS) is a grazing hit along a corner, not a wall
        graze = np.abs(self.n[cand] @ d) < MIN_COS
        hit = m & ~graze & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 1e-4) & (t <= tmax)
        if not hit.any():
            return (tmax, -1) if index else tmax
        j = int(np.argmin(np.where(hit, t, np.inf)))
        return (float(t[j]), int(cand[j])) if index else float(t[j])


def thickness(mesh, pts, normals, faces, caster):
    eps = 1e-3
    out = np.empty(len(pts))
    for i in range(len(pts)):
        out[i] = caster.first_hit(pts[i] - normals[i] * eps, -normals[i], T_MAX, skip=faces[i])
    return out


# ---------------------------------------------------------------- geometry helpers
def min_rect(pts2):
    """Minimum-area rectangle of 2D points (rotating calipers over the convex hull) -> (short, long) sides."""
    if len(pts2) < 3:
        return 0.0, 0.0
    from scipy.spatial import ConvexHull
    try:
        h = pts2[ConvexHull(pts2).vertices]
    except Exception:
        return 0.0, float(np.ptp(pts2, axis=0).max())
    best = None
    for i in range(len(h)):
        e = h[(i + 1) % len(h)] - h[i]
        L = np.linalg.norm(e)
        if L < 1e-9:
            continue
        u = e / L
        w = np.array([-u[1], u[0]])
        a = np.ptp(h @ u)
        b = np.ptp(h @ w)
        if best is None or a * b < best[0]:
            best = (a * b, min(a, b), max(a, b))
    return (best[1], best[2]) if best else (0.0, 0.0)


def components(mesh, mask):
    """Connected groups of faces in mask (shared edges)."""
    idx = np.nonzero(mask)[0]
    if not len(idx):
        return []
    adj = mesh.face_adjacency
    keep = mask[adj[:, 0]] & mask[adj[:, 1]]
    return [c for c in trimesh.graph.connected_components(adj[keep], nodes=idx, min_len=1)]


def print_frame(mesh, orient):
    """The mesh turned to its print orientation and set on z = 0: (print mesh, rotation, bed-face mask, ceiling mask)."""
    R = ORIENT[orient]
    pm = mesh.copy()
    pm.apply_transform(np.vstack([np.hstack([R, np.zeros((3, 1))]), [0, 0, 0, 1]]))
    pm.apply_translation([0, 0, -pm.bounds[0, 2]])
    nz = pm.face_normals[:, 2]
    fz = pm.triangles[:, :, 2]
    on_bed = (nz < -0.999) & (fz.max(axis=1) < 1e-3)
    ceil = (nz < -0.98) & ~on_bed
    return pm, R, on_bed, ceil


def ceilings(mesh, orient, min_area=2.0):
    """Flat ceilings in the print orientation (down-facing, not on the bed), widest span first:
    [{z, area_mm2, span_mm, length_mm, centre_print, faces (indices into mesh.faces)}]. Used by the analysis and by
    sc_drawings.py (support zones on the drawing)."""
    pm, R, on_bed, ceil = print_frame(mesh, orient)
    out = []
    for comp in components(pm, ceil):
        area = float(pm.area_faces[comp].sum())
        if area < min_area:
            continue
        v = pm.triangles[comp].reshape(-1, 3)
        short, long_ = min_rect(v[:, :2])
        out.append({"z": round(float(v[:, 2].mean()), 2), "area_mm2": round(area, 1), "span_mm": round(short, 1),
                    "length_mm": round(long_, 1), "centre_print": [round(float(x), 1) for x in v.mean(axis=0)],
                    "faces": [int(i) for i in comp]})
    out.sort(key=lambda b: -b["span_mm"])
    return out


def process_profile():
    """Layer height, line widths and printers of the slicer profile slice_mass.py uses (Bambu Studio install)."""
    try:
        import slice_mass
        p = slice_mass.flatten("process", slice_mass.PROCESS)
        return {"layer_height": float(p["layer_height"]), "outer_wall_line_width": float(p["outer_wall_line_width"]),
                "inner_wall_line_width": float(p["inner_wall_line_width"]), "source": f"Bambu Studio process '{slice_mass.PROCESS}'",
                "process": slice_mass.PROCESS, "machine": getattr(slice_mass, "MACHINE", ""),
                "compatible_printers": list(p.get("compatible_printers", []))}
    except Exception as e:  # Bambu Studio not installed
        return {"layer_height": 0.2, "outer_wall_line_width": 0.42, "inner_wall_line_width": 0.45,
                "source": f"UNVERIFIED defaults (profile not readable: {type(e).__name__})", "process": "", "machine": "",
                "compatible_printers": []}


# ---------------------------------------------------------------- renders
def render(pts, normals, values, path, title, vmin, vmax, label, views=((25, -60), (25, 120)), grey=None, blue=None,
           discrete=None, cmap="magma_r"):
    """Area-uniform surface samples as an orthographic, depth-sorted scatter (the STL's long sliver faces make a
    per-face colouring unreadable in matplotlib)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import colors as mcolors

    if discrete:
        bounds, cols = discrete
        cm = mcolors.ListedColormap(cols)
        norm = mcolors.BoundaryNorm(bounds, cm.N)
    else:
        cm = plt.get_cmap(cmap)
        norm = mcolors.Normalize(vmin, vmax)
    fc = cm(norm(np.clip(values, vmin, vmax)))
    if grey is not None:
        fc[grey] = (0.85, 0.85, 0.85, 1)
    if blue is not None:
        fc[blue] = (0.2, 0.4, 0.95, 1)
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    c = (lo + hi) / 2
    ext = np.maximum(hi - lo, (hi - lo).max() * 0.15)
    fig = plt.figure(figsize=(14, 7), dpi=100)
    msize = 1.2 * max(1.0, float(np.prod(np.sort(ext)[1:])) / 9000.0) ** 0.5   # bigger dots on big parts
    for k, (el, az) in enumerate(views):
        ax = fig.add_subplot(1, 2, k + 1, projection="3d")
        ax.set_proj_type("ortho")
        e, a_ = math.radians(el), math.radians(az)
        eye = np.array([math.cos(e) * math.cos(a_), math.cos(e) * math.sin(a_), math.sin(e)])
        lit = 0.55 + 0.45 * np.abs(normals @ eye)
        col = fc.copy()
        col[:, :3] *= lit[:, None]
        order = np.argsort((pts - c) @ eye)          # far first, near last
        ax.scatter(pts[order, 0], pts[order, 1], pts[order, 2], c=col[order], s=msize, marker="s", linewidths=0,
                   depthshade=False)
        ax.set_xlim(c[0] - ext[0] / 2, c[0] + ext[0] / 2)
        ax.set_ylim(c[1] - ext[1] / 2, c[1] + ext[1] / 2)
        ax.set_zlim(c[2] - ext[2] / 2, c[2] + ext[2] / 2)
        ax.set_box_aspect(tuple(ext), zoom=1.25)
        ax.view_init(elev=el, azim=az)
        ax.set_xlabel("X")
        ax.set_ylabel("Y")
        ax.set_zlabel("Z")
        ax.set_title(f"elev {el}, azim {az}", fontsize=9)
        ax.tick_params(labelsize=7)
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cm)
    cb = fig.colorbar(sm, ax=fig.axes, shrink=0.75, pad=0.03)
    cb.set_label(label)
    fig.suptitle(title, fontsize=10)
    fig.savefig(path, dpi=100)
    plt.close(fig)


# ---------------------------------------------------------------- analysis
def analyse(part, prof, pp, rng):
    stl = OUT / f"{part}.stl"
    mesh = trimesh.load(stl, force="mesh")
    orient = prof.get("orient", "z_up")
    walls = int(prof.get("walls", 3))
    t_perim = 2 * (pp["outer_wall_line_width"] + (walls - 1) * pp["inner_wall_line_width"])
    t_design = sc_params.load_cfg()["print"]["wall"]

    caster = Caster(mesh.triangles)
    # per-face map from face centres
    t_face = thickness(mesh, mesh.triangles_center, mesh.face_normals, np.arange(len(mesh.faces)), caster)
    # statistics from area-uniform samples
    n = min(N_SAMPLES, max(20000, int(mesh.area * 2)))
    sp, sf = trimesh.sample.sample_surface(mesh, n, seed=int(rng.integers(1 << 30)))
    t_s = thickness(mesh, sp, mesh.face_normals[sf], sf, caster)
    a_per = mesh.area / n

    # print frame
    pm, R, on_bed, ceil = print_frame(mesh, orient)
    nz = pm.face_normals[:, 2]
    down = nz < -math.sin(math.radians(OVERHANG_DEG))
    over = down & ~on_bed
    bridges = [{k: v for k, v in b.items() if k != "faces"} for b in ceilings(mesh, orient)]

    # thin tall features: near-vertical faces thinner than the perimeter-only wall, grouped
    thin_v = (np.abs(nz) < 0.2) & (t_face < t_perim)
    tall = []
    for comp in components(pm, thin_v):
        z = pm.triangles[comp][:, :, 2]
        h = float(z.max() - z.min())
        t = float(np.median(t_face[comp]))
        area = float(pm.area_faces[comp].sum())
        if area < 5 or t <= 0:
            continue
        tall.append({"height_mm": round(h, 1), "thickness_mm": round(t, 2), "aspect": round(h / t, 1), "area_mm2": round(area, 1),
                     "centre_part": [round(float(x), 1) for x in mesh.triangles_center[comp].mean(axis=0)]})
    tall.sort(key=lambda x: -x["aspect"])

    # layer vs load: print-up axis expressed in the part frame
    up_part = R.T @ np.array([0, 0, 1.0])
    loads = []
    for name, d, src in LOADS.get(part, []):
        d = np.array(d, float) / np.linalg.norm(d)
        c = abs(float(d @ up_part))
        verdict = "in-layer" if c < 0.3 else ("across layers" if c > 0.7 else "mixed")
        loads.append({"load": name, "stress_dir_part": [int(x) for x in d], "cos_to_print_up": round(c, 2), "verdict": verdict, "source": src})
    if not loads:
        lv = "no load case defined"
    elif any(l["verdict"] == "across layers" for l in loads):
        lv = "across layers: " + "; ".join(l["load"].split(" (")[0] for l in loads if l["verdict"] == "across layers")
    elif any(l["verdict"] == "mixed" for l in loads):
        lv = "mixed"
    else:
        lv = "all in-layer"

    def area_below(x):
        return round(float((t_s < x).sum() * a_per), 1)

    # worst thin location (area-weighted cluster of the thinnest 1 % samples)
    k = max(10, n // 100)
    thin_idx = np.argsort(t_s)[:k]
    worst_at = [round(float(x), 1) for x in np.median(sp[thin_idx], axis=0)]
    res = {
        "part": part, "stl": str(stl.relative_to(ROOT)), "faces": int(len(mesh.faces)), "orient": orient,
        "bed_face": BED_FACE[orient], "walls": walls, "infill_pct": prof.get("infill_pct"), "material": prof.get("material"),
        "thickness": {
            "method": f"ray from {n} area-uniform samples along the inward normal, max {T_MAX} mm",
            "min_mm": round(float(t_s.min()), 2), "p5_mm": round(float(np.percentile(t_s, 5)), 2),
            "p50_mm": round(float(np.percentile(t_s, 50)), 2),
            "face_centre_min_mm": round(float(t_face.min()), 2),
            "thresholds_mm": {"three_perimeters": THIN_3P, "perimeter_only_wall": round(t_perim, 2), "print_wall": t_design},
            "area_below_1p2_mm2": area_below(THIN_3P), "area_below_perimeter_wall_mm2": area_below(t_perim),
            "area_below_print_wall_mm2": area_below(t_design) if t_design else None,
            "area_total_mm2": round(float(mesh.area), 1), "thinnest_1pct_median_at_part": worst_at,
        },
        "overhang": {"limit_deg_from_vertical": OVERHANG_DEG, "area_mm2": round(float(pm.area_faces[over].sum()), 1),
                     "flat_ceiling_area_mm2": round(float(pm.area_faces[ceil].sum()), 1),
                     "max_bridge_span_mm": bridges[0]["span_mm"] if bridges else 0.0, "ceilings": bridges[:8],
                     "supports_in_config": prof.get("supports")},
        "first_layer_contact_mm2": round(float(pm.area_faces[on_bed].sum()), 1),
        "height_print_mm": round(float(pm.bounds[1, 2]), 2),
        "footprint_print_mm": [round(float(x), 1) for x in (pm.bounds[1, :2] - pm.bounds[0, :2])],
        "thin_tall": tall[:5],
        "loads": loads, "layer_vs_load": lv,
    }
    DOCS.mkdir(parents=True, exist_ok=True)
    a_, b_ = sorted([t_perim, t_design])
    na, nb = (("perimeter-only wall", "print.wall") if t_perim <= t_design else ("print.wall", "perimeter-only wall"))
    disc = ([0, THIN_3P, a_, b_ + (0.01 if b_ - a_ < 0.01 else 0), 6, T_MAX + 0.01],
            ["#d7191c", "#fdae61", "#ffffbf", "#a6d96a", "#1a9641"])
    render(sp, mesh.face_normals[sf], t_s, DOCS / f"{part}_thickness.png",
           f"{part}: wall thickness, part frame (ray from {n} surface samples, {walls} walls).\nred < {THIN_3P}, orange < {a_:.2f} "
           f"({na}), yellow < {b_:.2f} ({nb}), light green < 6, green >= 6 mm",
           0, T_MAX, "thickness mm", discrete=disc)
    sp_p = (R @ sp.T).T
    sp_p[:, 2] -= (R @ mesh.vertices.T)[2].min()
    render(sp_p, pm.face_normals[sf], -pm.face_normals[sf, 2], DOCS / f"{part}_overhang.png",
           f"{part}: overhang, print frame ({orient}: {BED_FACE[orient]} on the bed, Z = print up).\ncoloured: down-facing "
           f"steeper than {OVERHANG_DEG:.0f} deg from vertical ({pm.area_faces[over].sum():.0f} mm2); blue = build plate; grey = no overhang",
           math.sin(math.radians(OVERHANG_DEG)), 1.0, "-normal z (1 = flat ceiling)", grey=~over[sf] & ~on_bed[sf],
           blue=on_bed[sf], views=((20, -60), (-25, 30)))
    return res, mesh, t_face, pm, over, on_bed


def selftest():
    """Closed box 20 x 20 x 20 with a 2.5 mm wall (hollow inside): thickness must read 2.5 at the wall centres."""
    outer = trimesh.creation.box((20, 20, 20))
    inner = trimesh.creation.box((15, 15, 15))
    inner.invert()
    m = trimesh.util.concatenate([outer, inner])
    c = Caster(m.triangles, cell=2.0)
    p = np.array([[0, 0, 10.0], [10.0, 3, 2], [-10.0, -5, 0]])
    nrm = np.array([[0, 0, 1.0], [1.0, 0, 0], [-1.0, 0, 0]])
    t = [c.first_hit(p[i] - nrm[i] * 1e-3, -nrm[i], T_MAX) for i in range(3)]
    ok = all(abs(x - 2.5) < 0.01 for x in t)
    s, l_ = min_rect(np.array([[0, 0], [10, 0], [10, 4], [0, 4.0]]))
    ok &= abs(s - 4) < 1e-6 and abs(l_ - 10) < 1e-6
    print(f"selftest thickness {['%.3f' % x for x in t]} (2.5), min_rect {s:.2f} x {l_:.2f} (4 x 10)")
    print("print_analysis: " + ("OK" if ok else "FAILED"))
    return 0 if ok else 1


def git_rev():
    r = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h", "--", "track-a-cad/out"], capture_output=True, text=True)
    return r.stdout.strip() or "unknown"


def gate_verdict(check):
    """Status of a CAD gate row (track-a-cad/out/cad_gate.json, sc_build.py) with its detail; 'not in cad_gate.json' when absent."""
    p = OUT / "cad_gate.json"
    rows = json.loads(p.read_text()).get("verdicts", []) if p.exists() else []
    for r in rows:
        if r.get("check") == check:
            d = r.get("detail") or ""
            return r["status"] + (f" ({d})" if d and r["status"] != "PASS" else "")
    return "not in cad_gate.json"


def write_readme(results):
    slices = json.loads((OUT / "slice_results.json").read_text()) if (OUT / "slice_results.json").exists() else {}
    checks = {}
    cj = DOCS / "drawing_check.json"
    if cj.exists():
        checks = json.loads(cj.read_text())
    jc = checks.get("_joint_contact_deg", {}).get("knee")
    lim = sc_params.load_cfg()["joint_limits_deg"]["knee"]
    gate = gate_verdict("leg_assembly knee range")
    knee = (f"Knee: the links touch at {jc[0]} / {jc[1]} deg in the leg assembly (joint.find_limits), config limit {lim} deg; "
            f"CAD gate verdict {gate} (track-a-cad/out/cad_gate.json)." if jc else
            "Knee contact: not measured in this run (sc_drawings.py runs joint.find_limits).")
    L = ["# Technical drawings and print analysis", "",
         "Generated, do not edit: `tools/cad/sc_drawings.py` (SolidCraft drawings, PDF + SVG) and "
         "`tools/cad/print_analysis.py` (this table, `print_analysis.json`, the PNG maps). Source: "
         f"`track-a-cad/out/*.stl` and `track-a-cad/sc/*.sc` at commit `{git_rev()}`.", "",
         "Thickness = ray from the surface along the inward normal (area-uniform samples, also the PNG maps; "
         "`face_centre_min_mm` in the JSON is the per-face value from the face centres). "
         "A ray that ends at a sharp corner or a thin edge under-reads, so `min` is often a corner artefact: read `p5`. "
         "Thresholds: 1.2 mm = 3 perimeters at a 0.4 nozzle; perimeter-only wall = 2 x (outer + (walls - 1) x inner line width) "
         "of the slicer profile; print.wall from config. Overhang: down-facing faces steeper than 45 deg from vertical in the "
         "print orientation, build plate excluded. Bridge span = short side of a flat ceiling region (estimate). "
         "Layer vs load: in-layer when the main stress runs square to the print-up axis (load cases from the DFM report "
         "2026-12-03). " + knee, "",
         "Drawings: sheet 1 carries the views, datums, joint and hole-position dimensions and the short notes; parts with "
         "sections have a section sheet; the last sheet holds the full notes (hardware, tolerances per feature, holes with "
         "their recipe keys, CAD gate rows, UNVERIFIED keys, what the tool could not draw) and is a PDF page only (an SVG "
         "draws each glyph as a path). `drawing_check.json` has the findings and coverage per sheet.", "",
         "| Part | Orient (bed face) | Min / p5 wall mm | Area < 1.2 mm | Area < perim. wall | Overhang mm2 | Max bridge mm | "
         "1st layer mm2 | Height mm | Thinnest tall feature | Layer vs load | Sliced g | drawing.check | Files |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        t = r["thickness"]
        o = r["overhang"]
        tt = r["thin_tall"][0] if r["thin_tall"] else None
        tts = f"h {tt['height_mm']} / t {tt['thickness_mm']} = {tt['aspect']} at {tt['centre_part']}" if tt else "none"
        s = slices.get(r["part"], {})
        sg = f"{s.get('part_g', '-')}" + (f" ({s['with_supports_g']} w/ sup.)" if s.get("with_supports_g") else "")
        ck = checks.get(r["part"], {}) if not r["part"].startswith("_") else {}
        cks = ck.get("summary", "not run") if ck else "not run"
        cov = ck.get("coverage_counts", {}) if ck else {}
        if cov:
            cks += " (coverage: " + "; ".join(f"{sh} {c.get('covered', 0)} covered / {c.get('not_covered', 0)} not covered"
                                              for sh, c in cov.items() if c.get("covered") or c.get("not_covered")) + ")"
        p = r["part"]
        dfiles = ck.get("files") or [f"{p}.pdf", f"{p}.svg"]
        files = " ".join(f"[{f.split('.')[-1] if '_sheet' not in f else 'svg 2'}]({f})" for f in dfiles) + \
            f" [thick]({p}_thickness.png) [overhang]({p}_overhang.png)"
        L.append(f"| {p} | {r['orient']} ({r['bed_face']}) | {t['min_mm']} / {t['p5_mm']} | {t['area_below_1p2_mm2']} | "
                 f"{t['area_below_perimeter_wall_mm2']} (< {t['thresholds_mm']['perimeter_only_wall']}) | {o['area_mm2']} | "
                 f"{o['max_bridge_span_mm']} | {r['first_layer_contact_mm2']} | {r['height_print_mm']} | {tts} | {r['layer_vs_load']} | "
                 f"{sg} | {cks} | {files} |")
    L += ["", "Worst feature per part (thinnest 1 % of the samples, median position in the part frame, and the widest ceiling):", ""]
    for r in results:
        t = r["thickness"]
        o = r["overhang"]
        c = o["ceilings"][0] if o["ceilings"] else None
        cs = f"widest flat ceiling span {c['span_mm']} mm x {c['length_mm']} at print z {c['z']}" if c else "no flat ceiling"
        dec = sc_params.load_cfg().get("drawing", {}).get("support_decisions", {}).get(r["part"])
        L.append(f"- **{r['part']}**: thinnest at {t['thinnest_1pct_median_at_part']} (p5 {t['p5_mm']} mm); {cs}; "
                 f"supports in config: {o['supports_in_config']}" + (f" (decision {dec} open)" if dec else "") + ".")
    L += ["", "Load cases and verdicts are in `print_analysis.json` (`loads`). Numbers only: the DFM reviewer judges reinforcements.", ""]
    (DOCS / "README.md").write_text("\n".join(L))


def main(argv):
    if "--selftest" in argv:
        return selftest()
    cfg = sc_params.load_cfg()
    parts = sorted(r.stem for r in sc_params.RECIPES.glob("*.json") if not r.name.startswith("_"))
    sel = [a for a in argv if not a.startswith("-")]
    if sel:
        parts = [p for p in parts if any(p.startswith(s) for s in sel)]
    pp = process_profile()
    rng = np.random.default_rng(1)
    jpath = DOCS / "print_analysis.json"
    allres = json.loads(jpath.read_text()) if jpath.exists() else {}
    allres = {k: v for k, v in allres.items() if not k.startswith("_")}
    fail = False
    for part in parts:
        if not (OUT / f"{part}.stl").exists():
            print(f"MISSING {part}: no STL")
            fail = True
            continue
        prof = cfg["print"]["parts"].get(part, {"orient": "z_up", "walls": 3})
        r, *_ = analyse(part, prof, pp, rng)
        allres[part] = r
        t = r["thickness"]
        print(f"OK {part:22s} wall min {t['min_mm']:5.2f} p5 {t['p5_mm']:5.2f} mm, <1.2: {t['area_below_1p2_mm2']:7.1f} mm2, "
              f"<{t['thresholds_mm']['perimeter_only_wall']}: {t['area_below_perimeter_wall_mm2']:7.1f} mm2, overhang "
              f"{r['overhang']['area_mm2']:7.1f} mm2, bridge {r['overhang']['max_bridge_span_mm']:5.1f} mm, bed "
              f"{r['first_layer_contact_mm2']:7.1f} mm2, h {r['height_print_mm']:6.1f}, layer/load: {r['layer_vs_load']}")
    out = {"_doc": "tools/cad/print_analysis.py; numbers only", "_profile": pp}
    out.update({k: allres[k] for k in sorted(allres)})
    jpath.write_text(json.dumps(out, indent=1) + "\n")
    write_readme([allres[k] for k in sorted(allres)])
    print("print_analysis: " + ("FAILED" if fail else "OK"))
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
