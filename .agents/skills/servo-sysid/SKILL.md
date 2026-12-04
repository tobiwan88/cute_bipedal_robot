---
name: servo-sysid
description: Runs STS3215 servo bench work and sim-to-real fitting on Pebble-Walker - sts_bench.py (scan, set ID, return delay, step and chirp logs), bring-up on the P11 bench stand, fitting kp / damping / armature / latency / torque limits into config, bench vs sim comparison, temperature and current logging. Use for servo bench or actuator-model work; anything that moves a servo needs the engineer's go. Read robot-base first.
---

# Servo bench and system identification

Read `robot-base`. Tool: `track-c-hw-fw/bench/sts_bench.py` (USB-TTL half-duplex adapter). Safe default: `--selftest`.

## Safety (hardware moves; ask first)
- Run commands that move a servo, write EEPROM (ID, return delay, limits) or apply 12 V only on the engineer's go,
  one servo on the bus for ID changes, the leg clamped on P11, the power switch in reach.
- Register addresses follow Feetech's SMS/STS table and are UNVERIFIED: check against the servo's firmware table
  before any EEPROM write; read back after writing (review).
- Start step/chirp amplitudes small (a few degrees) inside the joint's config limits; widen only after a clean run.
- Watch temperature and current in every log; stop on a temperature rise the engineer set as the limit.
- The serial port name is private: pass it on the command line, never commit it (privacy check).

## Logging
- Every log file carries: servo ID, joint, supply voltage, load (free / leg / leg + mass), command type, amplitude,
  frequency range, sample rate, date, config revision. Logs go to `bench/logs/` (keep small CSVs; large raw files ignored).
- Measure at the real bus rate (1 Mbps) and return delay 0, like the robot.

## Fitting (script, not eyeballing)
- Fit kp, damping, armature, latency (and backlash, torque limit vs current) with a script in `tools/calc/` that reads
  the logs and replays the same command in MuJoCo; it prints the fitted values and the residual per log.
- Accept a fit with a held-out log: residual and phase lag at the chirp's key frequencies within the agreed limit.
- Write fitted values to config (actuator block) with the log names as source; regenerate MJCF; rerun `stand_test.py`.
- Set DR ranges in `pebble_env.py` around the fitted values (spread across servos + temperature).

## Bring-up order (one leg on P11, then two, then stand on a harness)
1. Scan, set IDs per spec joint index, return delay 0, read back.
2. Position hold at neutral; check direction and zero offset per joint against the MJCF joint sign.
3. Step and chirp per joint; fit; compare with sim.
4. Firmware loop at 250 Hz with sync-write/read; check the bus budget on a logic analyser against the C test numbers.
5. Watchdog test: stop the ESP32 link, the motion MCU must hold stance within 200 ms (`timing_ms.cmd_watchdog`).

## Pitfalls
| Symptom | Cause | Fix |
|---|---|---|
| No reply from any servo | baud or TX/RX/DIR wiring, return delay | scan at default baud, check the 74HCT126 DIR line |
| Two servos answer as one | duplicate ID | one servo on the bus when setting IDs |
| Sim leg faster than bench | armature / latency too low | fit from chirp phase, not from step overshoot alone |
| Joint moves the wrong way | sign convention | fix in config / firmware mapping, not by flipping the policy |
