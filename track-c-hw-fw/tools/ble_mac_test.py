"""macOS BLE smoke test for the B.U.N.N.Y. robot firmware.

Purpose: scan for the robot over BLE, connect, subscribe to telemetry
notifications, and send a fixed command sequence (STAND / WALK / SIT /
ESTOP). Each step is reported as PASS/FAIL; exit 0 only if all pass.

Expected firmware: track-c-hw-fw/fw-idf (ESP32-S31, NimBLE), advertising
the device name "BUNNY" with GATT service 0xFFF0:
  - 0xFFF1  WRITE       packed bny_cmd_t (16 bytes, little-endian)
  - 0xFFF2  READ/NOTIFY bny_telem_t (32 bytes; currently zeros)

Command wire format (bny_link.h, packed):
  int16 vx_mm_s, int16 vy_mm_s, int16 yaw_mrad_s, uint8 mode,
  int8 ear_deg[2], uint8 flags, uint8 reserved[6]
  Wire mode: 0=STAND, 1=WALK, 2=SIT, 3=ESTOP.

Known protocol gap: the firmware's internal Mode::Squat has no wire
value yet, so SQUAT cannot be requested over BLE; sending 2 arrives
as SIT.

Run:
  .venv/bin/python track-c-hw-fw/tools/ble_mac_test.py
  .venv/bin/python track-c-hw-fw/tools/ble_mac_test.py --name BUNNY --scan-seconds 10
  .venv/bin/python track-c-hw-fw/tools/ble_mac_test.py --address <ADDR>

Exit codes: 0 = all steps passed, 1 = a step failed, 2 = device not found.
"""

import argparse
import asyncio
import struct
import sys

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError

SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"
CMD_UUID = "0000fff1-0000-1000-8000-00805f9b34fb"
TELEM_UUID = "0000fff2-0000-1000-8000-00805f9b34fb"

MODE_STAND, MODE_WALK, MODE_SIT, MODE_ESTOP = 0, 1, 2, 3

CMD_FMT = "<hhhBbbB6x"  # vx, vy, yaw, mode, ear[0], ear[1], flags, reserved[6]
assert struct.calcsize(CMD_FMT) == 16

# (label, mode, vx_mm_s, vy_mm_s, yaw_mrad_s)
SEQUENCE = [
    ("STAND", MODE_STAND, 0, 0, 0),
    ("WALK forward", MODE_WALK, 200, 0, 0),
    ("WALK yaw", MODE_WALK, 0, 0, 300),
    ("SIT", MODE_SIT, 0, 0, 0),
    ("ESTOP", MODE_ESTOP, 0, 0, 0),
    # After ESTOP firmware stays zeroed until a fresh command; STAND resumes.
    ("STAND again", MODE_STAND, 0, 0, 0),
]


def pack_cmd(mode: int, vx: int, vy: int, yaw: int) -> bytes:
    return struct.pack(CMD_FMT, vx, vy, yaw, mode, 0, 0, 0)


async def run(args: argparse.Namespace) -> int:
    if args.address:
        target: object = args.address
        print(f"Using given address {args.address} (no scan).")
    else:
        print(f"Scanning {args.scan_seconds:g}s for device {args.name!r} ...")
        try:
            found = await BleakScanner.discover(
                timeout=args.scan_seconds, return_adv=True
            )
        except BleakError as exc:
            print(f"FAIL scan: {exc} (is Bluetooth on / permitted?)")
            return 1
        matches = [
            (dev, adv)
            for dev, adv in found.values()
            if (adv.local_name or dev.name) == args.name
        ]
        if not matches:
            print(f"FAIL: no device named {args.name!r} found.")
            print("Discovered devices (name, address, rssi):")
            if not found:
                print("  (none)")
            for dev, adv in found.values():
                name = adv.local_name or dev.name or "(unnamed)"
                print(f"  {name}  {dev.address}  rssi={adv.rssi}")
            return 2
        # If several match, use the strongest signal.
        target, adv = max(matches, key=lambda pair: pair[1].rssi)
        print(f"Found {args.name!r} at {target.address} (rssi={adv.rssi}).")

    failures: list[str] = []
    telem_count = 0

    def on_telem(_sender: object, data: bytearray) -> None:
        nonlocal telem_count
        telem_count += 1
        print(f"  TELEM #{telem_count} ({len(data)}B): {bytes(data).hex()}", flush=True)

    try:
        async with BleakClient(target, timeout=15.0) as client:
            print("PASS connect")
            try:
                await client.start_notify(TELEM_UUID, on_telem)
                print(f"PASS subscribe notifications on {TELEM_UUID}")
            except BleakError as exc:
                failures.append("subscribe")
                print(f"FAIL subscribe: {exc}")

            for i, (label, mode, vx, vy, yaw) in enumerate(SEQUENCE, 1):
                payload = pack_cmd(mode, vx, vy, yaw)
                detail = (
                    f"[{i}/{len(SEQUENCE)}] {label} mode={mode} "
                    f"vx={vx} vy={vy} yaw={yaw}"
                )
                try:
                    # response=None (default): let bleak match the
                    # characteristic's write property.
                    await client.write_gatt_char(CMD_UUID, payload)
                    print(f"PASS write {detail} payload={payload.hex()}")
                except BleakError as exc:
                    failures.append(label)
                    print(f"FAIL write {detail}: {exc}")
                if i < len(SEQUENCE):
                    await asyncio.sleep(1.0)
    except BleakError as exc:
        failures.append("connect")
        print(f"FAIL connect: {exc}")

    print(f"Telemetry frames received: {telem_count}")
    if failures:
        print(f"FAIL summary: failed steps: {', '.join(failures)}")
        return 1
    print(f"PASS summary: all {len(SEQUENCE)} writes and setup succeeded.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", default="BUNNY", help="BLE device name to scan for")
    parser.add_argument(
        "--scan-seconds", type=float, default=10.0, help="Scan duration in seconds"
    )
    parser.add_argument(
        "--address",
        default=None,
        help="Connect directly to this address instead of scanning "
        "(on macOS this is the CoreBluetooth UUID)",
    )
    return asyncio.run(run(parser.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
