#!/usr/bin/env python3
"""CAD gate verdicts (sc_build.py, assembly_view.py): PASS | WARN | FAIL.
Met -> PASS; not met with a known note (open decision) -> WARN; not met without a note, or could not run -> FAIL.
`python3 -I tools/cad/verdict.py --selftest`."""
import hashlib
import json
import sys
from pathlib import Path

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
STATUSES = (PASS, WARN, FAIL)
ROOT = Path(__file__).resolve().parents[2]


def verdict(check, status, measured=None, required=None, method="", detail="", known=None):
    v = {"check": check, "status": status, "measured": measured, "required": required, "method": method, "detail": detail}
    if known:
        v["known"] = known
    return v


def judge(check, ok, measured, required, method, known=None):
    if ok:
        return verdict(check, PASS, measured, required, method)
    if known:
        return verdict(check, WARN, measured, required, method, f"known: {known}", known)
    return verdict(check, FAIL, measured, required, method)


def failed(verdicts):
    return any(v["status"] == FAIL for v in verdicts)


def counts(verdicts):
    return {s: sum(v["status"] == s for v in verdicts) for s in STATUSES}


def config_hash():
    return hashlib.sha256((ROOT / "config/pebble_walker.json").read_bytes()).hexdigest()[:16]


def write(path, verdicts, **meta):
    doc = {"config_sha256_16": config_hash(), **meta, "failed": failed(verdicts), "counts": counts(verdicts),
           "verdicts": verdicts}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(doc, indent=1) + "\n")
    return doc


def selftest():
    j = lambda **k: judge("c", method="t", required=1, **k)["status"]
    assert j(ok=True, measured=1) == PASS
    assert j(ok=True, measured=1, known="O1") == PASS          # leftover note is ignored
    assert j(ok=False, measured=2) == FAIL
    assert j(ok=False, measured=2, known="O1") == WARN
    assert failed([verdict("a", PASS), verdict("b", FAIL)]) and not failed([verdict("a", WARN)])
    assert counts([verdict("a", PASS), verdict("b", WARN)]) == {PASS: 1, WARN: 1, FAIL: 0}
    print("verdict selftest: OK")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__))
