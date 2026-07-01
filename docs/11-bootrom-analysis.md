# BK7258/T5AI BootROM 与 BK7236 启动格式分析

## 0. 命名澄清

TuyaOpen 文档 `TuyaOpen/src/micropython/doc/TuyaOpen_T5AI编译系统说明.md` 写明：**T5AI 是基于 BK7258 芯片的 AI 开发板**，平台构建路径也使用 `platform/T5AI/t5_os/build/bk7258`。

本文档早期使用 `BK7236 BootROM` 这个说法，是因为参考文件路径、magic 字符串和启动镜像格式都出现了 `BK7236` 标识。结合后续实测，更准确的表述应是：

```text
硬件/平台：T5AI / BK7258
启动格式兼容标识：BK7236
```

当前不能简单说“T5AI 就是 BK7236”。更稳妥的工程判断是：**BK7258/T5AI 的启动链路实测兼容或复用了 BK7236 命名的 boot image 格式**，包括：

```text
bootloader magic: BK7236\x10\x00
app magic:        BK7236\0\0
```

后续 Zephyr 适配命名建议：

- board/SoC 方向优先写 `bk7258` / `t5ai`
- boot image、magic、打包工具里保留已验证的 `BK7236` 字符串
- 文档中避免把 `BK7236` 和 `BK7258` 直接等同

## 概述

本文档记录对 Beken 启动 ROM/启动格式的 Ghidra 头模式自动分析结果。原始参考路径和 magic 使用 `BK7236` 命名，但当前硬件平台按 TuyaOpen 文档应视为 BK7258/T5AI。BootROM 是芯片上电后最先执行的代码，负责初始化硬件、验证并加载主固件。

## 分析环境

| 项目 | 值 |
|------|-----|
| 二进制文件 | `bk_idk/projects/security/secureboot_tfm_test/config/bk7236/bootrom.bin` |
| 文件大小 | 73,544 字节 |
| 正确基地址 | **`0x28000000`**（注意：非 `0x28020000`） |
| 处理器 | ARM Cortex-M33 (ARMv8-M, Thumb-2) |
| 分析工具 | Ghidra 12.1.2 + PyGhidra 3.1.0 |
| 脚本 | `find_boot_header.py` |

### 基地址说明

BootROM 实际挂载在 SOC 地址空间 `0x28000000` 处。若使用 `-baseAddr 0x28020000` 加载，所有地址会偏移 `0x20000`，导致二进制内的指针无法正确解析。

## cTrL Boot Header 结构体

文件偏移 `0xD838`（物理地址 `0x2800D838`）处存在一个 boot manifest 结构体，以魔数 `"cTrL"` 标识。

### 结构体布局

| 偏移 | 大小 | 值 | 含义 |
|------|------|-----|------|
| +0x00 | 4 | `0x4C725463`（`"cTrL"`） | **manifest magic** |
| +0x04 | 4 | `0x280191C4` | **boot_cfg 指针** → boot control 结构体（位于 flash 配置区） |
| +0x08 | 4 | `0x02003000` | 版本/标志（高8位=主版本2，次字节=次版本0） |
| +0x0C | 4 | `0x280517D3` | **format string 指针** → `"bc=%x bf=%d pma=%x rma=%x"`（位于主固件区域） |
| +0x10 | ~12 | 代码 | 读取 `*(0x28019198 + 4)` 并返回的小函数 |

### 结构体前的 Literal Pool（`0x2800D828`）

| 地址 | 值 | 指向 |
|------|-----|------|
| `0x2800D828` | `0x28019198` | boot ctrl 结构体（`0x19198 + 4` 处存 boot control 值） |
| `0x2800D82C` | `0x280517F3` | 字符串 `"hal_ctrl_partition_load_and_init"`（主固件中） |
| `0x2800D830` | `0x28050FF6` | 未知数据（主固件区域） |
| `0x2800D834` | `0x280517B7` | 未知数据（主固件区域） |

## Flash Read 函数（`FUN_2800D520`）

BootROM 中用于从 flash 读取数据的核心函数：

```c
int FUN_2800D520(int flash_offset, int buffer, uint size, int mode)
```

| 参数 | 含义 |
|------|------|
| `param_1` | **Flash 偏移地址**（如 `0x28019198` 等 boot cfg 地址） |
| `param_2` | 数据缓冲区指针 |
| `param_3` | 读取字节数（上限 `0x100`） |
| `param_4` | 模式：`0` = 非XIP读取，非 `0` = XIP读取 |

调用链：`FUN_2800D5F8` → `FUN_2800D520` → `FUN_2800B8FA`（非XIP）/ `FUN_2800B910`（XIP）

## Entry 地址结构体偏移

cTrL 结构体 +0x10 处的小函数：

```
0x2800D848: LDR R3, [PC, #8]   ; R3 = *(0x2800D850) = 0x28019198
0x2800D84A: LDR R3, [R3, #4]   ; R3 = *(R3 + 4)      ← entry 偏移 = +4
0x2800D84C: STR R3, [R0, #0]   ; *R0 = R3
0x2800D84E: MOVS R0, #0         ; return 0
0x2800D850: BX LR
0x2800D852: .word 0x28019198    ; literal pool → boot ctrl base
```

**Entry 偏移 = 4 字节**：从 `0x28019198` 基址 +4 处读取 boot control 值。

## 目标字符串位置

以下关键字符串**不在 bootrom.bin 中**，而是位于主固件区域（`0x2805XXXX`）。BootROM 通过 literal pool 中的指针间接引用它们。

| 字符串 | bootrom 内文件名偏移 | 主固件地址 |
|--------|---------------------|-----------|
| `"Start Primary Boot"` | `0xF22D` | `0x2805F22D` |
| `"Magic Number incorrect"` | `0xF44E` | `0x2805F44E` |
| `"Secure Boot is bypassed!"` | `0xF77E` | `0x2805F77E` |
| `"Extended Program Entry"` | `0xFA2E` | `0x2805FA2E` |
| `"HW bootmode jump to %x"` | `0x10ED9` | `0x28060ED9` |
| `"Load Group"` | `0x112DE` | `0x280612DE` |
| `"bc=%x bf=%d pma=%x rma=%x"` | `0x117D3` | `0x280617D3` |
| `"hal_ctrl_partition_load_and_init"` | `0x117F3` | `0x280617F3` |

## Boot 流程推断

基于字符串和函数调用关系，推测 boot 流程：

```
上电复位
  └→ FUN_28001BCC（bootrom 入口）
       └→ 初始化 OTP、Flash 控制器
            └→ FUN_2800D5F8
                 ├→ FUN_2800D520（从 0x28019198 读取 boot control 结构体）
                 └→ 验证 manifest（cTrL magic check）
                      ├→ "Magic Number incorrect" → fallback
                      ├→ "Secure Boot is bypassed!" → 跳过安全验证
                      ├→ "Extended Program Entry" → 加载扩展程序入口
                      ├→ "Load Group" → 加载固件组
                      └→ "Start Primary Boot" → 跳转主固件
```

## 追加发现: t5ai_bootloader（生产环境用）

**bootrom.bin 只用于 TFM secure boot 测试。生产固件使用 t5ai_bootloader.bin**。

两者是完全不同的启动方案：

| 项目 | bootrom.bin | t5ai_bootloader.bin |
|------|-----------|-------------------|
| 用途 | TFM 安全启动 | 涂鸦 T5AI 生产 |
| 偏移 0x100 | `"bootrom ver1.1"` | 分区表 (0x29800000) |
| 偏移 0x110 | 全零 | `"BK7236\0\x10"` (MASK ROM 校验) |
| 代码起始 | 0x120 | 0x150 |
| 跳转目标 | 主固件 0x2804XXXX | App 0x02010000 (flash XIP) |

### 后续实测：Tuya bootloader 可被替换

后续已经用自制最小 bootloader 验证：BootROM 并不强依赖 Tuya bootloader 本体，只要 flash 0x0 的 bootloader 区域满足格式要求即可启动。

已验证格式：

| 项 | 值 |
|---|---|
| bootloader logical base | `0x02000000` |
| vector table logical offset | `0x000` |
| bootloader magic logical offset | `0x100` |
| bootloader magic physical offset | `0x110` |
| bootloader magic | `BK7236\x10\x00` |
| logical bootloader size | `0x10000` |
| CRC-expanded physical size | `0x11000` |
| 输出验证 | UART1 循环打印自定义签名 |

详见 [12-custom-bootloader.md](12-custom-bootloader.md)。

### t5ai_bootloader app header 格式

bootloader 读取 app (flash 0x10000) 的 header 并校验:

```
偏移       | 字段
0x000-0x0FF | ARM 向量表 (SP=0x2809F700, Reset=0x0205XXXX)
0x100-0x107 | Magic "BK7236\0\0" (8 字节)
0x108-0x13F | 扩展中断向量 (IRQ 66-79)
0x140-0x1FF | 填充 / YA header 扩展字段
0x200+      | App 代码
```

关键约束:
- Magic 必须是 8 字节 `"BK7236\0\0"` (双 null)，不是旧版的 7 字节
- SP 必须指向 640KB SRAM 顶部 (0x2809FFFC)，不能与 bootloader 冲突
- bootloader 还会校验 PATCH_HEADER（magic_ver, bin_type, src_crc32）

### Zephyr 修复工具

```bash
python3 tools/bk_image_patch.py zephyr_app.bin zephyr_bk7258_patched.bin
```

工具位于 `tools/bk_image_patch.py`，自动修正 SP + magic。

## 复现方法

## 输出文件

| 文件 | 说明 |
|------|------|
| `/tmp/ghidra_proj/find_boot_header.py` | Ghidra 分析脚本 |
| `/tmp/ghidra_output.txt` | 原始输出（base 0x28020000） |
| `/tmp/ghidra_output_v4.txt` | 修正基址输出（base 0x28000000） |

## 关键地址汇总

| 项目 | 文件偏移 | 物理地址 |
|------|---------|---------|
| cTrL magic | `0xD838` | `0x2800D838` |
| Flash read 函数 | `0xD520` | `0x2800D520` |
| Boot cfg 结构体 | — | `0x280191C4`（flash 配置区） |
| Boot ctrl 值位置 | — | `0x28019198` + 4（flash 配置区） |
| Format 字符串 | — | `0x280517D3`（主固件区域） |
| 字符串表起始 | `0xF22D` | `0x2800F22D` |
| 字符串表结束 | `0x117F3` | `0x280117F3` |
