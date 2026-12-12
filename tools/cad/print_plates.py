"""Generate positioned, sliced P1S projects from the SolidCraft STL exports."""

import json
import math
import subprocess
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import trimesh

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[2] / ".agents/skills/solidcraft-cad/scripts"),
)
import slice_mass as bs  # ty: ignore[import-not-found] # Loaded from the CAD skill above.

PRINT = json.loads(bs.CFG.read_text())["print"]
PLAN = PRINT["p1s"]
PARTS = {
    k.split("_")[0]: (k, v) for k, v in PRINT["parts"].items() if k.startswith("P")
}


def layout(rows, bed, td):
    gap = PLAN["gap_mm"]
    placed, profiles = [], []
    copies = Counter()
    y = 0
    for row in rows:
        x = height = 0
        for token in row.split():
            name, profile = PARTS[token.rstrip("LR")]
            copies[token] += 1
            suffix = token[-1] if token.endswith(("L", "R")) else str(copies[token])
            path = td / f"{name}_{suffix}.stl"
            bs.orient_stl(bs.OUT / f"{name}.stl", path, profile["orient"])
            mesh = trimesh.load_mesh(path)
            if profile.get("rotate_xy"):
                mesh.apply_transform(
                    trimesh.transformations.rotation_matrix(math.pi / 2, [0, 0, 1])
                )
            if token.endswith("R"):
                # Reflect after rotation so both hands have the same bed face.
                mesh.apply_scale([-1, 1, 1])
            if not mesh.is_volume or mesh.body_count != 1:
                raise ValueError(f"{name}: invalid mesh")
            mesh.apply_translation([x, y, 0] - mesh.bounds[0])
            placed.append((path, mesh))
            x += mesh.extents[0] + gap
            height = max(height, mesh.extents[1])
            profiles.append(profile)
        y += height + gap
    offset = [
        (size - max(m.bounds[1, axis] for _, m in placed)) / 2
        for axis, size in enumerate(bed)
    ]
    if min(offset) < PLAN["margin_mm"]:
        raise ValueError(f"Insufficient bed margin: {offset}")
    for path, mesh in placed:
        mesh.apply_translation([*offset, 0])
        mesh.export(path)
    return [p.name for p, _ in placed], profiles


def settings(profile):
    support = profile["supports"]
    if support.startswith("none"):
        mode = "off"
    elif support.startswith("tree"):
        mode = "tree"
    else:
        mode = "normal"
    return (
        profile["material"],
        profile["walls"],
        profile["infill_pct"],
        mode,
        "on model" not in support,
    )


def slice_plate(key, rows, td):
    name = key.rstrip("*") + ".3mf"
    machine = bs.flatten("machine", bs.MACHINE)
    bed = [
        max(float(p.split("x")[i]) for p in machine["printable_area"]) for i in range(2)
    ]
    files, profiles = layout(rows, bed, td)
    ((material, walls, infill, mode, plate_only),) = {settings(p) for p in profiles}
    quality = PLAN["quality"]
    use_quality = key.rstrip("*") in quality["plates"]
    preset = quality["process"].get(material, bs.PROCESS) if use_quality else bs.PROCESS
    defaults = bs.flatten("process", preset)
    process = defaults.copy()
    if use_quality:
        process.update(quality["speeds"])
    process.update(
        wall_loops=str(walls),
        sparse_infill_density=f"{infill}%",
        sparse_infill_pattern="gyroid",
        curr_bed_type="Textured PEI Plate",
        enable_prime_tower="0",
        brim_type="outer_only" if key.endswith("*") else "auto_brim",
        enable_support=str(int(mode != "off")),
    )
    if key.endswith("*"):
        process["brim_width"] = str(PLAN["brim_mm"])
    if mode != "off":
        process.update(
            support_type=f"{mode}(auto)",
            support_on_build_plate_only=str(int(plate_only)),
            support_top_z_distance=str(PLAN["top_gap_mm"][material]),
            support_object_xy_distance=str(PLAN["xy_gap_mm"]),
        )
        if use_quality and mode == "normal":
            process.update(quality["support"])
    # Studio restores system defaults on open for every unmarked process key.
    overrides = {
        k for k, v in process.items() if k != "curr_bed_type" and defaults.get(k) != v
    }
    process["different_settings_to_system"] = [";".join(sorted(overrides))]
    filament = bs.flatten("filament", PLAN["filament"][material])
    if bs.MACHINE not in filament["compatible_printers"]:
        raise ValueError(f"{name}: incompatible filament preset")
    for kind, data in [
        ("machine", machine),
        ("process", process),
        ("filament", filament),
    ]:
        (td / f"{kind}.json").write_text(json.dumps(data))
    subprocess.run(
        [
            bs.BIN,
            "--load-settings",
            "machine.json;process.json",
            "--load-filaments",
            "filament.json",
            "--arrange",
            "0",
            "--orient",
            "0",
            "--slice",
            "0",
            "--outputdir",
            str(td),
            "--export-3mf",
            name,
            *files,
        ],
        cwd=td,
        check=True,
        timeout=1800,
    )
    (plate,) = json.loads((td / "result.json").read_text())["sliced_plates"]
    if plate["warning_message"]:
        raise ValueError(f"{name}: {plate['warning_message']}")
    if ("Support" in plate["feature_type_times"]) != (mode != "off"):
        raise ValueError(f"{name}: unexpected support toolpaths")
    with zipfile.ZipFile(td / name) as project:
        saved = json.loads(project.read("Metadata/project_settings.config"))
        marked = saved["different_settings_to_system"][0].split(";")
        if missing := overrides.difference(marked):
            raise ValueError(f"{name}: unmarked process settings: {sorted(missing)}")
        data = json.loads(project.read("Metadata/plate_1.json"))
        if sorted(o["name"] for o in data["bbox_objects"]) != sorted(files):
            raise ValueError(f"{name}: missing first-layer objects")
        x0, y0, x1, y1 = data["bbox_all"]
        if min(x0, y0, bed[0] - x1, bed[1] - y1) < PLAN["margin_mm"]:
            raise ValueError(f"{name}: insufficient first-layer margin")
        if not project.getinfo("Metadata/plate_1.gcode").file_size:
            raise ValueError(f"{name}: empty slice")
    print(f"PASS {name} ({len(files)} objects, supports {mode})", flush=True)
    (td / name).replace(bs.OUT / "plates" / name)


if __name__ == "__main__":
    (bs.OUT / "plates").mkdir(exist_ok=True)
    unknown = set(sys.argv[1:]) - {key.rstrip("*") for key in PLAN["plates"]}
    if unknown:
        sys.exit(f"Unknown plates: {sorted(unknown)}")
    for key, rows in PLAN["plates"].items():
        if not sys.argv[1:] or key.rstrip("*") in sys.argv[1:]:
            with tempfile.TemporaryDirectory(dir=bs.OUT) as tmp:
                slice_plate(key, rows, Path(tmp))
