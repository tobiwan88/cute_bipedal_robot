#!/usr/bin/env python3
"""STS3215 bench tool for the USB bus-servo adapter (week 1-4: servo checks + system identification).

    pip install pyserial
    python sts_bench.py --selftest                              # no hardware: checks packet bytes
    python sts_bench.py --port /dev/tty.usbserial-XXXX scan     # find IDs 1..20
    python sts_bench.py --port ... setid 1 3                    # change ID 1 -> 3 (one servo on the bus!)
    python sts_bench.py --port ... delay0 3                     # return delay -> 0 (needed for 250 Hz)
    python sts_bench.py --port ... step 3 --amp 0.3 --reps 5    # step response log -> step_id3.csv
    python sts_bench.py --port ... chirp 3 --amp 0.15           # 0.5-8 Hz chirp log -> chirp_id3.csv

The CSVs (t, goal_rad, pos_rad, speed, load, current) feed the actuator model in track-b-sim
(latency, bandwidth, backlash, torque/current). Register addresses: verify against Feetech's STS memory table.
"""

import argparse
import csv
import math
import sys
import time

REG = {
    "ID": 0x05,
    "RETURN_DELAY": 0x07,
    "TORQUE": 0x28,
    "ACC": 0x29,
    "GOAL_POS": 0x2A,
    "LOCK": 0x37,
    "POS": 0x38,
    "SPEED": 0x3A,
    "LOAD": 0x3C,
    "VOLT": 0x3E,
    "TEMP": 0x3F,
    "CURRENT": 0x45,
}
PING, READ, WRITE = 0x01, 0x02, 0x03


def pkt(sid, ins, params=b""):
    body = bytes([sid, len(params) + 2, ins]) + bytes(params)
    return b"\xff\xff" + body + bytes([(~sum(body)) & 0xFF])


def rad2t(r):
    return max(0, min(4095, round(2048 + r * 4096 / (2 * math.pi))))


def t2rad(t):
    return (t - 2048) * 2 * math.pi / 4096


def sm(v, bit):
    return -(v & ((1 << bit) - 1)) if v & (1 << bit) else v & ((1 << bit) - 1)


class Bus:
    def __init__(self, port, baud=1_000_000):
        import serial

        self.s = serial.Serial(port, baud, timeout=0.02)

    def txrx(self, p, nreply):
        self.s.reset_input_buffer()
        self.s.write(p)
        r = self.s.read(
            len(p) + nreply
        )  # many adapters echo the TX bytes on half-duplex
        if len(r) >= len(p) + nreply and r[: len(p)] == p:
            r = r[len(p) :]
        return r[-nreply:] if nreply else r

    def status(self, r, sid, n):
        if len(r) != 6 + n or r[:2] != b"\xff\xff" or r[2] != sid:
            return None
        if ((~sum(r[2:-1])) & 0xFF) != r[-1]:
            return None
        return r[5 : 5 + n]

    def ping(self, sid):
        return self.status(self.txrx(pkt(sid, PING), 6), sid, 0) is not None

    def read(self, sid, addr, n):
        return self.status(self.txrx(pkt(sid, READ, [addr, n]), 6 + n), sid, n)

    def write(self, sid, addr, data):
        return (
            self.status(self.txrx(pkt(sid, WRITE, [addr, *data]), 6), sid, 0)
            is not None
        )

    def state(self, sid):
        d = self.read(sid, REG["POS"], 6)
        c = self.read(sid, REG["CURRENT"], 2)
        if d is None:
            return None
        pos = d[0] | d[1] << 8
        return (
            t2rad(pos),
            sm(d[2] | d[3] << 8, 15),
            sm(d[4] | d[5] << 8, 10),
            (sm(c[0] | c[1] << 8, 15) if c else 0),
        )

    def goal(self, sid, rad):
        t = rad2t(rad)
        self.s.write(
            pkt(sid, WRITE, [REG["GOAL_POS"], t & 0xFF, t >> 8])
        )  # don't wait for the reply: logging loop
        self.s.read(6 + 8)


def log(bus, sid, target_fn, T, path):
    t0 = time.perf_counter()
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "goal_rad", "pos_rad", "speed", "load", "current"])
        while (t := time.perf_counter() - t0) < T:
            g = target_fn(t)
            bus.goal(sid, g)
            st = bus.state(sid)
            if st:
                w.writerow(
                    [f"{t:.4f}", f"{g:.4f}", f"{st[0]:.4f}", st[1], st[2], st[3]]
                )
    print("wrote", path)


def selftest():
    assert pkt(1, PING) == bytes([0xFF, 0xFF, 0x01, 0x02, 0x01, 0xFB])
    assert pkt(1, READ, [0x38, 2]) == bytes(
        [0xFF, 0xFF, 0x01, 0x04, 0x02, 0x38, 0x02, 0xBE]
    )
    assert rad2t(0) == 2048 and abs(t2rad(rad2t(0.5)) - 0.5) < 0.002
    assert sm(0x8000 | 120, 15) == -120
    print("selftest passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("cmd", nargs="?")
    ap.add_argument("args", nargs="*", type=int)
    ap.add_argument("--amp", type=float, default=0.3)
    ap.add_argument("--reps", type=int, default=5)
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    bus = Bus(a.port)
    if a.cmd == "scan":
        print("found:", [i for i in range(1, 21) if bus.ping(i)])
    elif a.cmd == "setid":
        old, new = a.args
        bus.write(old, REG["LOCK"], [0])
        bus.write(old, REG["ID"], [new])
        bus.write(new, REG["LOCK"], [1])
        print("ping new id:", bus.ping(new))
    elif a.cmd == "delay0":
        (sid,) = a.args
        bus.write(sid, REG["LOCK"], [0])
        bus.write(sid, REG["RETURN_DELAY"], [0])
        bus.write(sid, REG["LOCK"], [1])
        print("return delay now", bus.read(sid, REG["RETURN_DELAY"], 1))
    elif a.cmd == "step":
        (sid,) = a.args
        bus.write(sid, REG["TORQUE"], [1])
        P = 1.0
        log(
            bus,
            sid,
            lambda t: a.amp if (t // P) % 2 else 0.0,
            P * 2 * a.reps,
            f"step_id{sid}.csv",
        )
    elif a.cmd == "chirp":
        (sid,) = a.args
        bus.write(sid, REG["TORQUE"], [1])
        T, f0, f1 = 20.0, 0.5, 8.0
        k = (f1 - f0) / T
        log(
            bus,
            sid,
            lambda t: a.amp * math.sin(2 * math.pi * (f0 * t + 0.5 * k * t * t)),
            T,
            f"chirp_id{sid}.csv",
        )
    else:
        ap.print_help()


if __name__ == "__main__":
    sys.exit(main())
