#!/usr/bin/env python3
"""CRC-expand a BK7258/T5AI logical app image for physical flash.

Input:  logical/raw app image linked at 0x02010000.
Output: physical app payload using Beken 32-byte data + 2-byte CRC format.

The output file is app-only. Burn it at physical flash offset 0x11000 so the CPU
sees it at logical XIP address 0x02010000.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

DEFAULT_IN = Path(
    "/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_patched.bin"
)
DEFAULT_OUT = Path(
    "/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_app_crc.bin"
)

CRC_PACKET = 32
MAGIC = b"BK7236\0\0"
MAGIC_LOGICAL_OFFSET = 0x100
APP_PHYSICAL_BURN_OFFSET = 0x11000


def crc16(data: bytes) -> int:
    crc = 0xFFFFFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x8005
            else:
                crc <<= 1
    return crc & 0xFFFF


def logical_to_physical_offset(logical_offset: int) -> int:
    return (logical_offset // CRC_PACKET) * (CRC_PACKET + 2) + (logical_offset % CRC_PACKET)


def crc_expand(data: bytes) -> bytes:
    out = bytearray()
    for off in range(0, len(data), CRC_PACKET):
        block = data[off:off + CRC_PACKET]
        if len(block) < CRC_PACKET:
            block += b"\xff" * (CRC_PACKET - len(block))
        out += block
        out += struct.pack(">H", crc16(block))
    return bytes(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--in", dest="input", type=Path, default=DEFAULT_IN)
    parser.add_argument("--out", dest="output", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()

    src = args.input.expanduser().resolve()
    dst = args.output.expanduser().resolve()

    data = src.read_bytes()
    magic = data[MAGIC_LOGICAL_OFFSET:MAGIC_LOGICAL_OFFSET + len(MAGIC)]
    if magic != MAGIC:
        raise ValueError(
            f"input magic at logical 0x{MAGIC_LOGICAL_OFFSET:x} is {magic.hex()}, expected {MAGIC.hex()}"
        )

    expanded = crc_expand(data)
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(expanded)

    magic_physical_offset = logical_to_physical_offset(MAGIC_LOGICAL_OFFSET)
    physical_magic = expanded[magic_physical_offset:magic_physical_offset + len(MAGIC)]
    if physical_magic != MAGIC:
        raise ValueError(
            f"physical magic verify failed at 0x{magic_physical_offset:x}: {physical_magic.hex()}"
        )

    print("BK7258 app CRC-expanded image generated:")
    print(f"  input:                  {src}")
    print(f"  output:                 {dst}")
    print(f"  logical_size:           0x{len(data):x}")
    print(f"  physical_size:          0x{len(expanded):x}")
    print(f"  app_burn_offset:        0x{APP_PHYSICAL_BURN_OFFSET:x}")
    print(f"  magic_logical_offset:   0x{MAGIC_LOGICAL_OFFSET:x}")
    print(f"  magic_physical_offset:  0x{magic_physical_offset:x}")
    print(f"  combined_magic_offset:  0x{APP_PHYSICAL_BURN_OFFSET + magic_physical_offset:x}")
    print(f"  magic:                  {physical_magic.hex()}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
