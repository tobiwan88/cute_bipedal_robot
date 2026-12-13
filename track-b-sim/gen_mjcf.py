#!/usr/bin/env python3
"""Generate bunny.xml (MJCF) from config/bunny.json.

Kinematic chain per leg: torso -> hip_yaw(Z) -> hip_roll(X) -> hip_pitch(Y) -> knee(Y) -> ankle(Y) -> foot.
Sign convention (matches the spec): hip pitch -15 = thigh forward, knee +30 = shin back, ankle -15 = foot flat.
Usage:  python gen_mjcf.py            (writes bunny.xml next to this file)
"""

import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE.parent / "config" / "bunny.json").read_text())

mm = lambda v: v / 1000.0
g2kg = lambda v: v / 1000.0

L = CFG["legs"]
LIM = CFG["joint_limits_deg"]
SV = CFG["servo_sts3215"]
FT = CFG["foot"]
SH = CFG["shell"]
MB = CFG["mass_budget_g"]

SERVO = g2kg(SV["mass_g"])
TORQUE = SV["stall_torque_nm"]

# heights at neutral pose (m)
hp, kp, ap = (L["neutral_pose_deg"][k] for k in ("hip_pitch", "knee", "ankle"))
HIP_Z = mm(
    L["ankle_height"]
    + L["thigh"] * math.cos(math.radians(hp))
    + L["shin"] * math.cos(math.radians(hp + kp))
)
FLOOR_Z = HIP_Z + mm(
    L["roll_above_pitch"] + L["yaw_horn_above_roll"]
)  # torso origin = pelvis floor
SHELL_Z0 = -0.006  # shell bottom relative to torso origin


def f(*v):
    return " ".join(f"{x:.5g}" for x in v)


def leg(side):
    """side: +1 left, -1 right"""
    n = "l" if side > 0 else "r"
    y = side * mm(L["hip_spacing"] / 2)
    yaw = LIM["hip_yaw"]
    yaw_rng = (
        (yaw["toe_in"], yaw["toe_out"])
        if side > 0
        else (-yaw["toe_out"], -yaw["toe_in"])
    )
    r0, r1 = LIM["hip_roll"]
    roll_rng = (r0, r1) if side > 0 else (-r1, -r0)
    pb = MB["per_leg"]
    ex = g2kg(
        MB.get("per_body_extra", 10.0)
    )  # bearings, screws, wiring, pad per body (mass_budget.py)
    # body masses: each body carries the bracket/link plus the servo housed in it
    m_yaw = (
        g2kg(pb["hip_bracket_P02_P03"] / 2) + SERVO + ex
    )  # P02 + roll servo + screws
    m_roll = g2kg(pb["hip_bracket_P02_P03"] / 2) + SERVO + ex  # P03 + pitch servo
    m_thigh = g2kg(pb["thigh_P04"]) + SERVO + ex  # P04 + knee servo
    m_shin = g2kg(pb["shin_P05"]) + SERVO + ex  # P05 + ankle servo
    m_foot = g2kg(pb["foot_P06"]) + ex  # P06 + EPDM pad
    fx = mm(FT["ankle_aft_of_centre"])
    ah = mm(L["ankle_height"])
    fhx, fhy, fhz = mm(FT["length"] / 2), mm(FT["width"] / 2), mm(FT["thickness"] / 2)
    sh = mm(L["shin"])
    th = mm(L["thigh"])
    return f"""
    <body name="{n}_hip_yaw" pos="0 {y:.4f} 0">
      <joint name="{n}_hip_yaw" axis="0 0 1" range="{f(*yaw_rng)}" class="sts"/>
      <inertial pos="0 {-side * 0.012:.4f} -0.020" mass="{m_yaw:.4f}" diaginertia="2.2e-5 1.8e-5 2.0e-5"/>
      <geom class="vis_srv" type="box" size="0.0175 0.0226 0.0124" pos="0 {-side * 0.0125:.4f} {-mm(L["yaw_horn_above_roll"]):.4f}"/>
      <body name="{n}_hip_roll" pos="0 0 {-mm(L["yaw_horn_above_roll"]):.4f}">
        <joint name="{n}_hip_roll" axis="1 0 0" range="{f(*roll_rng)}" class="sts"/>
        <inertial pos="-0.010 0 -0.024" mass="{m_roll:.4f}" diaginertia="2.0e-5 2.4e-5 1.9e-5"/>
        <geom class="vis_srv" type="box" size="0.0226 0.0175 0.0124" pos="-0.0125 0 {-mm(L["roll_above_pitch"]):.4f}"/>
        <body name="{n}_thigh" pos="0 0 {-mm(L["roll_above_pitch"]):.4f}">
          <joint name="{n}_hip_pitch" axis="0 1 0" range="{f(*LIM["hip_pitch"])}" class="sts"/>
          <inertial pos="0 0 {-th * 0.62:.4f}" mass="{m_thigh:.4f}" diaginertia="7.5e-5 8.0e-5 1.6e-5"/>
          <geom class="link" type="box" size="0.0159 0.019 {th / 2:.4f}" pos="0 0 {-th / 2:.4f}"/>
          <body name="{n}_shin" pos="0 0 {-th:.4f}">
            <joint name="{n}_knee" axis="0 1 0" range="{f(*LIM["knee"])}" class="sts"/>
            <inertial pos="0 0 {-sh * 0.62:.4f}" mass="{m_shin:.4f}" diaginertia="7.5e-5 8.0e-5 1.6e-5"/>
            <geom name="{n}_shin_col" class="link" type="box" size="0.0159 0.019 {sh / 2:.4f}" pos="0 0 {-sh / 2:.4f}" contype="2" conaffinity="0"/>
            <body name="{n}_foot" pos="0 0 {-sh:.4f}">
              <joint name="{n}_ankle" axis="0 1 0" range="{f(*LIM["ankle"])}" class="sts"/>
              <inertial pos="{fx:.4f} 0 {-ah + fhz:.4f}" mass="{m_foot:.4f}" diaginertia="1.2e-5 3.0e-5 4.0e-5"/>
              <geom name="{n}_sole" class="foot" type="box" size="{fhx:.4f} {fhy:.4f} {fhz:.4f}" pos="{fx:.4f} 0 {-ah + fhz:.4f}"/>
              <site name="{n}_foot_site" pos="{fx:.4f} 0 {-ah:.4f}"/>
            </body>
          </body>
        </body>
      </body>
    </body>"""


def build():
    torso_mass = (
        g2kg(MB["torso_without_legs"]) + 2 * SERVO
    )  # yaw servos live in the pelvis
    jn = [
        f"{s}_{j}"
        for s in "lr"
        for j in ("hip_yaw", "hip_roll", "hip_pitch", "knee", "ankle")
    ]
    acts = "\n".join(f'    <position name="{j}" joint="{j}" class="sts"/>' for j in jn)
    sens = "\n".join(f'    <jointpos name="{j}_pos" joint="{j}"/>' for j in jn)
    q_neutral = []
    for s in "lr":
        q_neutral += [0, 0, math.radians(hp), math.radians(kp), math.radians(ap)]
    key_q = f(0, 0, FLOOR_Z + 0.0005, 1, 0, 0, 0, *q_neutral)
    key_ctrl = f(*q_neutral)
    shz = mm(SH["height"]) / 2
    obs_geoms = "\n".join(
        f'    <geom name="obs_{i:02d}" type="box" size="0.1 0.1 0.01" pos="0 0 -5.0" '
        f'rgba="0.62 0.56 0.48 1" friction="1.0 0.02 0.002" contype="1" conaffinity="3"/>'
        for i in range(16)
    )
    return f"""<mujoco model="bunny_{CFG["revision"]}">
  <!-- generated by gen_mjcf.py from config/bunny.json - do not hand-edit -->
  <compiler angle="degree" autolimits="true"/>
  <option timestep="0.002" integrator="implicitfast"/>
  <asset>
    <hfield name="terrain_hf" nrow="240" ncol="240" size="12.0 12.0 0.80 0.10"/>
  </asset>
  <default>
    <default class="sts">
      <joint damping="0.08" armature="0.006" frictionloss="0.02"/>
      <position kp="12" kv="0.15" forcerange="-{TORQUE} {TORQUE}" ctrlrange="-3.14 3.14"/>
    </default>
    <default class="link"><geom rgba="0.72 0.78 0.84 1" contype="0" conaffinity="0" group="1"/></default>
    <default class="vis_srv"><geom rgba="0.15 0.16 0.19 1" contype="0" conaffinity="0" group="1"/></default>
    <default class="foot"><geom rgba="0.3 0.35 0.4 1" friction="1.0 0.02 0.002" condim="4" priority="1"/></default>
  </default>
  <worldbody>
    <light pos="0 0 2" dir="0 0 -1" directional="true"/>
    <geom name="floor" type="plane" size="0 0 0.05" rgba="0.85 0.85 0.82 1" contype="1" conaffinity="3"/>
    <geom name="terrain_hf" type="hfield" hfield="terrain_hf" pos="0 0 -5.0" rgba="0.78 0.76 0.70 1" friction="1.0 0.02 0.002" contype="1" conaffinity="3"/>
{obs_geoms}
    <body name="torso" pos="0 0 {FLOOR_Z:.4f}">
      <freejoint name="root"/>
      <!-- torso mass incl. battery, electronics, shell and both hip-yaw servos; CoM low because the battery sits on the pelvis -->
      <inertial pos="0 0 0.030" mass="{torso_mass:.4f}" diaginertia="2.6e-3 2.0e-3 2.4e-3"/>
      <geom name="shell" type="ellipsoid" size="{mm(SH["depth_x"]) / 2:.4f} {mm(SH["width_y"]) / 2:.4f} {shz:.4f}" pos="0 0 {SHELL_Z0 + shz:.4f}"
            rgba="0.89 0.92 0.95 1" contype="1" conaffinity="1" mass="0"/>
      <site name="imu" pos="0 0 {mm(CFG["deck"]["height_above_pelvis"] + 2.0):.3f}"/>
{leg(+1)}
{leg(-1)}
    </body>
  </worldbody>
  <contact><exclude body1="l_foot" body2="r_foot"/></contact>
  <actuator>
{acts}
  </actuator>
  <sensor>
    <framequat name="imu_quat" objtype="site" objname="imu"/>
    <gyro name="imu_gyro" site="imu"/>
    <accelerometer name="imu_acc" site="imu"/>
{sens}
  </sensor>
  <keyframe>
    <key name="stand" qpos="{key_q}" ctrl="{key_ctrl}"/>
  </keyframe>
</mujoco>
"""


if __name__ == "__main__":
    out = HERE / "bunny.xml"
    out.write_text(build())
    print(
        f"wrote {out}  (hip pitch z = {HIP_Z * 1000:.1f} mm, pelvis floor z = {FLOOR_Z * 1000:.1f} mm)"
    )
