#!/usr/bin/env python3
"""
BK7258 镜像打包工具（路线 A：烧到 0x0，复用裸 vector table）

只做 bk_idk 的 add_magic_code 逻辑：
  - 在偏移 0x100 处写入 7 字节 magic "BK7236\\0"

不做 CRC 块化：经对比 bk_idk prebuilt bootloader.bin
(components/bk_libs/bk7258/bootloader/normal_bootloader/bootloader.bin)，
明文 vector table + magic 就是最终烧录格式，ROM 不要求 CRC。
CRC 块化只用于 OTA/AES 镜像，不在路线 A 范围内。

来源: bk_idk/tools/env_tools/beken_utils/scripts/partition.py:477-482

用法:
  python3 bk_image_patch.py <input.bin> <output.bin>
"""
import sys

MAGIC = b'\x42\x4b\x37\x32\x33\x36\x00'   # "BK7236\0"
MAGIC_OFFSET = 0x110   # 涂鸦 T5AI: 0x110（非 bk_idk 的 0x100）


def add_magic(data: bytearray) -> bytearray:
    """在偏移 0x100 处写入 magic（覆盖该区域的 vector 表项）。"""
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
    print(f'      偏移 0x100 原内容: {data[MAGIC_OFFSET:MAGIC_OFFSET+8].hex()}')

    data = add_magic(data)
    print(f'[2/2] 写入 magic {MAGIC!r} 到偏移 0x100')

    with open(out_path, 'wb') as f:
        f.write(data)
    print(f'\n输出: {out_path} ({len(data)} 字节)')
    print('烧录: BKFIL 烧到 0x0')


if __name__ == '__main__':
    main()
