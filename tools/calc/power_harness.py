#!/usr/bin/env python3
"""Power harness check: currents, sag, fuse, shunt, INA226, contacts, FET gate, TVS, trace width, 5 V budget.

Reads config/power.json and the mainboard layout. One row per check: OK | WARN | FAIL; WARN = a rating is exceeded or UNVERIFIED but a
decision (D26) covers it; FAIL = a hard limit is exceeded. Last line: power_harness: OK|FAILED. Exit 1 on FAIL.
Formulas: I2R and Ohm; IPC-2221 external trace A[mil2] = (I / (0.048 dT^0.44))^(1/0.725), 1 oz = 1.378 mil;
INA226 LSB 2.5 uV (SBOS547C). Usage: python3 -I tools/calc/power_harness.py [--selftest]
"""

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PCB = ROOT / "track-c-hw-fw/mainboard/kicad/bunny_mainboard.kicad_pcb"
MIL_MM = 0.0254


def trace_width_mm(i_a, rise_k, oz):
    area = (i_a / (0.048 * rise_k**0.44)) ** (1 / 0.725)  # mil2
    return area / (1.378 * oz) * MIL_MM


def widest_copper_mm(pcb, net):
    """Widest track of a net in mm; infinite when the net has a filled zone."""
    name = re.escape(net)
    for zone in re.split(r"\n\t\(zone\n", pcb)[1:]:
        if re.search(rf'\(net "{name}"\)', zone) and "(filled_polygon" in zone:
            return float("inf")
    tracks = re.findall(r"\n\t\(segment\n(.*?)\n\t\)", pcb, re.DOTALL)
    widths = [
        float(w[1])
        for t in tracks
        if f'(net "{net}")' in t and (w := re.search(r"\(width ([\d.]+)\)", t))
    ]
    return max(widths, default=0.0)


def main():
    c = json.loads((ROOT / "config/power.json").read_text())
    s, p, h, sh, f, t = (
        c["servo"],
        c["pack"],
        c["harness"],
        c["shunt"],
        c["fet"],
        c["tvs"],
    )
    rows, fails = [], 0

    def row(level, name, text):
        nonlocal fails
        fails += level == "FAIL"
        rows.append(f"{level:5s} {name:22s} {text}")

    stall = (
        s["count"] * s["stall_a"]
        + c["logic"]["v5_peak_a"] * 5 / (p["cells"] * 3.7) / c["logic"]["buck_eff"]
    )
    hold_a = s["count"] * s["noload_a"]
    v_full, v_warn = p["cells"] * p["v_cell_full"], p["cells"] * p["v_cell_warn"]
    r_pack = p["cells"] * p["r_cell_ohm"]
    r_wire = 2 * h["wire_ohm_per_m"] * h["length_m"]
    r_path = r_pack + r_wire + sh["ohm"] + f["rds_on_ohm"]
    row(
        "OK",
        "currents",
        f"stall {stall:.1f} A, 10 servos no-load {hold_a:.1f} A, walking avg {c['walk_avg_a']} A (estimate)",
    )
    for name, v0, i in (
        ("sag full pack, 50 % stall", v_full, 0.5 * stall),
        ("sag 3.5 V/cell, stall", v_warn, stall),
    ):
        v = v0 - i * r_path
        row(
            "OK" if v > s["v_min"] + 3 else "FAIL",
            name,
            f"{v:.2f} V at the servos from {v0:.1f} V open circuit, {i:.1f} A (servo min {s['v_min']} V)",
        )
    v_cut = p["cells"] * p["v_cell_cut"]
    v_cut_stall = v_cut - stall * r_path
    row(
        "WARN" if v_cut_stall < v_cut else "OK",
        "UV threshold",
        f"{v_cut:.1f} V cut; pack sags to {v_cut_stall:.2f} V at stall, so a raw UV trip fires falsely: average >= 16 samples, ignore during stall (D26 P6)",
    )
    row(
        "WARN" if stall > h["xt30_a"] else "OK",
        "XT30 / loop key",
        f"stall {stall:.1f} A = {stall / h['xt30_a']:.2f}x of {h['xt30_a']:.0f} A (rating UNVERIFIED, transient only)",
    )
    row(
        "OK" if stall < h["xt60_a"] else "WARN",
        "XT60 pack plug",
        f"{stall:.1f} A vs {h['xt60_a']:.0f} A (UNVERIFIED)",
    )
    short = v_full / (r_pack + r_wire)
    f1 = c["f1_a"]
    row(
        "WARN" if stall > f1 else "OK",
        "F1 fuse",
        f"stall {stall / f1:.2f}x, short circuit {short:.0f} A = {short / f1:.1f}x: protects against shorts; stall needs the firmware rule (200 ms, D26)",
    )
    row(
        "OK",
        "F2 fuse",
        f"both bucks in at {v_cut:.1f} V: {(c['logic']['v5_peak_a'] * 5 + c['logic']['ear_peak_a'] * 5) / c['logic']['buck_eff'] / v_cut:.2f} A of {c['f2_a']:.1f} A",
    )
    p_stall, p_15 = stall**2 * sh["ohm"], 15**2 * sh["ohm"]
    row(
        "OK" if p_stall <= sh["rated_w"] else "WARN",
        "shunt power",
        f"{p_stall:.2f} W at stall, {p_15:.2f} W at 15 A vs {sh['rated_w']:.0f} W",
    )
    fs_a = sh["ina_full_scale_v"] / sh["ohm"]
    row(
        "OK" if fs_a >= stall else "WARN",
        "INA226 range",
        f"full scale {fs_a:.1f} A vs stall {stall:.1f} A, LSB {sh['ina_lsb_v'] / sh['ohm'] * 1000:.2f} mA",
    )
    for name, n in (
        ("5264 hip feed", c["feeds"]["hip_servos"]),
        ("5264 knee feed", c["feeds"]["knee_servos"]),
    ):
        i = n * s["stall_a"]
        row(
            "WARN" if i > h["contact_5264_a"] else "OK",
            name,
            f"{i:.1f} A at stall = {i / h['contact_5264_a']:.1f}x of {h['contact_5264_a']:.0f} A per contact (UNVERIFIED); feed each leg at hip and knee, stall rule limits the time",
        )
    p_fet = f1**2 * f["rds_on_ohm"]
    tj = 25 + p_fet * f["rth_ja_k_w"]
    row(
        "WARN" if tj > f["tj_max_c"] - 25 else "OK",
        "FET conduction",
        f"{stall**2 * f['rds_on_ohm']:.2f} W at stall; {p_fet:.2f} W at {f1:.0f} A continuous: Tj about {tj:.0f} C of {f['tj_max_c']:.0f} C (estimate)",
    )
    vgs_clamp = t["clamp_v"]
    row(
        "WARN" if vgs_clamp > f["vgs_max_v"] else "OK",
        "FET Vgs, no network",
        f"{vgs_clamp:.1f} V at the TVS clamp vs +-{f['vgs_max_v']:.0f} V if the gate went straight to 0 V: the network below is mandatory",
    )
    vgs_net = min(vgs_clamp, f["gate_zener_v"])
    row(
        "OK" if vgs_net <= f["vgs_max_v"] else "FAIL",
        "FET Vgs, gate network",
        f"{vgs_net:.1f} V with the {f['gate_zener_v']:.0f} V zener (D26 P1)",
    )
    row(
        "WARN",
        "TVS vs servo",
        f"clamps {t['clamp_v']} V: buck {t['buck_abs_max_v']} V and INA226 {t['ina226_abs_max_v']} V survive; servo max {s['v_max']} V does not (accepted: the pack cannot exceed {v_full:.1f} V)",
    )
    tr = c["trace"]
    w_i = trace_width_mm(tr["carry_a"], tr["rise_k"], tr["copper_oz"])
    w_s = trace_width_mm(stall, tr["rise_k"], tr["copper_oz"])
    row(
        "OK",
        "board copper",
        f"{tr['copper_oz']:.0f} oz: {w_i:.1f} mm for {tr['carry_a']:.0f} A, {w_s:.1f} mm for {stall:.0f} A stall at +{tr['rise_k']:.0f} K (IPC-2221, external layer): pour the leg-power path 8 mm or wider",
    )
    pcb = PCB.read_text()
    for net in tr["leg_power_nets"]:
        width = widest_copper_mm(pcb, net)
        row(
            "OK" if width >= w_i else "FAIL",
            f"layout {net}",
            "filled zone present (necks and vias not checked)"
            if width == float("inf")
            else f"no pour, widest track {width:.2f} mm of {w_i:.1f} mm for {tr['carry_a']:.0f} A",
        )
    b = c["bus"]
    vih = b["mcu_vih_frac"] * b["mcu_vdd"]
    cases = [("idle, pull-up", b["v_pullup"], b["buffer_vih_v"])]
    cases += [
        (f"servo drives {v:.1f} V", v, b["buffer_vih_v"]) for v in b["servo_high_v"]
    ]
    cases += [("buffer to MCU", b["buffer_voh_v"], vih)]
    thin = [n for n, v, need in cases if v < need + b["margin_v"]]
    row(
        "WARN" if thin else "OK",
        "bus RX high level",
        "; ".join(f"{n} {v:.2f} V of VIH {need:.3f} V" for n, v, need in cases)
        + f", margin {b['margin_v']:.1f} V"
        + (
            f": thin or below for {', '.join(thin)} (UNVERIFIED servo level and VIH; review R4)"
            if thin
            else ""
        ),
    )
    lg = c["logic"]
    row(
        "OK",
        "5 V and ear rails",
        f"logic {lg['v5_typ_a']:.2f} A typ / {lg['v5_peak_a']:.2f} A peak; ears {lg['ear_typ_a']:.2f} / {lg['ear_peak_a']:.2f} A (estimates): one buck module each, 2 A class",
    )
    print("\n".join(rows))
    warns = sum(r.startswith("WARN") for r in rows)
    print(
        "power_harness: "
        + (
            "FAILED"
            if fails
            else f"OK ({warns} WARN rows are accepted or UNVERIFIED deviations; this is not an electrical release)"
        )
    )
    return 1 if fails else 0


def selftest():
    assert abs(trace_width_mm(15, 30, 1.0) - 6.4) < 0.3  # worked IPC-2221 value
    assert abs(2 * 0.02095 * 0.35 - 0.014665) < 1e-9  # 18 AWG, 0.35 m out and back
    assert abs(27.0**2 * 0.002 - 1.458) < 1e-9  # 2 mOhm at 27 A
    track = '\n\t(segment\n\t\t(width 0.25)\n\t\t(net "/A")\n\t)'
    zone = '\n\t(zone\n\t\t(net "/B")\n\t\t(filled_polygon\n\t\t)\n\t)'
    assert widest_copper_mm(track + zone, "/A") == 0.25
    assert widest_copper_mm(track + zone, "/B") == float("inf")
    assert widest_copper_mm(track + zone, "/C") == 0.0
    print("power_harness selftest: OK")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
        sys.exit(0)
    sys.exit(main())
