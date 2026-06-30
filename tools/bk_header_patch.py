#!/usr/bin/env python3
"""
BK7258/T5AI Zephyr app header 修复工具

分析结论（来自 docs/11-bootrom-analysis.md + 对 t5ai_bootloader.bin 逆向）：
  1. t5ai_bootloader 中的 BOOTLOADER code 用 PATCH_HEADER/diff2ya_header 格式
     校验 app。Zephyr 的二进制缺少此标准 header，bootloader 不跳转。
  2. Magic "BK7236\0" 必须为 8 字节（双 null 结尾），对齐到 0x100。
  3. SP 必须指向有效 SRAM 顶部（不能是 bootloader 正在用的区域）。

用法:
  python3 bk_header_patch.py <input.bin> <output.bin>

烧录:
  1. 烧 t5ai QIO bootloader（t5ai_bootloader.bin）到 flash 0x000
  2. 烧本工具输出的 Zephyr app 到 flash 0x10000
"""

import struct
import sys

MAGIC = b'\x42\x4b\x37\x32\x33\x36\x00\x00'  # "BK7236\0\0" (8 bytes)
MAGIC_OFFSET = 0x100

# UA 标准参考（来自 switch_demo_UA_1.0.0.bin）
# SP = 0x2809F700（640KB SRAM 顶部附近）
# Zephyr 配置 SRAM=128KB，但 bootloader 使用 SRAM 到 0x28030000+
# 安全 SP：0x2809FFFC（640KB SRAM 最顶部）
SP_TOP = 0x2809FFFC


def fix_sp(data: bytearray) -> bytearray:
    """修复向量表中的 SP 值（offset 0x000）。"""
    old_sp = struct.unpack_from('<I', data, 0)[0]
    struct.pack_into('<I', data, 0, SP_TOP)
    print(f'  SP: 0x{old_sp:08X} → 0x{SP_TOP:08X}')
    return data


def fix_magic(data: bytearray) -> bytearray:
    """在偏移 0x100 处写入 8 字节 magic（BK7236 + 双 null）。"""
    needed = MAGIC_OFFSET + len(MAGIC)
    if len(data) < needed:
        data.extend(b'\x00' * (needed - len(data)))
    old_magic = bytes(data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)])
    data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)] = MAGIC
    if old_magic != MAGIC:
        print(f'  Magic ({MAGIC_OFFSET:#x}): {old_magic.hex()} → {MAGIC.hex()}')
    else:
        print(f'  Magic ({MAGIC_OFFSET:#x}): 正确 ({MAGIC!r})')
    return data


def validate(data: bytearray) -> list:
    """检查 header 格式问题，返回警告列表。"""
    warnings = []
    sp = struct.unpack_from('<I', data, 0)[0]
    reset = struct.unpack_from('<I', data, 4)[0]

    if not (0x28000000 <= sp <= 0x280A0000):
        warnings.append(f'SP 0x{sp:08X} 不在 SRAM 范围（0x28000000-0x280A0000）')

    if reset & 1 == 0:
        warnings.append(f'Reset 0x{reset:08X} 不是 Thumb 地址（LSB 应为 1）')

    flash_offset = (reset & ~1) - 0x02000000
    if not (0 <= flash_offset < len(data)):
        warnings.append(f'Reset 0x{reset:08X} 超出本二进制范围（仅 {len(data)} 字节）')

    magic = data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)]
    if magic != MAGIC:
        warnings.append(f'Magic 错误：{magic.hex()} ≠ {MAGIC.hex()}')

    return warnings


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    in_path, out_path = sys.argv[1], sys.argv[2]

    with open(in_path, 'rb') as f:
        data = bytearray(f.read())

    print(f'[1/3] 读入 {in_path}: {len(data)} 字节')
    data = fix_sp(data)
    data = fix_magic(data)

    warnings = validate(data)
    if warnings:
        print(f'\n⚠️  {len(warnings)} 个警告:')
        for w in warnings:
            print(f'  - {w}')
    else:
        print('\n✓ Header 格式正确')

    with open(out_path, 'wb') as f:
        f.write(data)
    print(f'\n[2/3] 输出: {out_path} ({len(data)} 字节)')
    print(f'[3/3] 烧录:')
    print(f'  1. 烧 t5ai QIO bootloader 到 flash 0x000')
    print(f'  2. 烧此 Zephyr app 到 flash 0x10000')


if __name__ == '__main__':
    main()
