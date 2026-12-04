#!/usr/bin/env python3
"""Fail-closed verdicts for the CAD gate (sc_build.py, assembly_view.py).

Status values:
  PASS        the measured value meets the requirement
  FAIL        it does not, or a KNOWN entry is stale (see below)
  KNOWN       it does not, an open decision (docs/DECISIONS.md) owns the miss, and the measured value is still at
              the pinned value within its tolerance; any other value is FAIL, so the pin doubles as a regression test
  UNVERIFIED  the check could not run or its result could not be read; the gate treats it as a failure
Rules for a KNOWN entry: it needs "known" (decision id or reason) and a pin. When the requirement is met the entry
is stale and FAILs until the "known" note is removed, so a later regression cannot hide behind an old note.

Every verdict is a dict {check, status, measured, required, method, detail, known?} and goes to
track-a-cad/out/cad_gate.json with the config hash and the SolidCraft version (tools/cad/sc_build.py writes it).
Standard library only. `python3 -I tools/cad/verdict.py --selftest`.
"""
import hashlib
import json
import sys
from pathlib import Path

PASS, FAIL, KNOWN, UNVERIFIED = "PASS", "FAIL", "KNOWN", "UNVERIFIED"
FAILING = (FAIL, UNVERIFIED)
ROOT = Path(__file__).resolve().parents[2]


def verdict(check, status, measured=None, required=None, method="", detail="", known=None):
    v = {"check": check, "status": status, "measured": measured, "required": required, "method": method, "detail": detail}
    if known:
        v["known"] = known
    return v


def judge(check, ok, measured, required, method, known=None, pin=None, tol=0.0, drift=None):
    """ok: requirement met. pin: pinned measured value (number or list); drift(measured, pin, tol) -> True when the
    measured value moved off the pin (default: any element differs by more than tol)."""
    if ok:
        if known:
            return verdict(check, FAIL, measured, required, method,
                           f"requirement met but marked known ({known}): drop the known note", known)
        return verdict(check, PASS, measured, required, method)
    if not known:
        return verdict(check, FAIL, measured, required, method)
    if pin is None:
        return verdict(check, FAIL, measured, required, method, "known without a pin: add the pinned value", known)
    drift = drift or _drift
    if drift(measured, pin, tol):
        return verdict(check, FAIL, measured, required, method, f"moved off the pin {pin} +-{tol}", known)
    return verdict(check, KNOWN, measured, required, method, f"pinned {pin} +-{tol}", known)


def _drift(measured, pin, tol):
    m = measured if isinstance(measured, (list, tuple)) else [measured]
    p = pin if isinstance(pin, (list, tuple)) else [pin]
    return len(m) != len(p) or any(abs(a - b) > tol for a, b in zip(m, p))


def failed(verdicts):
    return any(v["status"] in FAILING for v in verdicts)


def config_hash():
    return hashlib.sha256((ROOT / "config/pebble_walker_v13.json").read_bytes()).hexdigest()[:16]


def write(path, verdicts, **meta):
    doc = {"config_sha256_16": config_hash(), **meta, "failed": failed(verdicts),
           "counts": {s: sum(v["status"] == s for v in verdicts) for s in (PASS, FAIL, KNOWN, UNVERIFIED)},
           "verdicts": verdicts}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def selftest():
    j = lambda **k: judge("c", method="t", required=1, **k)["status"]
    assert j(ok=True, measured=1) == PASS
    assert j(ok=False, measured=2) == FAIL
    assert j(ok=True, measured=1, known="O1") == FAIL                         # stale known
    assert j(ok=False, measured=2, known="O1") == FAIL                        # no pin
    assert j(ok=False, measured=2.0, known="O1", pin=2.3, tol=0.5) == KNOWN
    assert j(ok=False, measured=3.0, known="O1", pin=2.3, tol=0.5) == FAIL    # drift
    assert j(ok=False, measured=[-2, 2], known="O1", pin=[-2, 2.4], tol=0.5) == KNOWN
    assert failed([verdict("a", PASS), verdict("b", UNVERIFIED)]) and not failed([verdict("a", KNOWN)])
    print("verdict selftest: OK")


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__))
