#!/usr/bin/env python3
"""Check BK7258/T5AI app image header fields before CRC expansion.

This checks the logical/raw app image, not the 32-byte-data + 2-byte-CRC
physical flash image.
"""

from __future__ import annotations

import argparse
import struct
from pathlib import Path

DEFAULT_BIN = Path(
    "/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_patched.bin"
)

SRAM_START = 0x28000000
SRAM_END = 0x280A0000
APP_START = 0x02010000
APP_END = 0x02400000
MAGIC_OFFSET = 0x100
MAGIC = b"BK7236\0\0"


def check_image(path: Path) -> int:
    data = path.read_bytes()

    if len(data) < MAGIC_OFFSET + len(MAGIC):
        raise ValueError(
            f"image too small: 0x{len(data):x}, need at least 0x{MAGIC_OFFSET + len(MAGIC):x}"
        )

    sp, reset = struct.unpack_from("<II", data, 0)
    magic = data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)]

    checks = {
        "SP in SRAM": SRAM_START <= sp <= SRAM_END,
        "Reset Thumb bit": bool(reset & 1),
        "Reset app range": APP_START <= (reset & ~1) < APP_END,
        "Magic BK7236\\0\\0": magic == MAGIC,
    }

    print(f"file:  {path}")
    print(f"size:  0x{len(data):x}")
    print(f"SP:    0x{sp:08X}")
    print(f"Reset: 0x{reset:08X}")
    print(f"Magic: {magic.hex(' ')}")
    print()
    print("checks:")
    for name, ok in checks.items():
        print(f"{name:<20} {ok}")

    return 0 if all(checks.values()) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "image",
        nargs="?",
        type=Path,
        default=DEFAULT_BIN,
        help=f"logical/raw app image to check, default: {DEFAULT_BIN}",
    )
    args = parser.parse_args()

    return check_image(args.image.expanduser().resolve())


if __name__ == "__main__":
    raise SystemExit(main())
