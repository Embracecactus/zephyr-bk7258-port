#!/usr/bin/env python3
"""Build a Tuya-normal-bootloader image with a Zephyr app at physical 0x11000.

The working Tuya QIO image uses Beken's 32-byte-data + 2-byte-CRC physical
flash format. Its app's virtual offset is 0x10000, which becomes physical
0x11000 after CRC expansion. This tool keeps the known-good Tuya bootloader
prefix and replaces the app payload with a patched, CRC-expanded Zephyr image.
"""

from __future__ import annotations

import argparse
import json
import struct
from dataclasses import asdict, dataclass
from pathlib import Path

MAGIC = b'BK7236\0\0'
MAGIC_OFFSET = 0x100
SP_TOP = 0x2809FFFC
FLASH_BASE = 0x02000000
APP_VIRTUAL_OFFSET = 0x10000
APP_LINK_ADDRESS = FLASH_BASE + APP_VIRTUAL_OFFSET
APP_PHYSICAL_OFFSET = (APP_VIRTUAL_OFFSET // 32) * 34
CRC_PACKET = 32
CRC_TOTAL = 34

DEFAULT_QIO = Path('/home/lijian/project/TuyaOpen/T5-ai-project/.build/bin/T5-ai-project_QIO_1.0.0.bin')
DEFAULT_ZEPHYR_BIN = Path('/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/build/zephyr/zephyr.bin')
DEFAULT_OUT = Path('/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/tuya_xip/zephyr_tuya_xip.bin')


@dataclass
class ImageInfo:
    input_zephyr_size: int
    encoded_app_size: int
    output_size: int
    app_link_address: int
    app_physical_offset: int
    sp: int
    reset: int
    magic_physical_offset: int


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


def crc_expand(data: bytes) -> bytes:
    out = bytearray()
    for off in range(0, len(data), CRC_PACKET):
        block = data[off:off + CRC_PACKET]
        if len(block) < CRC_PACKET:
            block += b'\xff' * (CRC_PACKET - len(block))
        out += block
        out += struct.pack('>H', crc16(block))
    return bytes(out)


def physical_offset_for_virtual(app_virtual_relative_offset: int) -> int:
    return APP_PHYSICAL_OFFSET + (app_virtual_relative_offset // CRC_PACKET) * CRC_TOTAL + (app_virtual_relative_offset % CRC_PACKET)


def patch_zephyr(data: bytearray, patch_sp: bool) -> tuple[int, int]:
    if len(data) < MAGIC_OFFSET + len(MAGIC):
        data.extend(b'\xff' * (MAGIC_OFFSET + len(MAGIC) - len(data)))

    old_sp, reset = struct.unpack_from('<II', data, 0)
    if patch_sp:
        struct.pack_into('<I', data, 0, SP_TOP)
    data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)] = MAGIC

    sp, reset = struct.unpack_from('<II', data, 0)
    if not (0x28000000 <= sp <= 0x280A0000):
        raise ValueError(f'initial SP 0x{sp:08x} outside expected SRAM')
    if not (APP_LINK_ADDRESS <= (reset & ~1) < APP_LINK_ADDRESS + len(data)):
        raise ValueError(
            f'Reset 0x{reset:08x} does not target 0x{APP_LINK_ADDRESS:08x}..'
            f'0x{APP_LINK_ADDRESS + len(data):08x}; rebuild Zephyr for 0x{APP_LINK_ADDRESS:08x}'
        )
    if patch_sp and old_sp != SP_TOP:
        print(f'  SP patched: 0x{old_sp:08X} -> 0x{SP_TOP:08X}')
    return sp, reset


def build_image(args: argparse.Namespace) -> ImageInfo:
    qio = args.qio.read_bytes()
    if len(qio) < APP_PHYSICAL_OFFSET:
        raise ValueError(f'QIO image is smaller than app physical offset 0x{APP_PHYSICAL_OFFSET:x}')

    zephyr = bytearray(args.zephyr_bin.read_bytes())
    sp, reset = patch_zephyr(zephyr, patch_sp=not args.no_sp_patch)
    encoded_app = crc_expand(zephyr)

    image = bytearray(qio[:APP_PHYSICAL_OFFSET])
    image += encoded_app
    if args.pad_to_4k:
        pad_len = (-len(image)) % 0x1000
        image += b'\xff' * pad_len

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(image)

    info = ImageInfo(
        input_zephyr_size=len(zephyr),
        encoded_app_size=len(encoded_app),
        output_size=len(image),
        app_link_address=APP_LINK_ADDRESS,
        app_physical_offset=APP_PHYSICAL_OFFSET,
        sp=sp,
        reset=reset,
        magic_physical_offset=physical_offset_for_virtual(MAGIC_OFFSET),
    )
    (args.out.parent / 'zephyr_tuya_xip.json').write_text(json.dumps(asdict(info), indent=2) + '\n')

    # Verify physical magic location after CRC expansion.
    written = args.out.read_bytes()
    magic_phys = written[info.magic_physical_offset:info.magic_physical_offset + len(MAGIC)]
    if magic_phys != MAGIC:
        raise ValueError(f'physical magic verify failed at 0x{info.magic_physical_offset:x}: {magic_phys.hex()}')

    return info


def existing_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.exists():
        raise argparse.ArgumentTypeError(f'path does not exist: {path}')
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--qio', type=existing_path, default=DEFAULT_QIO, help='known-good Tuya QIO image used as bootloader prefix source')
    parser.add_argument('--zephyr-bin', type=existing_path, default=DEFAULT_ZEPHYR_BIN)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--no-sp-patch', action='store_true')
    parser.add_argument('--pad-to-4k', action='store_true', default=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.out = args.out.expanduser().resolve()
    info = build_image(args)
    print('Tuya XIP Zephyr image generated:')
    for key, value in asdict(info).items():
        if isinstance(value, int):
            print(f'  {key}: 0x{value:x}')
        else:
            print(f'  {key}: {value}')
    print(f'  output: {args.out}')


if __name__ == '__main__':
    main()
