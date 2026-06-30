#!/usr/bin/env python3
"""
BK7258/T5AI Zephyr app 打包工具

修复 boot ROM 拒绝跳转 Zephyr 的两个根因（2026-06-29 逆向分析结论）：

  1. Magic 字节不对
     UA 标准要求 `"BK7236\0\0"`（8 字节，双 null 结尾）。
     旧版只写 7 字节，导致第 8 字节残留为向量表数据（0x02），
     bootloader 解析 magic_ver 字段时可能因 version 不为 0 而校验失败。

  2. SP 指向 bootloader 用过的内存
     旧 SP=0x28001DD8（SRAM0 开头仅 7KB），
     bootloader 自身代码已用到 0x28030000+。
     SP 应设在 640KB SRAM 顶部 (0x2809FFFC)。

  bootloader（t5ai_bootloader.bin）中校验 app header 的代码：
    - PATCH_HEADER (magic_ver + bin_type + src_crc32)
    - app_start_addr 读取
    - CRC32 校验

来源: 对 bootrom.bin + t5ai_bootloader.bin 的 Ghidra 反汇编 + UA/QIO 对比分析。
参见: docs/11-bootrom-analysis.md, docs/10-t5ai-secure-debug-log.md

用法:
  python3 bk_image_patch.py <input.bin> <output.bin>
"""

import struct
import sys

MAGIC = b'\x42\x4b\x37\x32\x33\x36\x00\x00'   # "BK7236\0\0" (8 bytes)
MAGIC_OFFSET = 0x100
SP_TOP = 0x2809FFFC                              # 640KB SRAM 顶部


def fix_header(data: bytearray) -> bytearray:
    # 1. 修复 SP
    old_sp = struct.unpack_from('<I', data, 0)[0]
    struct.pack_into('<I', data, 0, SP_TOP)
    if old_sp != SP_TOP:
        print(f'  SP: 0x{old_sp:08X} → 0x{SP_TOP:08X}')

    # 2. 写入 8 字节 magic
    needed = MAGIC_OFFSET + len(MAGIC)
    if len(data) < needed:
        data.extend(b'\x00' * (needed - len(data)))
    old_magic = bytes(data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)])
    data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)] = MAGIC
    if old_magic != MAGIC:
        print(f'  Magic ({MAGIC_OFFSET:#x}): {old_magic.hex()} → {MAGIC.hex()}')

    # 3. 检查 Reset_Handler 是否在合法范围
    reset = struct.unpack_from('<I', data, 4)[0]
    file_off = (reset & ~1) - 0x02010000
    if 0 <= file_off < len(data):
        print(f'  Reset: 0x{reset:08X} (file+0x{file_off:x}) ✓')
    else:
        warn = f'⚠ Reset 0x{reset:08X} 超出 app 范围 (0x02010000-0x0201{len(data):x})'
        print(f'  {warn}')

    return data


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    in_path, out_path = sys.argv[1], sys.argv[2]

    with open(in_path, 'rb') as f:
        data = bytearray(f.read())

    print(f'[1/2] 读入 {in_path}: {len(data)} 字节')
    data = fix_header(data)

    with open(out_path, 'wb') as f:
        f.write(data)
    print(f'\n[2/2] 输出: {out_path} ({len(data)} 字节)')
    print()
    print('烧录步骤:')
    print('  1. 擦除 flash 0x000-0x1FFFF (128KB)')
    print('  2. 烧 t5ai QIO bootloader 到 flash 0x000:')
    print('     tos.py flash -a 0x0 -f tools/t5ai_bootloader.bin')
    print('  3. 烧 Zephyr app 到 flash 0x10000:')
    print('     tos.py flash -a 0x10000 -f tools/zephyr_bk7258_patched.bin')


if __name__ == '__main__':
    main()
