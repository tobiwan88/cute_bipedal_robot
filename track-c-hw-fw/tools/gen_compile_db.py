#!/usr/bin/env python3
"""Generate compile_commands.json for the host code (fw-common + fw-app, all C++).

Same flags as the CMake builds minus -Werror (the analyzer must not die on warnings).
fw-idf/main.cpp is excluded: its compilation database needs the ESP-IDF cross
toolchain; CodeChecker on the target build is a documented follow-up.
"""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # repo root
TC = ROOT / "track-c-hw-fw"
GEN_HDR = TC / "fw-app/include/bny_config_gen.hpp"
if not GEN_HDR.exists():
    subprocess.run([sys.executable, str(TC / "fw-app/gen_config.py")], check=True)

entries = []
for src in sorted((TC / "fw-common/src").glob("*.cpp")):
    entries.append(
        {
            "directory": str(ROOT),
            "file": str(src),
            "arguments": [
                "/usr/bin/clang++",
                "-std=c++23",
                f"-I{TC / 'fw-common/include'}",
                "-c",
                str(src),
            ],
        }
    )
for src in sorted((TC / "fw-app/src").glob("*.cpp")):
    entries.append(
        {
            "directory": str(ROOT),
            "file": str(src),
            "arguments": [
                "/usr/bin/clang++",
                "-std=c++23",
                f"-I{TC / 'fw-app/include'}",
                f"-I{TC / 'fw-common/include'}",
                "-c",
                str(src),
            ],
        }
    )
out = TC / "compile_commands.json"
out.write_text(json.dumps(entries, indent=2) + "\n")
print(f"wrote {out} ({len(entries)} TUs)")
