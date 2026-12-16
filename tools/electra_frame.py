#!/usr/bin/env python3
"""Decode, encode and check Electra / YKR 104-bit AC frames.

Three ways in:

  # 1. a hex frame, as printed by the electra_ac component ("Received: C3 78 ...")
  python electra_frame.py decode C3 78 00 00 A0 00 80 00 00 30 00 05 90

  # 2. a raw ESPHome dump ("Received Raw: 9105, -4597, 531, -1762, ...").
  #    Paste the whole log; continuation lines are joined automatically.
  python electra_frame.py raw esphome.log

  # 3. build a frame from fields (what the component would send)
  python electra_frame.py encode --mode heat --temp 22.5 --fan auto --power on --key temp_down

No dependencies beyond the Python 3 standard library.
"""
from __future__ import annotations

import argparse
import re
import sys

# ---- protocol constants (see docs/protocol.md) --------------------------------------------
HEADER_MARK, HEADER_SPACE = 9100, 4600
BIT_MARK, ONE_SPACE, ZERO_SPACE = 530, 1760, 650
LENGTH = 13
FIRST_BYTE = 0xC3

MODES = {0b000: "auto", 0b001: "cool", 0b010: "dry", 0b100: "heat", 0b110: "fan_only"}
FANS = {0b001: "high", 0b010: "medium", 0b011: "low", 0b101: "auto"}
KEYS = {0x00: "temp_up", 0x01: "temp_down", 0x04: "fan", 0x05: "power", 0x06: "mode"}
POWER_ON, HEAT_FLAG, HALF_DEGREE = 0x20, 0x10, 0x80


def checksum(frame: list[int]) -> int:
    return sum(frame[:LENGTH - 1]) & 0xFF


def decode(frame: list[int]) -> dict:
    if len(frame) != LENGTH:
        raise ValueError(f"expected {LENGTH} bytes, got {len(frame)}")
    temp = (frame[1] >> 3) + 8 + (0.5 if frame[3] & HALF_DEGREE else 0.0)
    return {
        "valid": frame[0] == FIRST_BYTE and checksum(frame) == frame[12],
        "power": "on" if frame[9] & POWER_ON else "off",
        "mode": MODES.get(frame[6] >> 5, f"?{frame[6] >> 5:03b}"),
        "temp": temp,
        "fan": FANS.get(frame[4] >> 5, f"?{frame[4] >> 5:03b}"),
        "heat_flag": bool(frame[9] & HEAT_FLAG),
        "swing_bits": frame[1] & 0b111,
        "key": KEYS.get(frame[11], f"0x{frame[11]:02X}"),
        "checksum": f"0x{frame[12]:02X} (calc 0x{checksum(frame):02X})",
    }


def encode(mode: str, temp: float, fan: str, power: bool, key: str) -> list[int]:
    inv = lambda d, v: next(k for k, x in d.items() if x == v)  # noqa: E731
    f = [0] * LENGTH
    f[0] = FIRST_BYTE
    halves = round(min(max(temp, 16.0), 30.0) * 2)
    f[1] = ((halves // 2) - 8) << 3
    if halves & 1:
        f[3] |= HALF_DEGREE
    f[4] = inv(FANS, fan) << 5
    f[6] = inv(MODES, mode) << 5
    if power:
        f[9] = POWER_ON | (HEAT_FLAG if mode == "heat" else 0)
    f[11] = inv(KEYS, key)
    f[12] = checksum(f)
    return f


def from_raw(timings: list[int], tol: float = 0.25) -> list[int]:
    """Turn ESPHome raw timings (+mark / -space, microseconds) into the 13 frame bytes."""
    near = lambda v, ref: abs(abs(v) - ref) <= ref * tol  # noqa: E731
    t = [x for x in timings if x != 0]
    i = next((k for k in range(len(t) - 1)
              if t[k] > 0 and near(t[k], HEADER_MARK) and near(t[k + 1], HEADER_SPACE)), None)
    if i is None:
        raise ValueError("no 9.1 ms / 4.6 ms header found")
    i += 2
    out = []
    for _ in range(LENGTH):
        byte = 0
        for bit in range(8):
            mark, space = t[i], t[i + 1]
            if not near(mark, BIT_MARK):
                raise ValueError(f"item {i}: mark {mark} is not ~{BIT_MARK} us")
            if near(space, ONE_SPACE):
                byte |= 1 << bit  # LSB first
            elif not near(space, ZERO_SPACE):
                raise ValueError(f"item {i + 1}: space {space} is neither 0 nor 1")
            i += 2
        out.append(byte)
    return out


def hexs(frame: list[int]) -> str:
    return " ".join(f"{b:02X}" for b in frame)


def show(frame: list[int]) -> None:
    print(hexs(frame))
    for k, v in decode(frame).items():
        print(f"  {k:10} {v}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decode", help="decode 13 hex bytes")
    d.add_argument("bytes", nargs="+")
    r = sub.add_parser("raw", help="decode every raw dump found in an ESPHome log (file or - for stdin)")
    r.add_argument("log")
    e = sub.add_parser("encode", help="build a frame")
    e.add_argument("--mode", choices=list(MODES.values()), default="heat")
    e.add_argument("--temp", type=float, default=23.0)
    e.add_argument("--fan", choices=list(FANS.values()), default="auto")
    e.add_argument("--power", choices=["on", "off"], default="on")
    e.add_argument("--key", choices=list(KEYS.values()), default="power")
    e.add_argument("--timings", action="store_true", help="also print raw timings for remote_transmitter.transmit_raw")
    a = ap.parse_args()

    if a.cmd == "decode":
        show([int(x, 16) for x in " ".join(a.bytes).replace(",", " ").split()])
    elif a.cmd == "raw":
        text = sys.stdin.read() if a.log == "-" else open(a.log, encoding="utf-8", errors="replace").read()
        # ESPHome splits long raw dumps over several log lines ("Received Raw: ..." followed by
        # lines that hold only numbers after the log prefix); glue the numbers back together.
        dumps, cur = [], None
        for line in text.splitlines():
            payload = line.rsplit("]:", 1)[-1]
            if "Received Raw:" in line:
                cur = payload.split("Received Raw:", 1)[1]
                dumps.append(cur)
            elif cur is not None and re.fullmatch(r"[-\d,\s]+", payload.strip() + " "):
                dumps[-1] += "," + payload
            else:
                cur = None
        if not dumps:
            print("no 'Received Raw:' lines found", file=sys.stderr)
            return 1
        for n, dump in enumerate(dumps, 1):
            nums = [int(x) for x in re.findall(r"-?\d+", dump)]
            try:
                print(f"#{n}: ", end="")
                show(from_raw(nums))
            except (ValueError, IndexError) as err:
                print(f"not an Electra frame ({err})")
    else:
        f = encode(a.mode, a.temp, a.fan, a.power == "on", a.key)
        show(f)
        if a.timings:
            raw = [HEADER_MARK, -HEADER_SPACE]
            for b in f:
                for bit in range(8):
                    raw += [BIT_MARK, -(ONE_SPACE if (b >> bit) & 1 else ZERO_SPACE)]
            raw += [BIT_MARK]
            print("\ncode:", raw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
