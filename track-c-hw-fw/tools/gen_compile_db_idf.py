#!/usr/bin/env python3
"""Filter the ESP-IDF compile DB to the fw-idf TUs and retarget it to upstream LLVM clang.

Apple's clang injects the macOS SDK even for riscv targets and cannot parse the
picolibc/ESP-IDF headers; upstream clang (brew llvm) with -nostdinc plus explicit
picolibc/libstdc++/resource include paths can (verified 2026-12-19, S7).
Requires: an existing IDF build (fw-idf/build/compile_commands.json) and brew llvm.
"""

import json
import shlex
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "track-c-hw-fw/fw-idf/build"
DB = BUILD / "compile_commands.json"
OUT = BUILD / "compile_commands_codecheck.json"
CLANG = Path("/opt/homebrew/opt/llvm/bin/clang++")
MAIN_DIR = ROOT / "track-c-hw-fw/fw-idf/main"
COMPONENTS_DIR = ROOT / "track-c-hw-fw/fw-idf/components"
# Own TUs: fw-idf/main (R1/D75 split) + fw-idf/components/bny_*/src (R5:
# bny_weights gen/stub TUs, bny_bench bench/stub TU). Managed components excluded.
TARGETS = {p.resolve() for p in MAIN_DIR.glob("*.cpp")} | {
    p.resolve() for comp in COMPONENTS_DIR.glob("bny_*") for p in comp.glob("src/*.cpp")
}


def find_sysroot(compiler: str) -> Path:
    # .../riscv32-esp-elf/bin/riscv32-esp-elf-g++ -> .../riscv32-esp-elf
    return Path(compiler).resolve().parent.parent


def rewrite(entry, sysroot: Path, resource_inc: Path) -> dict:
    raw = entry.get("arguments") or shlex.split(entry["command"])
    args = []
    for a in raw[1:]:
        if a.startswith("@"):
            args += shlex.split(Path(a[1:]).read_text())
        else:
            args.append(a)
    keep = [
        a
        for a in args
        if a.startswith(
            ("-I", "-D", "-std=", "-fno-exceptions", "-fno-rtti", "-isystem")
        )
    ]
    new = [
        str(CLANG),
        "--target=riscv32-unknown-elf",
        "-march=rv32imafc_zicsr_zifencei_zaamo_zalrsc",
        "-mabi=ilp32f",
        "-nostdinc",
        # -I (not -isystem): CodeChecker drops the resource-dir isystem when transforming commands.
        f"-I{resource_inc}",
        "-isystem",
        str(sysroot / "picolibc/include"),
        "-isystem",
        str(sysroot / "riscv32-esp-elf/include/c++/15.2.0"),
        "-isystem",
        str(sysroot / "riscv32-esp-elf/include/c++/15.2.0/riscv32-esp-elf/no-rtti"),
        "-isystem",
        str(sysroot / "riscv32-esp-elf/include/c++/15.2.0/riscv32-esp-elf"),
        *keep,
        "-c",
        entry["file"],
    ]
    return {"directory": entry["directory"], "file": entry["file"], "arguments": new}


def main() -> int:
    if not DB.exists():
        print(
            f"missing {DB} - run the IDF build first (idf.py --preview build)",
            file=sys.stderr,
        )
        return 1
    if not CLANG.exists():
        print(f"missing {CLANG} - brew install llvm", file=sys.stderr)
        return 1
    resource_inc = CLANG.resolve().parent.parent / "lib/clang/23/include"
    if not (resource_inc / "float.h").exists():
        # derive versioned resource dir generically
        cands = sorted(
            (CLANG.resolve().parent.parent / "lib/clang").glob("*/include/float.h")
        )
        if not cands:
            print("clang resource float.h not found under brew llvm", file=sys.stderr)
            return 1
        resource_inc = cands[0].parent
    entries = json.loads(DB.read_text())
    out = []
    for e in entries:
        if Path(e["file"]).resolve() in TARGETS:
            raw0 = (e.get("arguments") or shlex.split(e["command"]))[0]
            out.append(rewrite(e, find_sysroot(raw0), resource_inc))
    if not out:
        print("no fw-idf TUs found in IDF compile DB", file=sys.stderr)
        return 1
    OUT.write_text(json.dumps(out, indent=2) + "\n")
    print(f"wrote {OUT} ({len(out)} TUs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
