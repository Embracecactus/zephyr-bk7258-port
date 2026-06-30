#!/usr/bin/env python3
"""
Pack a Zephyr BK7258 image using Beken's official no-TFM BL2 image format.

This tool deliberately does not replace bk_image_patch.py. It stages the
Beken secureboot_no_tfm configuration, feeds Zephyr in as cpu0_app.bin, invokes
Beken's packer, and verifies the MCUBoot + 32-byte-data/2-byte-CRC layout.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path

FLASH_BASE = 0x02000000
HDR_SZ = 0x1000
CPU_VECTOR_ALIGN = 0x200
CRC_PACKET = 0x20
CRC_TOTAL = 0x22
SP_TOP = 0x2809FFFC
MCUBOOT_MAGIC = 0x96F3B83D

DEFAULT_BK_IDK = Path('/home/lijian/project/TuyaOpen/bk_idk')
DEFAULT_ZEPHYR_BIN = Path(
    '/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/'
    'samples/hello_world/build/zephyr/zephyr.bin'
)
DEFAULT_CONFIG_DIR = DEFAULT_BK_IDK / 'projects/security/secureboot_no_tfm/config/bk7236'
DEFAULT_BL2_BIN = DEFAULT_BK_IDK / 'middleware/boards/bk7236/bl2.bin'
DEFAULT_OUT_DIR = Path('/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/no_tfm')


@dataclass
class Partition:
    name: str
    type: str
    subtype: str
    offset: int
    size: int
    flags: str


@dataclass
class Layout:
    bl2_offset: int
    bl2_size: int
    partition_offset: int
    partition_size: int
    primary_cpu0_app_offset: int
    primary_cpu0_app_size: int
    primary_phy_partition_offset: int
    primary_vir_partition_offset: int
    primary_vir_code_offset: int
    primary_phy_code_offset: int
    bl2_vector_virtual_offset: int
    zephyr_link_address: int
    imgtool_header_size: int
    vector_align_pad: int
    primary_partition_header_pad: int


def ceil_align(value: int, align: int) -> int:
    return ((value + align - 1) // align) * align


def floor_align(value: int, align: int) -> int:
    return (value // align) * align


def virtual2phy(addr: int) -> int:
    return (addr % CRC_PACKET) + ((addr >> 5) * CRC_TOTAL)


def phy2virtual(addr: int) -> int:
    return (addr % CRC_TOTAL) + ((addr // CRC_TOTAL) * CRC_PACKET)


def crc_size(size: int) -> int:
    return ((size + CRC_PACKET - 1) >> 5) * CRC_TOTAL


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


def size_to_int(value: str) -> int:
    text = value.strip()
    number = ''.join(ch for ch in text if ch.isdigit())
    unit = ''.join(ch for ch in text if ch.isalpha()).lower()
    if not number:
        raise ValueError(f'invalid size: {value!r}')
    size = int(number)
    if unit in ('', 'b'):
        return size
    if unit == 'k':
        return size << 10
    if unit == 'm':
        return size << 20
    if unit == 'g':
        return size << 30
    raise ValueError(f'invalid size unit in {value!r}')


def parse_int(value: str) -> int:
    text = value.strip()
    if text.lower().startswith('0x'):
        return int(text, 16)
    return int(text, 10)


def read_partitions(path: Path) -> list[Partition]:
    partitions: list[Partition] = []
    next_offset = 0
    with path.open(newline='') as f:
        reader = csv.DictReader(f, skipinitialspace=True)
        for raw in reader:
            row = {k.strip(): (v or '').strip() for k, v in raw.items() if k is not None}
            if not row.get('Name') or row['Name'].startswith('#'):
                continue
            offset = parse_int(row['Offset']) if row.get('Offset') else next_offset
            size = size_to_int(row['Size'])
            part = Partition(
                name=row['Name'],
                type=row.get('Type', ''),
                subtype=row.get('SubType', ''),
                offset=offset,
                size=size,
                flags=row.get('Flags', ''),
            )
            partitions.append(part)
            next_offset = offset + size
    return partitions


def find_partition(partitions: list[Partition], name: str) -> Partition:
    for part in partitions:
        if part.name == name:
            return part
    raise KeyError(f'partition {name!r} not found')


def compute_layout(config_dir: Path) -> Layout:
    partitions = read_partitions(config_dir / 'partitions.csv')
    bl2 = find_partition(partitions, 'bl2')
    partition = find_partition(partitions, 'partition')
    primary = find_partition(partitions, 'primary_cpu0_app')

    phy_partition_offset = ceil_align(primary.offset, CRC_TOTAL)
    vir_partition_offset = phy2virtual(phy_partition_offset)
    vir_code_offset = ceil_align(vir_partition_offset + HDR_SZ, CPU_VECTOR_ALIGN)
    phy_code_offset = virtual2phy(vir_code_offset)

    bl2_vector_virtual_offset = ceil_align(
        phy2virtual(ceil_align(primary.offset + crc_size(HDR_SZ), CRC_TOTAL)),
        CPU_VECTOR_ALIGN,
    )
    if bl2_vector_virtual_offset != vir_code_offset:
        raise RuntimeError(
            'layout mismatch: partition.py and BL2 vector formula disagree: '
            f'0x{vir_code_offset:x} != 0x{bl2_vector_virtual_offset:x}'
        )

    return Layout(
        bl2_offset=bl2.offset,
        bl2_size=bl2.size,
        partition_offset=partition.offset,
        partition_size=partition.size,
        primary_cpu0_app_offset=primary.offset,
        primary_cpu0_app_size=primary.size,
        primary_phy_partition_offset=phy_partition_offset,
        primary_vir_partition_offset=vir_partition_offset,
        primary_vir_code_offset=vir_code_offset,
        primary_phy_code_offset=phy_code_offset,
        bl2_vector_virtual_offset=bl2_vector_virtual_offset,
        zephyr_link_address=FLASH_BASE + vir_code_offset,
        imgtool_header_size=HDR_SZ,
        vector_align_pad=vir_code_offset - vir_partition_offset - HDR_SZ,
        primary_partition_header_pad=phy_partition_offset - primary.offset,
    )


def format_layout(layout: Layout) -> str:
    fields = asdict(layout)
    width = max(len(k) for k in fields)
    lines = ['no-TFM BL2 layout:']
    for key, value in fields.items():
        lines.append(f'  {key:<{width}} = 0x{value:x}')
    return '\n'.join(lines)


def read_vector(path: Path) -> tuple[int, int]:
    data = path.read_bytes()
    if len(data) < 8:
        raise ValueError(f'{path} is too small to contain a vector table')
    return struct.unpack_from('<II', data, 0)


def patch_sp_and_copy(src: Path, dst: Path, layout: Layout, patch_sp: bool, allow_mismatch: bool) -> tuple[int, int]:
    data = bytearray(src.read_bytes())
    old_sp, reset = struct.unpack_from('<II', data, 0)
    if patch_sp:
        struct.pack_into('<I', data, 0, SP_TOP)
    sp, reset = struct.unpack_from('<II', data, 0)

    if not (0x28000000 <= sp <= 0x280A0000):
        raise ValueError(f'initial SP 0x{sp:08x} is outside expected BK7258 SRAM')

    image_start = layout.zephyr_link_address
    image_end = image_start + len(data)
    if not (image_start <= (reset & ~1) < image_end):
        msg = (
            f'Reset vector 0x{reset:08x} does not target the no-TFM Zephyr '
            f'range 0x{image_start:08x}..0x{image_end:08x}. '
            'Relink Zephyr first.'
        )
        if not allow_mismatch:
            raise ValueError(msg)
        print(f'WARNING: {msg}')

    dst.write_bytes(data)
    if patch_sp and old_sp != SP_TOP:
        print(f'  SP patched: 0x{old_sp:08X} -> 0x{SP_TOP:08X}')
    print(f'  Zephyr reset: 0x{reset:08X}')
    return sp, reset


def copy_inputs(args: argparse.Namespace, stage: Path, layout: Layout) -> None:
    for item in args.config_dir.iterdir():
        if item.is_file():
            shutil.copy2(item, stage / item.name)

    board_dir = args.bk_idk / 'middleware/boards/bk7236'
    shutil.copy2(board_dir / 'csv/ppc.csv', stage / 'ppc.csv')
    shutil.copy2(board_dir / 'csv/gpio_dev.csv', stage / 'gpio_dev.csv')
    shutil.copy2(board_dir / 'regs/ppro_ap.csv', stage / 'ppro_ap.csv')
    shutil.copy2(board_dir / 'regs/ppro_sec.csv', stage / 'ppro_sec.csv')
    shutil.copy2(board_dir / 'regs/ppro_default.csv', stage / 'ppro_default.csv')
    shutil.copy2(board_dir / 'key/root_ec256_pubkey.pem', stage / 'root_ec256_pubkey.pem')
    shutil.copy2(board_dir / 'key/root_ec256_privkey.pem', stage / 'root_ec256_privkey.pem')
    shutil.copy2(args.bl2_bin, stage / 'bl2.bin')

    patch_sp_and_copy(
        args.zephyr_bin,
        stage / 'cpu0_app.bin',
        layout,
        patch_sp=not args.no_sp_patch,
        allow_mismatch=args.allow_address_mismatch,
    )


def run_beken_packer(args: argparse.Namespace, stage: Path) -> None:
    beken_utils = args.bk_idk / 'tools/env_tools/beken_utils'
    debug = 'True' if args.debug else 'False'
    code = f'''
import logging
import sys
sys.path.insert(0, {str(beken_utils)!r})
if {debug}:
    logging.basicConfig(level=logging.DEBUG)
else:
    logging.basicConfig(level=logging.INFO)
from scripts.pack import pack_all
pack_all({str(stage)!r})
'''
    cmd = [sys.executable, '-c', code]
    print('  Running Beken pack_all() directly')
    subprocess.run(cmd, cwd=stage, check=True)


def decode_crc_stream(data: bytes) -> bytes:
    out = bytearray()
    for off in range(0, len(data), CRC_TOTAL):
        block = data[off:off + CRC_TOTAL]
        if not block:
            break
        if len(block) != CRC_TOTAL:
            raise ValueError(f'truncated CRC block at 0x{off:x}')
        payload = block[:CRC_PACKET]
        stored = struct.unpack('>H', block[CRC_PACKET:CRC_TOTAL])[0]
        expected = crc16(payload)
        if stored != expected:
            raise ValueError(
                f'CRC mismatch at block 0x{off:x}: stored 0x{stored:04x}, expected 0x{expected:04x}'
            )
        out += payload
    return bytes(out)


def verify_outputs(stage: Path, layout: Layout) -> dict[str, int | str]:
    signed_path = stage / 'primary_all_code_signed.bin'
    crc_path = stage / 'primary_all_code_crc.bin'
    all_app_path = stage / 'all-app.bin'
    cpu0_path = stage / 'cpu0_app.bin'

    signed = signed_path.read_bytes()
    magic, load_addr, hdr_size, prot_tlv_size, img_size, flags = struct.unpack_from('<IIHHII', signed, 0)
    if magic != MCUBOOT_MAGIC:
        raise ValueError(f'MCUBoot magic mismatch: 0x{magic:08x}')
    if hdr_size != HDR_SZ:
        raise ValueError(f'MCUBoot header size mismatch: 0x{hdr_size:x}')

    zephyr_sp, zephyr_reset = read_vector(cpu0_path)
    vector_off = HDR_SZ + layout.vector_align_pad
    packed_sp, packed_reset = struct.unpack_from('<II', signed, vector_off)
    if (packed_sp, packed_reset) != (zephyr_sp, zephyr_reset):
        raise ValueError('signed image vector table does not match staged Zephyr vector table')

    encoded_signed_len = crc_size(len(signed))
    decoded_crc = decode_crc_stream(crc_path.read_bytes()[:encoded_signed_len])
    if decoded_crc[:len(signed)] != signed:
        raise ValueError('primary_all_code_crc.bin does not decode back to signed image')

    all_app = all_app_path.read_bytes()
    primary_crc_start = layout.primary_cpu0_app_offset + layout.primary_partition_header_pad
    decoded_all_app_primary = decode_crc_stream(all_app[primary_crc_start:primary_crc_start + encoded_signed_len])
    if decoded_all_app_primary[:len(signed)] != signed:
        raise ValueError('all-app primary payload does not decode back to signed image')

    return {
        'mcuboot_magic': f'0x{magic:08x}',
        'mcuboot_load_addr': f'0x{load_addr:08x}',
        'mcuboot_hdr_size': hdr_size,
        'mcuboot_protected_tlv_size': prot_tlv_size,
        'mcuboot_img_size': img_size,
        'mcuboot_flags': f'0x{flags:08x}',
        'signed_vector_offset': f'0x{vector_off:x}',
        'zephyr_sp': f'0x{zephyr_sp:08x}',
        'zephyr_reset': f'0x{zephyr_reset:08x}',
        'all_app_primary_crc_start': f'0x{primary_crc_start:x}',
        'all_app_size': all_app_path.stat().st_size,
    }


def copy_outputs(stage: Path, out_dir: Path) -> None:
    names = [
        'primary_all_code.bin',
        'primary_all_code_signed.bin',
        'primary_all_code_crc.bin',
        'partition_raw.bin',
        'partition_crc.bin',
        'partition.bin',
        'all-app.bin',
        'ota_signed.bin',
        'ota.bin',
        'primary_manifest.bin',
        'cpu0_app.bin',
        'otp_efuse_config.json',
    ]
    for name in names:
        src = stage / name
        if src.exists():
            shutil.copy2(src, out_dir / name)


def write_layout(out_dir: Path, layout: Layout, verify: dict[str, int | str] | None, stage: Path | None) -> None:
    payload = asdict(layout)
    if verify is not None:
        payload['verification'] = verify
    if stage is not None:
        payload['stage_dir'] = str(stage)
    (out_dir / 'layout.json').write_text(json.dumps(payload, indent=2) + '\n')


def existing_path(value: str) -> Path:
    path = Path(value).expanduser().resolve()
    if not path.exists():
        raise argparse.ArgumentTypeError(f'path does not exist: {path}')
    return path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--zephyr-bin', type=existing_path, default=DEFAULT_ZEPHYR_BIN)
    parser.add_argument('--bk-idk', type=existing_path, default=DEFAULT_BK_IDK)
    parser.add_argument('--config-dir', type=existing_path, default=DEFAULT_CONFIG_DIR)
    parser.add_argument('--bl2-bin', type=existing_path, default=DEFAULT_BL2_BIN)
    parser.add_argument('--out-dir', type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument('--print-layout', action='store_true', help='print computed no-TFM layout and exit unless --pack is also set')
    parser.add_argument('--pack', action='store_true', help='stage inputs, run Beken packer, and verify outputs')
    parser.add_argument('--keep-stage', action='store_true', help='keep temporary staging directory for inspection')
    parser.add_argument('--no-sp-patch', action='store_true', help='do not patch Zephyr initial SP in staged cpu0_app.bin')
    parser.add_argument('--allow-address-mismatch', action='store_true', help='warn instead of failing if Zephyr reset vector is not linked to the computed address')
    parser.add_argument('--debug', action='store_true', help='pass --debug to Beken packer')
    args = parser.parse_args()
    if not args.print_layout and not args.pack:
        args.print_layout = True
    args.out_dir = args.out_dir.expanduser().resolve()
    return args


def main() -> None:
    args = parse_args()
    layout = compute_layout(args.config_dir)

    if args.print_layout:
        print(format_layout(layout))
        if not args.pack:
            write_layout(args.out_dir, layout, verify=None, stage=None) if args.out_dir.exists() else None
            return

    args.out_dir.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix='stage-', dir=args.out_dir))
    try:
        print(format_layout(layout))
        print(f'\n[1/4] Stage inputs: {stage}')
        copy_inputs(args, stage, layout)

        print('\n[2/4] Run Beken no-TFM packer')
        run_beken_packer(args, stage)

        print('\n[3/4] Verify packed image')
        verification = verify_outputs(stage, layout)
        for key, value in verification.items():
            print(f'  {key}: {value}')

        print('\n[4/4] Copy outputs')
        copy_outputs(stage, args.out_dir)
        write_layout(args.out_dir, layout, verification, stage if args.keep_stage else None)
        print(f'  Output: {args.out_dir}')
        print(f'  Flash candidate: {args.out_dir / "all-app.bin"}')
    finally:
        if args.keep_stage:
            print(f'  Kept stage: {stage}')
        else:
            shutil.rmtree(stage, ignore_errors=True)


if __name__ == '__main__':
    main()
