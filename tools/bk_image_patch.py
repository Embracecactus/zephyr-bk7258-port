#!/usr/bin/env python3
"""
BK7258/T5AI Zephyr app 打包工具

方案：涂鸦 bootloader + Zephyr app
  - Zephyr 链接到 0x02010000（app 地址）
  - 烧到 flash 0x10000（bootloader 跳转目标）
  - magic 写到 CPU 地址 0x100（bin offset 0x100）
  - 不需要 CRC 块化（app 不需要，只有 bootloader 需要）

来源: 涂鸦 UA bin 格式分析
  UA bin offset 0x100 处有 magic "BK7236\0"，无 CRC 块化

用法:
  python3 bk_image_patch.py <input.bin> <output.bin>
"""
import sys

MAGIC = b'\x42\x4b\x37\x32\x33\x36\x00'   # "BK7236\0"
MAGIC_OFFSET = 0x100                        # bin offset = CPU 地址偏移


def add_magic(data: bytearray) -> bytearray:
    """在偏移 0x100 处写入 magic。"""
    if len(data) < MAGIC_OFFSET + len(MAGIC):
        data.extend(b'\x00' * (MAGIC_OFFSET + len(MAGIC) - len(data)))
    data[MAGIC_OFFSET:MAGIC_OFFSET + len(MAGIC)] = MAGIC
    return data


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)

    in_path, out_path = sys.argv[1], sys.argv[2]
    with open(in_path, 'rb') as f:
        data = bytearray(f.read())

    print(f'[1/2] 读入 {in_path}: {len(data)} 字节')

    data = add_magic(data)
    print(f'[2/2] 写入 magic {MAGIC!r} 到偏移 0x{MAGIC_OFFSET:X}')

    with open(out_path, 'wb') as f:
        f.write(data)
    print(f'\n输出: {out_path} ({len(data)} 字节)')
    print('烧录:')
    print('  1. 先烧涂鸦 QIO bin 到 0x0（提供 bootloader）')
    print('  2. 再烧此 Zephyr app 到 0x10000')


if __name__ == '__main__':
    main()
