# BK7258/T5AI 自制 Bootloader 实战记录

## 0.1 命名澄清：T5AI、BK7258、BK7236

TuyaOpen 文档里明确写到：**T5AI 是基于 BK7258 芯片的 AI 开发板**，平台构建路径也使用 `t5_os/build/bk7258`。

本文档中仍会出现 `BK7236`，原因是当前实测启动格式、bootloader magic、Tuya/Beken 镜像头字段使用的是：

```text
BK7236\x10\x00    bootloader magic
BK7236\0\0        app magic
```

也就是说，当前适配对象应表述为：

```text
硬件/平台：T5AI / BK7258
启动格式兼容标识：BK7236
```

这不表示 T5AI 芯片就是 BK7236，而是说明 BK7258/T5AI 的启动链路实测接受 BK7236 命名的镜像格式标识。后续写 Zephyr board/SoC 名称时，应优先使用 `bk7258`，同时在 boot image/bootloader 相关代码里保留已验证的 `BK7236` magic。

## 0. 结论

本轮验证已经证明：**可以摒弃 flash 里的 Tuya bootloader，使用自制最小 bootloader 由 BootROM 直接启动。**

已确认成立的点：

- BootROM 接受我们生成的 bootloader 区域镜像
- bootloader 链接地址为 `0x02000000`
- flash 物理格式仍然是 Beken `32-byte data + 2-byte CRC`
- bootloader magic 使用 `BK7236\x10\x00`
- magic logical offset 为 `0x100`
- CRC-expanded 后 magic physical offset 为 `0x110`
- 自制 bootloader 可以在 thread mode 正常运行
- UART1 可以在自制 bootloader 中独立初始化并打印

当前产物：

```text
zephyr-bk7258-port/bootloader/bk7236_min_bl.S
zephyr-bk7258-port/bootloader/bk7236_min_bl.ld
zephyr-bk7258-port/tools/bk7236_pack_min_bootloader.py
zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl_crc.bin
```

烧录文件：

```text
/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl_crc.bin
```

烧录 offset：

```text
0x000000
```

验证现象：UART1 可正常循环打印自定义签名（如 `B1`/`B3`，取决于当前烧录版本）。

---

## 1. 为什么要自制 bootloader

之前的工作流是：

```text
BootROM -> Tuya bootloader -> app/probe @ 0x02010000
```

这能验证 app/probe 能运行，但有几个问题：

1. Zephyr 依赖 Tuya bootloader 预初始化状态
2. 不能完全掌控 clock、GPIO、PPC、debug、watchdog
3. 后续 Zephyr 移植会被 Tuya bootloader 行为影响判断
4. BKFIL 烧录会擦 bootloader 区域，单独维护 app 很麻烦

自制 bootloader 的第一目标不是完整替代生产 bootloader，而是先证明：

```text
BootROM -> our bootloader @ 0x02000000
```

这条链路能独立成立。

---

## 2. 镜像格式

### 2.1 logical vs physical

BK7258/T5AI 当前实测使用的 flash 镜像不是普通 raw binary。代码区使用 Beken CRC-expanded 格式，并且启动头 magic 沿用 `BK7236` 字符串：

```text
每 32 字节 logical data 后追加 2 字节 CRC16
```

也就是：

```text
logical:  [32 bytes data][32 bytes data][32 bytes data]...
physical: [32 bytes data][2 bytes crc][32 bytes data][2 bytes crc]...
```

换算公式：

```text
physical_offset = (logical_offset / 32) * 34 + (logical_offset % 32)
```

所以：

```text
logical 0x100 -> physical 0x110
logical 0x10000 -> physical 0x11000
```

### 2.2 bootloader slot

自制 bootloader logical 大小固定 padding 到：

```text
0x10000
```

CRC-expanded 后 physical 大小：

```text
0x11000
```

这和 Tuya bootloader 区域布局一致。

---

## 3. Bootloader header

### 3.1 vector table

自制 bootloader logical offset `0x000` 是 ARM vector table：

```asm
.org 0x000
.word 0x2809F700          /* initial MSP */
.word reset_handler + 1   /* Reset */
.word nmi_handler + 1     /* NMI */
.word default_handler + 1 /* HardFault */
```

当前使用的 SP：

```text
0x2809F700
```

这个值来自已验证可运行的 probe 现场。

### 3.2 bootloader magic

自制 bootloader 使用的 magic：

```text
BK7236\x10\x00
```

logical offset：

```text
0x100
```

physical offset：

```text
0x110
```

J-Link 验证：

```text
mem8 0x02000100,8
02000100 = 42 4B 37 32 33 36 10 00
```

这说明 BootROM 看到的是 decoded logical flash 视图。

---

## 4. CRC packer

工具：

```text
zephyr-bk7258-port/tools/bk7236_pack_min_bootloader.py
```

它做的事情：

1. 读取 raw bootloader bin
2. 校验 SP 是否在 SRAM 范围：`0x28000000..0x280A0000`
3. 校验 reset vector 是否是 Thumb 地址
4. 校验 reset 是否落在 `0x02000000..0x02000000 + raw_size`
5. 写入/覆盖 magic：`BK7236\x10\x00`
6. padding logical bootloader 到 `0x10000`
7. 按 32+2 格式 CRC-expand 到 `0x11000`
8. 校验 physical `0x110` 处 magic
9. 输出 metadata JSON

CRC 算法与现有 Tuya-XIP packer 保持一致：

```python
crc = 0xFFFFFFFF
for byte in data:
    crc ^= byte << 8
    for _ in range(8):
        if crc & 0x8000:
            crc = (crc << 1) ^ 0x8005
        else:
            crc <<= 1
return crc & 0xFFFF
```

CRC 以 big-endian 追加：

```python
struct.pack('>H', crc16(block))
```

---

## 5. 构建命令

```bash
mkdir -p /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader

/home/lijian/project/TuyaOpen/TuyaOpen/platform/tools/gcc-arm-none-eabi-10.3-2021.10/bin/arm-none-eabi-gcc \
  -mcpu=cortex-m33 \
  -mthumb \
  -nostdlib \
  -Wl,-T/home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.ld \
  -Wl,--build-id=none \
  -o /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.elf \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.S

/home/lijian/project/TuyaOpen/TuyaOpen/platform/tools/gcc-arm-none-eabi-10.3-2021.10/bin/arm-none-eabi-objcopy \
  -O binary \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.elf \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.bin

python3 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk7236_pack_min_bootloader.py \
  --in /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.bin \
  --out /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl_crc.bin
```

典型输出：

```text
input_size: 0x2e0
logical_size: 0x10000
physical_size: 0x11000
link_address: 0x02000000
sp: 0x2809f700
reset: 0x02000201
magic_logical_offset: 0x100
magic_physical_offset: 0x110
magic: 424b373233361000
```

---

## 6. UART1 bring-up 关键发现

### 6.1 UART 控制器

当前使用的 UART 控制器：

```text
UART1 base        = 0x45830000
UART1 global_ctrl = 0x45830008
UART1 config      = 0x45830010
UART1 fifo_status = 0x45830018
UART1 fifo_port   = 0x4583001C
```

工作配置：

```text
0x45830008 = 0x00000001
0x45830010 = 0x00003719
```

`0x00003719` 含义：

- TX enable
- 8-bit data
- `clk_div = 0x37`

### 6.2 UART1 clock gate

系统 clock enable 寄存器：

```text
0x44010030
```

UART1 clock bit：

```text
bit10 = 0x00000400
```

初始化：

```asm
ldr  r0, =0x44010030
ldr  r1, [r0]
movs r2, #0x400
orrs r1, r1, r2
str  r1, [r0]
```

### 6.3 GPIO0/1 是关键

最大的坑：一开始只看 GPIO10/11，以为 UART1 一定从 GPIO10/11 出。实际 `0x45830000` 这路 UART 在当前板子上需要 GPIO0/1 的 golden state。

已验证的 UART1 GPIO golden state：

```text
GPIO0 = 0x00000078
GPIO1 = 0x00150078
```

对应寄存器：

```text
GPIO0 cfg = 0x44000400
GPIO1 cfg = 0x44000404
GPIO0..7 peripheral mode = 0x440100C0
```

固化配置：

```asm
ldr  r0, =0x440100C0
movs r1, #0
str  r1, [r0]

ldr  r0, =0x44000400
ldr  r1, =0x00000078
str  r1, [r0]

ldr  r0, =0x44000404
ldr  r1, =0x00150078
str  r1, [r0]
```

### 6.4 GPIO10/11 仍保留为 boot UART 状态

Golden dump 中 GPIO10/11 的状态：

```text
GPIO10 = 0x0015007C
GPIO11 = 0x00000078
```

对应寄存器：

```text
GPIO10 cfg = 0x44000428
GPIO11 cfg = 0x4400042C
GPIO8..15 peripheral mode = 0x440100C4
```

虽然最终 `0x45830000` 打印依赖 GPIO0/1，但保留 GPIO10/11 golden state 有助于兼容 boot/download 相关状态。

---

## 7. Watchdog / NMI 关键发现

### 7.1 不能简单写 0

最初尝试：

```asm
str 0, [0x44000600]
str 0, [0x44800000]
```

这个方式不可靠。APB WDT 的 ctrl 实际不在 `0x44800000`，而在：

```text
0x44800010
```

### 7.2 正确 key sequence

AON WDT：

```text
0x44000600
```

APB WDT：

```text
global_ctrl = 0x44800008
ctrl        = 0x44800010
```

关闭/喂狗使用 key sequence：

```text
key1 = 0x5A
key2 = 0xA5
```

当前固化代码：

```asm
ldr  r0, =0x44000600
ldr  r1, =0x005A0000
str  r1, [r0]
ldr  r1, =0x00A50000
str  r1, [r0]

ldr  r0, =0x44800008
movs r1, #1
str  r1, [r0]
ldr  r0, =0x44800010
ldr  r1, =0x005A0000
str  r1, [r0]
ldr  r1, =0x00A50000
str  r1, [r0]
```

### 7.3 NMI 向量要单独处理

早期版本把所有向量都指向 `reset_handler`，导致进入 NMI 时看起来仍在主循环，误导判断。

现在 NMI 单独指向：

```asm
nmi_handler:
    b nmi_handler
```

这样如果再次出现 NMI，J-Link 里 PC 会停在 `nmi_handler`，不会误判成 UART loop。

---

## 8. Debug/SWD

自制 bootloader 会主动打开 SWD/debug：

```text
DEBUG_CONFIG0 = 0x440100E0
DEBUG_CONFIG1 = 0x440100E4
```

写入：

```asm
ldr  r0, =0x440100E0
movs r1, #1
mvns r1, r1          /* 0xFFFFFFFF */
str  r1, [r0]
str  r1, [r0, #4]
```

循环中也会重复写，避免被其他逻辑清掉。

---

## 9. Golden state 对比法

这次能定位问题，关键靠 golden state 对比。

方法：

1. 烧回已知可打印的 Tuya-prefix probe
2. halt
3. dump GPIO/UART/SYS 寄存器
4. 烧自制 bootloader
5. halt
6. 对比同一批寄存器

关键 golden dump：

```text
mem32 0x44000400,16
44000400 = 00000078 00150078 00010009 00010009
44000410 = 00010009 00010009 00010009 00010009
44000420 = 00010009 00010009 0015007C 00000078
44000430 = 00010009 00010009 00010009 00010009

mem32 0x45830000,8
45830000 = 55415254 00010001 00000001 00000000
45830010 = 00003719 00000000 001A0000 88888888
```

最终发现：

- `PC` 在 loop，说明 bootloader 正常执行
- `IPSR=0`，说明不在异常/NMI
- UART 寄存器正确但不出字，说明问题在 pinmux/pad
- GPIO0/1 必须是 golden state：`0x78` / `0x00150078`
- 之前写 `0x70` 少了 bit3，TX 没真正出脚

---

## 10. 当前最小 bootloader 行为

当前 `bk7236_min_bl.S` 行为：

```text
reset_handler
  -> cpsid i
  -> enable SWD/debug
  -> feed/disable WDT with key sequence
  -> configure GPIO0/1 UART state
  -> preserve GPIO10/11 boot UART state
  -> enable UART1 clock
  -> configure UART1 global/config
  -> loop print signature on UART1
```

运行状态示例：

```text
PC = 020002xx
R3 = 4583001C
IPSR = 000 (NoException)
SP = 2809F700
```

---

## 11. 与 Tuya bootloader 的关系

现阶段已经证明：

```text
BootROM -> custom bootloader
```

可行。

还没有完成：

```text
BootROM -> custom bootloader -> Zephyr/app @ 0x02010000
```

也就是说，目前只替代了 Tuya bootloader 的“启动并打印”能力，还没替代它的 app 加载/跳转能力。

---

## 12. 下一阶段实践：让自制 bootloader 跳转 app

> 本节是给新手看的实践说明。目标不是一次写完“完美 bootloader”，而是每一步都能用串口和 J-Link 验证。

### 12.1 目标

当前已经完成：

```text
BootROM -> custom bootloader -> UART1 打印
```

下一步要完成：

```text
BootROM -> custom bootloader -> app/probe @ 0x02010000
```

最小成功现象：

```text
bootloader 先打印 BL
随后 app/probe 打印 U1
```

也就是：先看到 bootloader 活着，再看到它成功跳到了 app。

---

### 12.2 先理解 4 个概念

#### 1. app base

app 的逻辑运行地址是：

```text
0x02010000
```

CPU 看到的是 decoded logical XIP 地址，不是 physical flash 文件偏移。

#### 2. MSP

MSP 是 Main Stack Pointer，主栈指针。

app vector table 第一个 word 就是 app 想使用的栈顶：

```text
*(uint32_t *)0x02010000 = app MSP
```

它必须落在 SRAM 范围内：

```text
0x28000000..0x280A0000
```

#### 3. Reset_Handler

app vector table 第二个 word 是 app 的入口函数：

```text
*(uint32_t *)0x02010004 = app reset
```

ARM Cortex-M/STAR-MC1 跑 Thumb 指令，所以函数地址最低位必须是 1：

```text
reset & 1 == 1
```

例如：

```text
0x02010201  合法，真实地址是 0x02010200，bit0 表示 Thumb
0x02010200  不合法，bit0 没置位
```

#### 4. VTOR

VTOR 是 Vector Table Offset Register。

地址：

```text
0xE000ED08
```

跳到 app 前要把 VTOR 改成 app 的 vector table：

```text
VTOR = 0x02010000
```

否则 app 里如果发生中断/异常，CPU 还会回头用 bootloader 的 vector table。

---

### 12.3 跳转前先做只读检查

不要一上来就跳。第一版先只检查 app header，并打印结果。

要检查的地址：

```text
0x02010000  app MSP
0x02010004  app Reset_Handler
0x02010100  app magic
```

app magic 应该是：

```text
BK7236\0\0
```

十六进制：

```text
42 4B 37 32 33 36 00 00
```

J-Link 手工检查命令：

```text
mem32 0x02010000,2
mem8  0x02010100,8
```

期望类似：

```text
02010000 = 2809F700 02010201
02010100 = 42 4B 37 32 33 36 00 00
```

判断：

| 项 | 正确条件 |
|---|---|
| MSP | `0x28000000 <= MSP <= 0x280A0000` |
| Reset | bit0 必须为 1 |
| Magic | 必须是 `BK7236\0\0` |

---

### 12.4 推荐阶段性串口标记

bootloader 里建议按阶段打印：

```text
BL    bootloader started
APP?  checking app header
OK    app header valid
BAD   app header invalid
JMP   jumping app
```

这样串口看到什么，就知道执行到哪一步：

| 串口输出 | 含义 |
|---|---|
| 只有 `BL` | bootloader 活着，但还没检查 app |
| `APP?` 后停住 | 可能读 app header 出错 |
| `BAD` | app header 不符合条件 |
| `JMP` 后无输出 | 已尝试跳 app，但 app 没跑起来 |
| `JMP` 后出现 `U1` | 跳 app 成功 |

---

### 12.5 文档版伪代码（分阶段）

先用伪代码理解，不要急着写汇编。当前只做实践 A，所以伪代码也先停在 `OK/BAD`。

#### 实践 A：只读检查，不跳转

```c
#define APP_BASE   0x02010000
#define APP_MAGIC  0x02010100

print("BL\r\n");
print("APP?\r\n");

uint32_t app_msp   = *(uint32_t *)(APP_BASE + 0x0);
uint32_t app_reset = *(uint32_t *)(APP_BASE + 0x4);
uint8_t *magic     = (uint8_t *)APP_MAGIC;

if (app_msp < 0x28000000 || app_msp > 0x280A0000) {
    print("BAD\r\n");
    while (1) {}
}

if ((app_reset & 1) == 0) {
    print("BAD\r\n");
    while (1) {}
}

if (magic[0] != 'B' || magic[1] != 'K' ||
    magic[2] != '7' || magic[3] != '2' ||
    magic[4] != '3' || magic[5] != '6' ||
    magic[6] != 0x00 || magic[7] != 0x00) {
    print("BAD\r\n");
    while (1) {}
}

print("OK\r\n");
while (1) {}
```

#### 实践 C：真正跳转时才追加

下面这些不是实践 A 的内容，只有 A/B 都验证通过后才加：

```c
#define SCB_VTOR   0xE000ED08

print("JMP\r\n");
*(uint32_t *)SCB_VTOR = APP_BASE;
set_MSP(app_msp);
branch_to(app_reset);
```

---

### 12.6 汇编里每一步对应什么

下面是“文档用”的汇编骨架，用来指导你手工改 `bk7236_min_bl.S`。实际实践时建议一小段一小段加，每加一段就烧录验证。

#### 读取 app MSP / Reset

```asm
ldr  r5, =0x02010000
ldr  r6, [r5]        /* r6 = app MSP */
ldr  r7, [r5, #4]    /* r7 = app Reset_Handler */
```

解释：

- `r5` 放 app base
- `[r5]` 读取 `0x02010000`
- `[r5, #4]` 读取 `0x02010004`

#### 检查 Reset bit0

```asm
movs r0, #1
ands r0, r7
beq  bad_app
```

解释：

- `ands` 会检查 `r7 & 1`
- 如果结果是 0，说明不是 Thumb 地址，跳到 `bad_app`

#### 设置 VTOR（实践 C 才做，实践 A 不做）

```asm
ldr  r0, =0xE000ED08
ldr  r1, =0x02010000
str  r1, [r0]
```

解释：

- `0xE000ED08` 是 CPU 内部寄存器 VTOR
- 写入 app base 后，异常向量切到 app

#### 设置 MSP（实践 C 才做，实践 A 不做）

```asm
msr  msp, r6
```

解释：

- 把 app 要求的栈顶写进 MSP
- 这一步之后 bootloader 自己原来的栈就不再使用

#### 跳转 app（实践 C 才做，实践 A 不做）

```asm
bx   r7
```

解释：

- `bx` 跳到 `r7` 指向的函数
- `r7` bit0 必须是 1，表示 Thumb state

---

### 12.7 强烈建议的实践顺序

#### 实践 A：只检查 app header，不跳转

目标：只证明一件事：**custom bootloader 能从 logical app base `0x02010000` 读到 app/probe 的 header，并能判断它是否像一个可启动镜像。**

本阶段只允许出现这两类串口结果。

成功：

```text
BL
APP?
OK
```

失败：

```text
BL
APP?
BAD
```

本阶段明确不要做：

```asm
ldr  r0, =0xE000ED08    /* 不准备 VTOR 地址 */
str  r1, [r0]           /* 不写 VTOR */
msr  msp, r6            /* 不切 app MSP */
bx   r7                 /* 不跳 app */
```

为什么要这么保守：

- 现在只想验证 flash/XIP 视图里 `0x02010000` 是否真的是 app。
- 如果一边检查一边跳转，失败时会分不清是 header 读错、MSP 错、VTOR 错，还是 app 自己崩了。
- 只打印 `OK/BAD` 后死循环，J-Link 还能 halt 住现场看寄存器。

##### A.1 手工改动位置

在当前最小 bootloader 里，保留已经验证过的初始化顺序：

```text
reset_handler
  -> cpsid i
  -> enable SWD/debug
  -> feed/disable WDT
  -> configure GPIO0/1 UART state
  -> enable UART1
  -> print "BL"
```

然后在 `BL` 之后新增 app header 检查：

```text
print "APP?"
read app MSP/reset/magic
if invalid: print "BAD" and loop
if valid:   print "OK"  and loop
```

注意：`OK` 后也要 loop，不要继续往下跳 app。

##### A.2 需要读取的 app header 字段

```text
APP_BASE  = 0x02010000
APP_MAGIC = 0x02010100
```

读取：

```asm
ldr  r5, =0x02010000
ldr  r6, [r5]        /* r6 = app MSP */
ldr  r7, [r5, #4]    /* r7 = app Reset_Handler */
```

此时建议固定保留：

```text
r6 = app MSP
r7 = app Reset_Handler
```

这样 `OK` 或 `BAD` 后 halt，可以直接用 `regs` 看这两个值。

##### A.3 检查 1：MSP 是否落在 SRAM

合法范围：

```text
0x28000000 <= app MSP <= 0x280A0000
```

汇编判断思路：

```asm
ldr  r0, =0x28000000
cmp  r6, r0
blo  bad_app

ldr  r0, =0x280A0000
cmp  r6, r0
bhi  bad_app
```

为什么要查 MSP：

- vector table 第一个 word 是 app 想使用的栈顶。
- 如果它不是 SRAM 地址，后面真跳转时一进 app 就很可能 HardFault。
- 实践 A 先拦住这种明显错误，避免下一步误判。

##### A.4 检查 2：Reset_Handler 是否是 Thumb 地址

合法条件：

```text
(app Reset_Handler & 1) == 1
```

汇编判断思路：

```asm
movs r0, #1
ands r0, r7
beq  bad_app
```

为什么要查 bit0：

- Cortex-M/STAR-MC1 只执行 Thumb 指令。
- 函数入口地址最低位 `1` 不是地址本身的一部分，而是告诉 CPU 用 Thumb state。
- 如果 bit0 是 `0`，后续 `bx r7` 必然不可靠。

##### A.5 检查 3：app magic 是否是 `BK7236\0\0`

magic 地址：

```text
0x02010100
```

期望 8 字节：

```text
42 4B 37 32 33 36 00 00
```

用 32-bit 小端 word 看，等价于：

```text
word0 = 0x32374B42
word1 = 0x00003633
```

汇编判断思路：

```asm
ldr  r4, =0x02010100
ldr  r0, [r4]
ldr  r1, =0x32374B42
cmp  r0, r1
bne  bad_app

ldr  r0, [r4, #4]
ldr  r1, =0x00003633
cmp  r0, r1
bne  bad_app
```

为什么用两个 word 检查：

- 汇编里逐字节比对也可以，但两个 32-bit word 更短。
- BK7236 是小端 CPU，所以内存字节 `42 4B 37 32` 读成 word 后显示为 `0x32374B42`。
- 第二个 word 对应字节 `33 36 00 00`，所以是 `0x00003633`。

##### A.6 成功/失败路径

成功路径只打印 `OK`，然后停在死循环：

```text
valid_app:
  print "OK"
  loop forever
```

失败路径只打印 `BAD`，然后停在死循环：

```text
bad_app:
  print "BAD"
  loop forever
```

这两个 loop 的目的不是“卡住”，而是保留现场给 J-Link 看。

##### A.7 烧录前先用 J-Link 预检查 app 是否存在

如果当前 flash 里没有 app/probe，实践 A 必然 `BAD`。

先手工看 decoded logical 地址：

```text
mem32 0x02010000,2
mem8  0x02010100,8
```

期望类似：

```text
02010000 = 2809F700 02010201
02010100 = 42 4B 37 32 33 36 00 00
```

如果 `0x02010000` 全是 `FFFFFFFF` 或 `00000000`，说明 app 没在这个 logical 位置，先不要改 bootloader 跳转逻辑。

##### A.8 实践 A 验证标准

烧录后看 UART1。

通过：

```text
BL
APP?
OK
```

说明：

- bootloader 已启动。
- UART1 仍然正常。
- CPU 能从 `0x02010000` 读取 app vector table。
- MSP/reset/magic 三项基本检查通过。

失败但符合预期：

```text
BL
APP?
BAD
```

说明：

- bootloader 没崩。
- app header 至少有一项不符合条件。
- 下一步不要加 VTOR/MSP/BX，先用 J-Link 查 header。

##### A.9 失败后怎么看

| 现象 | 优先判断 | 怎么看 |
|---|---|---|
| 没有任何串口输出 | bootloader 本身没起来或 UART1 初始化被改坏 | 回退到只打印 `BL` 的版本 |
| 只有 `BL` | 可能卡在 `APP?` 前，或新增打印调用位置不对 | halt 后看 `PC` 是否还在 bootloader |
| 有 `BL`/`APP?`，没有 `OK/BAD` | 可能读 header 后跳到了异常，或分支标签写错 | halt 后看 `IPSR`、`PC`，确认是否进 `nmi_handler/default_handler` |
| `BAD` | app header 不合法或 app 没烧进去 | `mem32 0x02010000,2` + `mem8 0x02010100,8` |
| `OK` 后还继续打印别的 | 说明没有在 `OK` 后 loop，可能误进入旧逻辑 | 先加死循环，下一阶段再处理跳转 |

`BAD` 时按顺序确认：

1. `MSP` 是否在 `0x28000000..0x280A0000`
2. `Reset_Handler` 最低位是否为 `1`
3. `0x02010100` 是否正好是 `42 4B 37 32 33 36 00 00`
4. app/probe 是否真的烧在 physical `0x11000`，并且是 CRC-expanded 格式

实践 A 只有在稳定得到 `BL -> APP? -> OK` 后，才进入实践 B。

##### A.10 按当前 `bk7236_min_bl.S` 的具体改法

当前文件里，UART1 初始化完成后有这一句：

```asm
ldr  r3, =0x4583001C
```

`r3` 保存的是 UART1 FIFO 写入口。后面当前代码是循环打印 `B3`：

```asm
loop:
    movs r4, #'B'
    str  r4, [r3]
    movs r4, #'3'
    str  r4, [r3]
    ...
    b    loop
```

实践 A 要把这整个 `loop:` 段替换掉。

替换范围：

```text
从：loop:
到：b    loop
```

也就是当前 `bk7236_min_bl.S` 里 `ldr r3, =0x4583001C` 后面、`nmi_handler:` 前面的主循环部分。

替换成下面这一段：

```asm
    /* Practice A: check app header only, do not jump. */

    /* Print "BL\r\n". */
    movs r4, #'B'
    str  r4, [r3]
    movs r4, #'L'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Print "APP?\r\n". */
    movs r4, #'A'
    str  r4, [r3]
    movs r4, #'P'
    str  r4, [r3]
    movs r4, #'P'
    str  r4, [r3]
    movs r4, #'?'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Read app vector table. Keep these values for J-Link regs. */
    ldr  r5, =0x02010000
    ldr  r6, [r5]        /* r6 = app MSP */
    ldr  r7, [r5, #4]    /* r7 = app Reset_Handler */

    /* Check app MSP: 0x28000000 <= r6 <= 0x280A0000. */
    ldr  r0, =0x28000000
    cmp  r6, r0
    blo  bad_app
    ldr  r0, =0x280A0000
    cmp  r6, r0
    bhi  bad_app

    /* Check app Reset_Handler Thumb bit. */
    movs r0, #1
    ands r0, r7
    beq  bad_app

    /* Check app magic at 0x02010100: "BK7236\0\0". */
    ldr  r4, =0x02010100
    ldr  r0, [r4]
    ldr  r1, =0x32374B42     /* bytes: 42 4B 37 32 = "BK72" */
    cmp  r0, r1
    bne  bad_app

    ldr  r0, [r4, #4]
    ldr  r1, =0x00003633     /* bytes: 33 36 00 00 = "36\0\0" */
    cmp  r0, r1
    bne  bad_app

valid_app:
    /* Print "OK\r\n" and stop here. */
    movs r4, #'O'
    str  r4, [r3]
    movs r4, #'K'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

valid_loop:
    /* Keep SWD/debug enabled while stopped in Practice A. */
    ldr  r0, =0x440100E0
    movs r1, #1
    mvns r1, r1
    str  r1, [r0]
    str  r1, [r0, #4]
    b    valid_loop

bad_app:
    /* Print "BAD\r\n" and stop here. */
    movs r4, #'B'
    str  r4, [r3]
    movs r4, #'A'
    str  r4, [r3]
    movs r4, #'D'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

bad_loop:
    /* Keep SWD/debug enabled while stopped in Practice A. */
    ldr  r0, =0x440100E0
    movs r1, #1
    mvns r1, r1
    str  r1, [r0]
    str  r1, [r0, #4]
    b    bad_loop
```

这段代码做了什么：

1. 先打印 `BL`，证明 bootloader 启动并且 UART1 正常。
2. 再打印 `APP?`，证明进入 app header 检查阶段。
3. 从 `0x02010000` 读出 app 的 MSP 到 `r6`。
4. 从 `0x02010004` 读出 app 的 Reset_Handler 到 `r7`。
5. 检查 `r6` 是否在 SRAM 范围。
6. 检查 `r7` 最低位是否为 `1`。
7. 检查 `0x02010100` 是否是 `BK7236\0\0`。
8. 全部通过就打印 `OK` 并停在 `valid_loop`。
9. 任一失败就打印 `BAD` 并停在 `bad_loop`。

为什么 `OK` 后还要死循环：

- 实践 A 的目标只是证明 header 可读、可判断。
- 现在不允许写 VTOR，不允许切 MSP，不允许 `bx r7`。
- 停在 loop 后，J-Link halt 时还能看到 `r6/r7` 保留的 app MSP/reset。

##### A.11 编译 bootloader raw bin

在仓库目录执行：

```bash
cd /home/lijian/project/TuyaOpen/zephyr-bk7258-port
mkdir -p /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader

/home/lijian/project/TuyaOpen/TuyaOpen/platform/tools/gcc-arm-none-eabi-10.3-2021.10/bin/arm-none-eabi-gcc \
  -mcpu=cortex-m33 \
  -mthumb \
  -nostdlib \
  -Wl,-T/home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.ld \
  -Wl,--build-id=none \
  -o /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.elf \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.S

/home/lijian/project/TuyaOpen/TuyaOpen/platform/tools/gcc-arm-none-eabi-10.3-2021.10/bin/arm-none-eabi-objcopy \
  -O binary \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.elf \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.bin
```

编译成功后得到 raw bin：

```text
/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.bin
```

这个文件还不能直接烧录到 flash，因为它还不是 Beken `32-byte data + 2-byte CRC` 格式。

##### A.12 打包成 BootROM 可启动格式

继续执行：

```bash
python3 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk7236_pack_min_bootloader.py \
  --in /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl.bin \
  --out /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl_crc.bin
```

期望输出里重点看：

```text
logical_size: 0x10000
physical_size: 0x11000
link_address: 0x2000000
magic_logical_offset: 0x100
magic_physical_offset: 0x110
magic: 424b373233361000
```

最终 bootloader 烧录文件是：

```text
/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl_crc.bin
```

烧录 offset 仍然是：

```text
0x000000
```

##### A.13 烧录前后验证

烧录前，如果 J-Link 还能连上，先确认 app/probe 在 logical app base：

```text
mem32 0x02010000,2
mem8  0x02010100,8
```

期望：

```text
02010000 = 2809F700 02010xxx
02010100 = 42 4B 37 32 33 36 00 00
```

烧录后串口期望：

```text
BL
APP?
OK
```

如果是：

```text
BL
APP?
BAD
```

先不要进入实践 B。用 J-Link 看：

```text
halt
regs
mem32 0x02010000,2
mem8  0x02010100,8
```

重点判断：

```text
R6 是否是 0x28000000..0x280A0000
R7 是否是 0x02010xxx 且最低位为 1
0x02010100 是否是 42 4B 37 32 33 36 00 00
```

##### A.14 实测结果：实践 A 已通过

实测串口输出：

```text
BL
APP?
OK
```

J-Link 读取 app vector table：

```text
J-Link>mem32 0x02010000,2
02010000 = 2809F700 02010201
```

J-Link 读取 app magic：

```text
J-Link>mem8  0x02010100,8
02010100 = 42 4B 37 32 33 36 00 00
```

结论：

- custom bootloader 已能从 logical app base `0x02010000` 读取 app/probe header。
- app MSP = `0x2809F700`，落在 SRAM 范围内。
- app Reset_Handler = `0x02010201`，最低位为 `1`，是 Thumb 地址。
- app magic = `BK7236\0\0`，符合 Tuya/BK app header 格式。
- 本阶段没有写 VTOR，没有切 MSP，没有执行 `bx r7`。

实践 A 完成后，才允许进入下一步：先做实践 B，确认 halt 后寄存器中 `R6/R7` 保持 app MSP/reset；再做实践 C，真正跳转 app。

#### 实践 B：检查通过后死循环

目标：用 J-Link 看寄存器里的 app MSP/reset。

建议把读出来的值留在寄存器里：

```text
r6 = app MSP
r7 = app reset
```

然后 halt：

```text
regs
```

确认：

```text
R6 = 2809F700 或类似 SRAM 地址
R7 = 02010xxx 且最低位为 1
```

##### B.1 实测结果：实践 B 已通过

J-Link halt 后寄存器：

```text
PC = 020002E0
R3 = 4583001C
R5 = 02010000
R6 = 2809F700
R7 = 02010201
SP(R13)= 2809F700, MSP= 2809F700
IPSR = 000 (NoException)
```

结论：

- `PC = 0x020002E0`，仍在 custom bootloader 的 `valid_loop` 附近，没有误跳 app。
- `R5 = 0x02010000`，说明 app base 保留正确。
- `R6 = 0x2809F700`，app MSP 已正确读出。
- `R7 = 0x02010201`，app Reset_Handler 已正确读出，最低位为 `1`。
- `IPSR = 000 (NoException)`，当前没有进入 NMI/HardFault。
- `SP/MSP = 0x2809F700` 目前等于 app MSP，但这是因为 bootloader 自己的初始 MSP 也选了同一个值；实践 B 仍然没有执行 `msr msp, r6`。

实践 B 完成后，可以进入实践 C：打印 `JMP`，设置 VTOR，设置 MSP，最后 `bx r7` 跳到 app。

#### 实践 C：真正跳转

只有 A/B 都确认后，再加。

##### C.1 应该加在哪里

应该加在 `valid_app` 成功路径里，具体位置是：

```text
valid_app:
    print "OK\r\n"

    在这里新增：print "JMP\r\n" + VTOR + MSP + bx r7

valid_loop:
    ...
```

也就是：**放在 `OK` 打印完成之后，`valid_loop:` 标签之前。**

不要加在：

- `bad_app:` 里：因为 header 失败时不能跳 app。
- `valid_loop:` 里：因为进入 loop 后就会一直原地循环，跳转代码执行不到。
- 读取/check header 之前：因为还不知道 app header 是否合法。
- UART 初始化之前：因为那样看不到 `BL/APP?/OK/JMP` 阶段标记。

##### C.2 为什么放在这里

原因按执行顺序理解：

```text
BL      bootloader 已经活着，UART1 已经可用
APP?    开始检查 app header
OK      app MSP/reset/magic 都合法
JMP     准备把 CPU 控制权交给 app
```

所以 `JMP` 和真正跳转只能发生在 `OK` 之后。

如果放早了：

- app header 还没验证，可能跳到坏地址。
- 出问题时分不清是检查阶段失败，还是跳转阶段失败。

如果放晚了：

- `valid_loop` 是死循环，后面的代码永远执行不到。

##### C.3 要新增的代码

在 `OK\r\n` 打印完成后、`valid_loop:` 之前加入：

```asm
    /* Print "JMP\r\n" before changing CPU state. */
    movs r4, #'J'
    str  r4, [r3]
    movs r4, #'M'
    str  r4, [r3]
    movs r4, #'P'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Switch exception vector table to app. */
    ldr  r0, =0xE000ED08
    ldr  r1, =0x02010000
    str  r1, [r0]

    /* Use app stack and branch to app Reset_Handler. */
    msr  msp, r6
    bx   r7
```

##### C.4 为什么顺序是 `JMP -> VTOR -> MSP -> bx`

1. 先打印 `JMP`

   这是最后一个 bootloader 阶段标记。看到 `JMP` 说明 header 检查已经通过，并且 bootloader 已经准备交权。

2. 再写 `VTOR = 0x02010000`

   这样 app 运行后如果发生异常/中断，CPU 会使用 app 自己的 vector table，而不是继续使用 bootloader 的 vector table。

3. 再 `msr msp, r6`

   把主栈切到 app header 里声明的 MSP。这个动作尽量靠近 `bx r7`，因为切栈后 bootloader 不应该再做复杂事情。

4. 最后 `bx r7`

   `r7 = 0x02010201`，最低位是 `1`，表示 Thumb state。`bx r7` 后 CPU 开始执行 app Reset_Handler。

预期：

```text
BL
APP?
OK
JMP
U1
U1
...
```

##### C.5 实测结果：实践 C 已通过

实测串口输出：

```text
BL
APP?
OK
JMP
U1
U1
U1
```

结论：

- custom bootloader 已完成 app header 检查。
- `JMP` 已打印，说明跳转前路径执行到位。
- app/probe 开始打印 `U1`，说明 `bx r7` 已成功进入 app Reset_Handler。
- 当前链路已经成立：

```text
BootROM -> custom bootloader @ 0x02000000 -> app/probe @ 0x02010000
```

这一阶段证明：自制 bootloader 不仅能被 BootROM 启动，也已经具备最小 app 跳转能力。

##### C.6 跳转后成功基线：halt 看 CPU 状态

实践 C 通过后，不要立刻换 Zephyr。先在 app/probe 正常打印 `U1` 时，用 J-Link 记录一个“成功跳转基线”。

为什么要做：

- 以后 Zephyr 起不来时，需要知道“成功 app/probe”时 CPU 应该是什么状态。
- 如果 Zephyr 失败，可以对比 `PC/MSP/VTOR/IPSR`，判断是没跳过去、栈错、向量表错，还是 app 自己异常。
- 这一步不改代码，只观察现场。

操作步骤：

1. 烧录实践 C bootloader。
2. 等串口出现：

```text
BL
APP?
OK
JMP
U1
U1
U1
```

3. 在 J-Link 执行：

```text
halt
regs
mem32 0xE000ED08,1
mem32 0x02010000,2
mem8  0x02010100,8
```

重点记录：

```text
PC      应该在 0x02010000 之后，通常是 0x02010xxx/0x02011xxx
MSP     应该是 0x2809F700 或 app 设置后的 SRAM 地址
VTOR    应该是 0x02010000
IPSR    应该是 000 (NoException)
Header  0x02010000 = 2809F700 02010201
Magic   0x02010100 = 42 4B 37 32 33 36 00 00
```

判断方法：

| 现象 | 含义 |
|---|---|
| `PC = 0x02010xxx` 且 `IPSR=000` | app/probe 正常运行 |
| `PC` 仍在 `0x02000xxx` | 没有真正跳出 bootloader，检查 `bx r7` 是否执行 |
| `VTOR` 不是 `0x02010000` | 跳转前没有正确切 app vector table |
| `MSP` 不在 `0x28000000..0x280A0000` | 栈异常，先不要继续 Zephyr |
| `IPSR` 非 0 | 已进入异常/NMI/HardFault，需要看异常号和 PC |

这组数据后续会作为 Zephyr bring-up 的对照基线。

##### C.7 实测结果：跳转后成功基线

app/probe 已经连续打印 `U1` 后，J-Link halt 得到：

```text
PC = 02010246
R3 = 4583001C
R4 = 00000055
R6 = 2809F700
SP(R13)= 2809F700, MSP= 2809F700
IPSR = 000 (NoException)
PRIMASK = 01
```

VTOR：

```text
J-Link>mem32 0xE000ED08,1
E000ED08 = 02010000
```

app header：

```text
J-Link>mem32 0x02010000,2
02010000 = 2809F700 02010201

J-Link>mem8  0x02010100,8
02010100 = 42 4B 37 32 33 36 00 00
```

结论：

- `PC = 0x02010246`，已经进入 app/probe 代码区。
- `VTOR = 0x02010000`，异常向量表已经切到 app。
- `MSP = 0x2809F700`，app 栈合法。
- `IPSR = 000 (NoException)`，app/probe 正常运行时不在异常里。
- `R3 = 0x4583001C`，仍指向 UART1 FIFO port。
- `R4 = 0x55`，对应 ASCII `'U'`，符合 app/probe 正在打印 `U1` 的现场。
- `PRIMASK = 01`，中断仍处于关闭状态；这是当前最小 bootloader/app-probe 成功基线的一部分，后续 Zephyr bring-up 时需要特别关注。

后续 Zephyr 如果失败，优先与这组成功基线对比：

```text
PC   是否进入 0x02010000 之后
VTOR 是否等于 0x02010000
MSP  是否为合法 SRAM 地址
IPSR 是否为 000
PRIMASK 是否影响 Zephyr 中断初始化
```

---

### 12.8 组合镜像提醒

bootloader 和 app 的 physical 位置不同：

```text
physical 0x00000  custom bootloader, size 0x11000
physical 0x11000  app/probe, CRC-expanded
```

CPU 看到的 logical 地址：

```text
0x02000000  custom bootloader
0x02010000  app/probe
```

所以实践时要确保烧录进去的镜像同时包含：

1. 自制 bootloader 区域
2. app/probe 区域

如果只烧 `bk7236_min_bl_crc.bin`，它只包含 bootloader，没有 app。

---

### 12.9 失败时如何判断

#### 情况 1：只有 bootloader 打印，没有 app 打印

可能原因：

- 没有真正跳转
- app header 检查失败
- app 没烧在 physical `0x11000`
- app 不是按 32+2 CRC 格式打包

检查：

```text
mem32 0x02010000,2
mem8  0x02010100,8
```

#### 情况 2：打印 `JMP` 后死机

可能原因：

- VTOR 没设
- MSP 不对
- Reset_Handler 地址不对
- app 依赖 Tuya bootloader 初始化的状态

检查：

```text
halt
regs
```

重点看：

```text
PC 是否进入 0x02010000 之后
MSP 是否变成 app MSP
IPSR 是否进入 HardFault/NMI
```

#### 情况 3：J-Link halt 后在 default_handler/nmi_handler

说明发生异常。先不要继续加功能，回退到上一阶段，把异常源找出来。

---

### 12.10 本阶段完成标准

本阶段完成的唯一标准：

```text
BootROM -> custom bootloader -> app/probe
```

串口看到：

```text
BL
APP?
OK
JMP
U1
U1
...
```

达到这个标准后，再进入真正 Zephyr bring-up。

---

## 13. 下一阶段实践：从 app/probe 过渡到 Zephyr 最小入口探针

> 本节只写实践指导，不要求直接跑完整 Zephyr，也不要求一次性把 Zephyr kernel 启起来。
>
> 当前目标是先证明：**custom bootloader 不只会跳手写 app/probe，也能跳进一个“由 Zephyr 工程产出、但行为极简”的入口探针。**

### 13.1 当前基线

上一阶段已经成立：

```text
BootROM -> custom bootloader @ 0x02000000 -> app/probe @ 0x02010000
```

成功串口基线：

```text
BL
APP?
OK
JMP
U1
U1
U1
```

成功 CPU 现场：

```text
PC      = 0x02010246
VTOR    = 0x02010000
MSP     = 0x2809F700
IPSR    = 000 (NoException)
PRIMASK = 01
R3      = 0x4583001C
R4      = 0x55 ('U')
```

这组数据非常重要。后续 Zephyr 如果失败，不要先猜 Zephyr 哪个模块坏了，先和这组基线对比：

```text
有没有跳到 0x02010000 之后？
VTOR 有没有切到 0x02010000？
MSP 是否仍是合法 SRAM 地址？
IPSR 是否进入异常？
PRIMASK 是否仍然关闭普通中断？
```

---

### 13.2 Zephyr 镜像和当前 app/probe 有什么不同

#### 13.2.1 app/probe 是什么

用人话说：

```text
app/probe 是一个手写的、很小的测试程序。
它只做最少的事情：放一个 vector table，放一个 magic，然后从 Reset_Handler 开始打印 U1。
```

它的结构现在已经验证过：

```text
0x02010000  app MSP
0x02010004  app Reset_Handler
0x02010100  app magic = BK7236\0\0
0x02010200  app/probe 代码附近
```

为什么现在要看它：

- 它是“最小可成功样本”。
- 它证明 bootloader 的 header 检查、VTOR、MSP、`bx r7` 这条链路是通的。
- 它不代表 Zephyr 一定能跑，只代表“跳转机制”已经通。

正常应该是什么样：

```text
BL -> APP? -> OK -> JMP -> U1
```

如果不正常说明什么：

- 没有 `BL`：bootloader 没起来或 UART1 初始化坏了。
- 没有 `OK`：app header 不符合规则。
- 有 `JMP` 但没有 `U1`：跳转阶段或 app/probe 自身异常。

下一步怎么验证：

- 保留这组 app/probe 镜像作为回退基线。
- 每次 Zephyr 探针失败，都先烧回 app/probe，确认硬件和 bootloader 没被新改动破坏。

#### 13.2.2 Zephyr 镜像是什么

用人话说：

```text
Zephyr 镜像不是一个单独的打印循环。
它是一整个 RTOS 镜像：有启动汇编、链接脚本、内存段、异常向量、C 运行时初始化、设备初始化、内核调度、系统时钟和中断。
```

为什么现在要看它：

- 下一步我们要把 `app/probe` 换成 `Zephyr 最小入口探针`。
- 这个探针最好由 Zephyr 构建系统产出，这样能提前验证 Zephyr 的链接地址、vector table、镜像头、打包流程。
- 但探针行为要足够简单，先不要启动完整 kernel。

正常应该是什么样：

```text
0x02010000  Zephyr app vector table
0x02010004  Zephyr reset/entry 地址，最低位为 1
0x02010100  app magic = BK7236\0\0
0x02010200+ Zephyr 最小入口探针代码
```

串口上先追求：

```text
BL
APP?
OK
JMP
Z0
Z0
Z0
```

其中 `Z0` 只是建议的阶段标记，意思是：

```text
Z = Zephyr-built image
0 = 还没有进入完整 Zephyr kernel，只是第 0 阶段入口探针
```

如果不正常说明什么：

- `APP?` 后 `BAD`：Zephyr 镜像 header/magic/vector table 没做成 app/probe 兼容格式。
- `OK` 后 `JMP`，但没有 `Z0`：bootloader 跳过去了，但 Zephyr 入口探针没跑起来。
- halt 后 `PC` 不在 `0x02010xxx`：可能 reset vector 错、链接地址错或跳转没发生。
- halt 后 `IPSR != 0`：已经进异常，要先查 HardFault/NMI，不要继续加 kernel 功能。

下一步怎么验证：

```text
mem32 0x02010000,2
mem8  0x02010100,8
halt
regs
mem32 0xE000ED08,1
```

---

### 13.3 为什么不能一上来跑完整 Zephyr kernel

完整 Zephyr 启动链路大概是：

```text
Reset_Handler
  -> 低级 CPU 初始化
  -> 清 BSS
  -> 拷贝 DATA
  -> 初始化中断/异常
  -> 初始化系统时钟
  -> 初始化设备驱动
  -> 创建 main thread
  -> 启动 scheduler
  -> 依赖 timer interrupt 继续运行
```

这里面每一步都可能失败。

如果一上来直接跑完整 Zephyr，失败时只会看到：

```text
BL
APP?
OK
JMP
然后没了
```

这时很难判断到底是哪一层坏了：

| 可能失败点 | 人话解释 | 失败表现 |
|---|---|---|
| 链接地址 | Zephyr 以为自己在别的地址运行 | `PC` 跳飞或读错常量 |
| vector table | 异常入口表不对 | 一进异常就跑到错误地址 |
| MSP | 栈不在 SRAM 或和别的区域冲突 | HardFault、现场混乱 |
| `.data/.bss` | C 全局变量初始化不对 | C 代码行为异常 |
| clock | 系统时钟没准备好 | UART/timer/driver 异常 |
| interrupt | 中断没打开或控制器没配 | scheduler/timer 不工作 |
| device init | Zephyr 驱动访问未知寄存器 | BusFault/HardFault |

所以正确节奏是：

```text
先证明 Zephyr 镜像能被 bootloader 当 app 跳进去
再证明 Zephyr 入口处能打印
再证明 C runtime 能跑
再证明 Zephyr kernel 能跑
最后才启用驱动和完整系统
```

这一节只做第一步和第二步：

```text
BootROM -> custom bootloader -> Zephyr 最小入口探针
```

---

### 13.4 先理解几个专业词

#### 1. Zephyr entry / Reset_Handler

这个词是什么意思：

```text
Reset_Handler 是 app vector table 里的第二个 word 指向的入口函数。
CPU 跳到 app 后，第一条真正执行的 app 代码就在这里附近。
```

为什么现在要看它：

- custom bootloader 最终执行的是 `bx r7`。
- `r7` 就来自 `0x02010004`。
- 如果 Zephyr 的 reset vector 不对，后面所有事情都不用看。

正常应该是什么样：

```text
mem32 0x02010000,2
02010000 = 2809F700 02010xxx
```

其中第二个 word 必须满足：

```text
Reset_Handler & 1 == 1
```

如果不正常说明什么：

- 第二个 word 是 `FFFFFFFF`：Zephyr app 没烧进去或地址错。
- 第二个 word 最低位是 `0`：不是合法 Thumb 入口。
- 第二个 word 不在 `0x02010000` 附近：链接地址可能错。

下一步怎么验证：

```text
mem32 0x02010000,2
```

并确认：

```text
MSP 在 0x28000000..0x280A0000
Reset 在 0x02010000..合理 app 范围内，且 bit0 = 1
```

#### 2. Link address（链接地址）

这个词是什么意思：

```text
链接地址就是编译器/链接器认为程序运行时所在的地址。
```

为什么现在要看它：

- 当前 app/probe 运行地址是 `0x02010000`。
- Zephyr 如果被链接到 `0x00000000` 或 `0x02000000`，但实际烧在 `0x02010000`，代码里用到的绝对地址/向量表就可能错。

正常应该是什么样：

```text
Zephyr app 的运行基地址 = 0x02010000
```

如果不正常说明什么：

- `Reset_Handler` 不在 `0x02010xxx` 附近。
- `PC` 跳到奇怪地址。
- 读取常量、跳转表、异常表时出错。

下一步怎么验证：

- 看最终 `zephyr.elf` 的入口和段地址。
- 烧录后用 J-Link 看：

```text
mem32 0x02010000,2
```

#### 3. Vector table（异常向量表）

这个词是什么意思：

```text
vector table 是 CPU 遇到 reset、NMI、HardFault、中断时查的一张函数地址表。
第 0 项是 MSP，第 1 项是 Reset_Handler。
```

为什么现在要看它：

- custom bootloader 跳 app 前会写：

```text
VTOR = 0x02010000
```

- 这表示后续异常/中断都应该查 app/Zephyr 自己的表。

正常应该是什么样：

```text
VTOR = 0x02010000
```

如果不正常说明什么：

- `VTOR` 还在 `0x02000000`：异常还会回 bootloader。
- Zephyr 一开中断或异常，可能跑回 bootloader 的 handler。

下一步怎么验证：

```text
mem32 0xE000ED08,1
```

期望：

```text
E000ED08 = 02010000
```

#### 4. PRIMASK

这个词是什么意思：

```text
PRIMASK 是 Cortex-M 的“普通中断总开关”。
PRIMASK = 1 表示普通 IRQ 被屏蔽。
PRIMASK = 0 表示普通 IRQ 可以响应。
```

为什么现在要看它：

- 当前成功基线里：

```text
PRIMASK = 01
```

- 这说明 custom bootloader 开头执行过 `cpsid i` 后，没有在跳 app 前重新打开普通中断。
- app/probe 只是死循环打印 `U1`，不依赖中断，所以它能成功。
- Zephyr kernel 后续会依赖 timer interrupt、调度、驱动中断，所以 PRIMASK 可能变成关键问题。

正常应该是什么样：

分阶段看：

| 阶段 | PRIMASK 正常状态 |
|---|---|
| bootloader 检查 header | `1` 可以接受，保持环境安静 |
| Zephyr 最小入口探针 | `1` 也可以接受，因为只轮询打印 |
| Zephyr kernel/scheduler | 最终必须能变成 `0`，否则 timer interrupt 不会进来 |

如果不正常说明什么：

- 最小入口探针阶段 `PRIMASK=1` 不一定是错。
- 但进入完整 Zephyr 后如果一直是 `1`，系统 tick、调度、异步驱动可能都不会工作。
- 如果某个阶段意外变成 `0`，也要注意是否有未准备好的中断突然触发，导致异常。

下一步怎么验证：

现在先不急着改，只记录：

```text
halt
regs
```

重点看：

```text
PRIMASK
IPSR
PC
```

判断：

```text
PRIMASK=1 + IPSR=0 + Z0 正常打印：入口探针可以继续。
PRIMASK=1 + 进入完整 Zephyr 后无 tick：后续再考虑何处打开中断。
PRIMASK=0 + 立刻异常：说明有中断/异常源提前进来，需要先查 vector 和外设状态。
```

本阶段结论：

```text
PRIMASK=01 是风险点，但不是当前最小入口探针的阻塞点。
先观察并记录，不要急着修改。
```

---

### 13.5 Zephyr 最小入口探针的设计目标

本阶段不要追求：

```text
启动 Zephyr scheduler
启动 system tick
初始化所有 driver
跑 samples/hello_world
```

本阶段只追求：

```text
custom bootloader 能把 CPU 跳进 Zephyr 构建产物里的最早入口。
这个入口能用已经验证过的 UART1 FIFO 轮询打印 Z0。
```

建议成功串口：

```text
BL
APP?
OK
JMP
Z0
Z0
Z0
```

这里的 `Z0` 表示：

```text
Zephyr image stage 0 reached
```

它必须尽量简单：

- 不依赖 Zephyr driver model。
- 不依赖 interrupt。
- 不依赖 scheduler。
- 不依赖 heap。
- 不依赖 log subsystem。
- 只使用当前已知可用的 UART1 寄存器：`0x4583001C`。

为什么这样设计：

- 如果 `Z0` 能打印，说明 bootloader -> Zephyr image 的入口链路成立。
- 如果 `Z0` 不能打印，问题范围还很小：vector、链接地址、header、MSP、入口代码、UART1 现场。
- 这比直接跑完整 Zephyr 好定位很多。

---

### 13.6 推荐验证路径

#### 13.6.0 Docker 构建 Zephyr 产物

当前 Zephyr 工程不在 `zephyr-bk7258-port` 目录里。这个目录主要放文档和工具；真正的 Zephyr 源码在：

```text
宿主机：/home/lijian/project/zephyr/mcu-zephyr-project/zephyr
容器内：/workspace/zephyr-workspace/zephyr
```

如果 `zephyr.bin` 已经存在并且是刚构建出来的，本阶段不要重复构建，直接进入 Z-A 检查。

当前已知产物路径：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/build/zephyr/zephyr.bin
```

如果以后需要重新构建，在宿主机先进入移植文档目录，启动 Docker：

```bash
cd /home/lijian/project/TuyaOpen/zephyr-bk7258-port
docker-compose up -d
docker-compose exec zephyr-dev bash
```

进入容器后执行：

```bash
cd /workspace/zephyr-workspace/zephyr/samples/hello_world
west build -p always -b bk7258_evb .
```

构建成功后，容器内产物应该是：

```text
/workspace/zephyr-workspace/zephyr/samples/hello_world/build/zephyr/zephyr.bin
```

对应宿主机路径是：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/build/zephyr/zephyr.bin
```

为什么要在 Docker 里构建：

- Zephyr SDK、`west`、Python 依赖、交叉工具链都在 Docker 环境里准备好了。
- 宿主机不一定有完整 Zephyr 构建环境。
- 之前 `docs/02-environment.md` 已经按 Docker 工作流验证过构建成功，所以这里沿用同一条路径。

正常构建成功后，至少应该存在这些文件：

```text
build/zephyr/zephyr.elf
build/zephyr/zephyr.bin
build/zephyr/zephyr.map
```

它们分别是什么意思：

| 文件 | 人话解释 | 为什么现在要看 |
|---|---|---|
| `zephyr.elf` | 带符号表的完整调试文件 | 后面用来看入口地址、段地址、反汇编 |
| `zephyr.bin` | 准备烧录/打包的裸二进制 | 当前 Z-A 阶段主要检查它 |
| `zephyr.map` | 链接器地图 | 如果 Reset 地址不对，用它查代码被链接到哪里 |

本阶段重点不是重新构建，而是检查这个已经构建出的 `zephyr.bin`：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/build/zephyr/zephyr.bin
```

如果原始 `zephyr.bin` 的 magic 不对，先用已有工具生成 patched bin：

```bash
python3 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk_image_patch.py \
  /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/build/zephyr/zephyr.bin \
  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_patched.bin
```

当前一次 patch 输出：

```text
SP: 0x28001DD8 → 0x2809FFFC
Magic (0x100): bd080102bd080102 → 424b373233360000
Reset: 0x020106F9 (file+0x6f8) ✓
```

这表示：

- 原始 Zephyr SP 是 `0x28001DD8`，被改到 SRAM 顶部附近 `0x2809FFFC`。
- 原始 offset `0x100` 不是 BK app magic，而是 Zephyr 自己的内容；patch 后变成 `BK7236\0\0`。
- Reset_Handler 是 `0x020106F9`，去掉 Thumb bit 后是 `0x020106F8`，对应文件内 `+0x6f8`，说明 Zephyr 链接地址已经落在 app 区域。

注意：`0x100` 原本可能属于 Zephyr vector table/早期内容。为了通过当前 BK app header 检查，暂时覆盖成 `BK7236\0\0`。最小入口探针阶段可以接受，因为先不启用完整中断；后续完整 Zephyr kernel 需要重新评估 vector table 和 magic 的共存方式。

#### 阶段 Z-A：先只检查 Zephyr 镜像 header，不烧录

目标：确认 Zephyr 产物看起来像当前 app/probe。

可复用检查脚本：

```bash
python3 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/check_bk7258_app_header.py
```

默认检查：

```text
/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_patched.bin
```

也可以手工指定其他 logical/raw app 镜像：

```bash
python3 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/check_bk7258_app_header.py \
  /path/to/app.bin
```

当前检查结果：

```text
SP in SRAM           True
Reset Thumb bit      True
Reset app range      True
Magic BK7236\0\0     True
```

这说明 patched Zephyr app header 已经通过 Z-A 文件级检查，可以进入下一步 CRC-expanded app 打包。

#### 阶段 Z-A2：把 patched logical app 转成 physical CRC-expanded app

当前 `zephyr_bk7258_patched.bin` 只是 logical/raw app 镜像。它在文件 offset `0x100` 有 `BK7236\0\0`，但还不是 flash 里真正需要的物理格式。

BK7258/T5AI 当前实测 flash 代码区格式是：

```text
每 32 字节 data 后追加 2 字节 CRC
```

所以需要把 logical app 转成 CRC-expanded app。

可复用脚本：

```bash
python3 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk7258_crc_expand_app.py
```

默认输入：

```text
/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_patched.bin
```

默认输出：

```text
/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_app_crc.bin
```

当前生成结果：

```text
logical_size:           0x2480
physical_size:          0x26c8
app_burn_offset:        0x11000
magic_logical_offset:   0x100
magic_physical_offset:  0x110
combined_magic_offset:  0x11110
magic:                  424b373233360000
```

这些字段是什么意思：

| 字段 | 人话解释 |
|---|---|
| `logical_size` | 原始 patched app 大小，CPU 看到的是这种逻辑数据 |
| `physical_size` | 加完每 32 字节 CRC 后的实际烧录大小 |
| `app_burn_offset` | 这个 app-only 文件应该烧到 flash physical `0x11000` |
| `magic_logical_offset` | CPU 视角里 magic 在 app 内 offset `0x100` |
| `magic_physical_offset` | app-only 物理文件里 magic 在 offset `0x110` |
| `combined_magic_offset` | 如果从 flash 0 开始看，magic 应在 `0x11000 + 0x110 = 0x11110` |

正常说明：

- `zephyr_bk7258_app_crc.bin` 已经是 app-only physical payload。
- 它不是完整 flash 镜像，只包含 app 区域。
- 后续烧录时应放到 physical `0x11000`，不要放到 `0x10000`。

下一步先不要跑完整 Zephyr，先用 custom bootloader 检查它是否能得到：

```text
BL
APP?
OK
```

#### 阶段 Z-B0：Windows `bk_loader.exe` 烧录命令

BKFIL 的 `--mainBin-multi` 参数格式是：

```text
文件路径@起始地址-文件长度
```

注意：第二个数是“长度”，不是结束地址。

当前两个文件大小：

| 文件 | 用途 | 起始地址 | 长度 |
|---|---|---:|---:|
| `bk7236_min_bl_crc.bin` | custom bootloader physical 镜像 | `0x0` | `0x11000` |
| `zephyr_bk7258_app_crc.bin` | Zephyr app physical CRC-expanded 镜像 | `0x11000` | `0x26c8` |

如果 bootloader 已经是当前成功版本，优先只烧 app，减少变量：

```bat
bk_loader.exe download -p 7 -b 6000000 --uart-type OTHER ^
    --mainBin-multi //wsl.localhost/Ubuntu-22.04/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_app_crc.bin@0x11000-0x26c8 ^
    --reboot 1 --fast-link 1
```

如果需要 bootloader + Zephyr app 一起烧，用：

```bat
bk_loader.exe download -p 7 -b 6000000 --uart-type OTHER ^
    --mainBin-multi //wsl.localhost/Ubuntu-22.04/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/custom_bootloader/bk7236_min_bl_crc.bin@0x0-0x11000,//wsl.localhost/Ubuntu-22.04/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_app_crc.bin@0x11000-0x26c8 ^
    --reboot 1 --fast-link 1
```

为什么 app 起始地址是 `0x11000`：

```text
logical app offset 0x10000
经过 32-byte data + 2-byte CRC 展开后
对应 physical flash offset 0x11000
```

所以这里不要写 `0x10000`。

烧录后第一目标不是完整 Zephyr 输出，而是先看 custom bootloader 是否能检查到 Zephyr app header：

```text
BL
APP?
OK
```

如果 bootloader 继续执行跳转，可能还会看到：

```text
JMP
```

此时是否有 Zephyr 输出，要看当前 Zephyr 入口是否已经足够早地打印；本阶段先不要把“没有 Zephyr 串口输出”等同于 header 失败。

要检查：

```text
APP_BASE  = 0x02010000
APP_MAGIC = 0x02010100
```

Zephyr app 最终 binary 需要满足：

```text
offset 0x000: initial MSP
offset 0x004: Reset_Handler | 1
offset 0x100: BK7236\0\0
offset 0x200: 最小入口探针代码附近
```

为什么先不烧录：

- 如果文件本身 header 就错，烧录只会浪费时间。
- 先在 host 上看 binary，再上板验证 logical 地址。

正常应该是什么样：

```text
MSP   = 0x2809F700 或其他合法 SRAM 地址
Reset = 0x02010xxx 且最低位为 1
Magic = 42 4B 37 32 33 36 00 00
```

如果不正常说明什么：

| 现象 | 说明 |
|---|---|
| MSP 不是 SRAM 地址 | Zephyr vector table 或 linker 配置不对 |
| Reset 不在 `0x02010xxx` | Zephyr 链接地址不对 |
| Reset bit0 不是 1 | 入口不是 Thumb 地址 |
| magic 不对 | 还没经过 BK7236 app header 修补/打包 |

下一步怎么验证：

- 修正 Zephyr app linker/header/patch 流程。
- 只有文件级检查通过后，才进入 Z-B。

#### 阶段 Z-B：烧录 Zephyr 最小入口探针，但仍由 bootloader 检查 header

目标：让 custom bootloader 看到 Zephyr app header 后打印：

```text
BL
APP?
OK
```

为什么这一步还不先关注 `Z0`：

- `OK` 说明 bootloader 能从 `0x02010000` 读到 Zephyr 镜像头。
- 如果这里就是 `BAD`，说明还没到 Zephyr 入口执行阶段。

烧录后先用 J-Link 看：

```text
mem32 0x02010000,2
mem8  0x02010100,8
```

期望类似：

```text
02010000 = 2809F700 02010xxx
02010100 = 42 4B 37 32 33 36 00 00
```

如果串口是：

```text
BL
APP?
BAD
```

不要改 bootloader 跳转逻辑，先查：

```text
MSP 是否合法
Reset bit0 是否为 1
magic 是否是 BK7236\0\0
Zephyr app 是否烧在 physical 0x11000 对应的 logical 0x02010000
是否仍是 32-byte data + 2-byte CRC-expanded 格式
```

#### 阶段 Z-C：跳进 Zephyr 最小入口探针

目标：看到：

```text
BL
APP?
OK
JMP
Z0
Z0
Z0
```

为什么 `Z0` 要放在 Zephyr 的最早入口：

- 越早打印，越能证明 `bx r7` 后第一段代码能执行。
- 如果等到 `main()` 才打印，中间已经经过很多 Zephyr 初始化步骤，失败时不好定位。

正常 halt 现场：

```text
PC      = 0x02010xxx   或 Zephyr 入口探针循环附近
VTOR    = 0x02010000
MSP     = 合法 SRAM 地址
IPSR    = 000 (NoException)
PRIMASK = 01 或 Zephyr 早期代码设置后的值
R3      = 0x4583001C   如果探针沿用 app/probe 打印方式
```

如果不正常：

| 现象 | 优先判断 | 怎么看 |
|---|---|---|
| 有 `JMP` 无 `Z0` | 已跳转但 Zephyr 入口没打印 | halt 后看 `PC/IPSR/VTOR/MSP` |
| `PC` 仍在 `0x02000xxx` | 没跳出 bootloader | 检查 `bx r7` 和 `r7` |
| `PC` 是奇怪地址 | reset vector 或链接地址错 | `mem32 0x02010000,2` |
| `IPSR != 0` | 进入异常 | 看异常号、PC 是否在 handler |
| `VTOR != 0x02010000` | 向量表没切过去 | 查 bootloader 跳转前写 VTOR 是否还在 |
| `PRIMASK=1` 且无异常但没输出 | 不一定是中断问题，先查 UART1 寄存器和入口代码 |

##### Z-C 实测结果：已经进入 Zephyr reset hook

实测串口输出：

```text
BL
APP?
OK
JMP
R
```

这说明：

- `BL/APP?/OK/JMP` 来自 custom bootloader。
- `R` 来自 Zephyr `soc_reset_hook()`。
- CPU 已经从 custom bootloader 跳入 Zephyr image。

当前 `R` 的来源：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
```

关键代码：

```c
void soc_reset_hook(void)
{
    ...
    *fifo = (uint32_t)'R';
    while (1) {
        *dbg0 = 0xFFFFFFFF;
    }
}
```

也就是说，当前没有继续进入 `hello_world main()` 是预期行为，因为 `soc_reset_hook()` 里故意死循环，目的是保留最早期现场给 J-Link 看。

J-Link 现场：

```text
PC      = 02010924
R0      = 00000052
R2      = 45830000
R3      = 44010000
R5      = 02010000
R6      = 2809FFFC
R7      = 020106F9
SP/MSP  = 28001DD8
LR      = 02010703
IPSR    = 000 (NoException)
PRIMASK = 01
VTOR    = 02010000
Header  = 2809FFFC 020106F9
Magic   = 42 4B 37 32 33 36 00 00
```

逐项解释：

| 项 | 说明 |
|---|---|
| `PC = 0x02010924` | 当前停在 Zephyr `soc_reset_hook()` 附近 |
| `R0 = 0x52` | ASCII `'R'`，符合 reset hook 正在打印 `R` |
| `R5 = 0x02010000` | bootloader 读取 app base 后留下的值 |
| `R6 = 0x2809FFFC` | bootloader 读到的 patched app MSP |
| `R7 = 0x020106F9` | bootloader 读到的 Zephyr Reset_Handler |
| `VTOR = 0x02010000` | 异常向量表已经切到 Zephyr app |
| `IPSR = 000` | 当前没有进入异常 |
| `PRIMASK = 01` | 普通中断仍关闭，本阶段可接受，继续记录 |
| `SP/MSP = 0x28001DD8` | Zephyr reset.S 已经把 MSP 改成 Zephyr 自己的 `z_main_stack + CONFIG_MAIN_STACK_SIZE` |

特别注意 `MSP` 变化：

```text
bootloader 跳转前：MSP = 0x2809FFFC
进入 Zephyr 后：  MSP = 0x28001DD8
```

这不是当前失败点。Zephyr ARM reset.S 里有一段代码会主动执行：

```asm
ldr r0, =z_main_stack + CONFIG_MAIN_STACK_SIZE
msr msp, r0
```

所以看到 `SP/MSP = 0x28001DD8`，说明 Zephyr 已经开始执行自己的 reset 流程，并把栈切到 Zephyr 主栈。

本阶段结论：

```text
BootROM -> custom bootloader -> Zephyr image -> soc_reset_hook
```

已经成立。

当前还没有证明：

```text
Zephyr C runtime 完整初始化
Zephyr kernel scheduler 启动
hello_world main() 执行
```

因为 `soc_reset_hook()` 现在故意停在死循环。

#### 阶段 Z-D：只记录 PRIMASK，不急着打开中断

目标：记录 Zephyr 最小入口探针现场：

```text
halt
regs
mem32 0xE000ED08,1
mem32 0x45830000,8
mem32 0x44000400,4
```

为什么不急着打开中断：

- 当前探针不依赖中断。
- 提前打开中断可能引入新变量：未清 pending IRQ、错误 vector、未初始化外设中断源。
- 现在最重要的是证明 Zephyr-built image 的入口链路。

正常应该是什么样：

```text
Z0 持续打印
IPSR = 000
PC 在 Zephyr 探针循环
VTOR = 0x02010000
MSP 在 SRAM
PRIMASK 被记录下来
```

如果不正常说明什么：

- 如果 `PRIMASK=1` 但 `Z0` 正常：不用管，进入下一阶段前再讨论。
- 如果 `PRIMASK=0` 后异常：说明打开中断时机或 vector/IRQ 状态有问题。
- 如果 `PRIMASK=1` 且将来 kernel 没 tick：那时再定位 Zephyr 哪一步应该执行 `cpsie i`。

---

### 13.7 最小入口探针建议打印点

建议按阶段使用不同串口标记：

```text
BL    custom bootloader 已启动
APP?  custom bootloader 正在检查 app header
OK    app header 检查通过
JMP   custom bootloader 准备跳 app
Z0    已进入 Zephyr-built 最小入口探针
```

不要一开始就打印复杂日志。原因：

- 复杂日志可能依赖 `.data/.bss`、函数调用、栈、格式化库。
- 当前只需要一个字符级别的生命迹象。
- `Z0` 比 `printf("hello")` 更适合最早期 bring-up。

建议 `Z0` 使用和 app/probe 一样的 UART1 轮询方式：

```text
UART1 fifo port = 0x4583001C
```

但这只是文档指导，实际代码由你手工改。

---

### 13.8 Zephyr 最小入口探针通过标准

本阶段完成标准只有一个：

```text
BootROM -> custom bootloader -> Zephyr 最小入口探针
```

串口必须看到：

```text
BL
APP?
OK
JMP
Z0
Z0
Z0
```

J-Link 必须确认：

```text
PC   在 Zephyr app 地址范围内
VTOR = 0x02010000
MSP  在 0x28000000..0x280A0000
IPSR = 000 (NoException)
```

PRIMASK 当前只记录，不作为失败条件：

```text
PRIMASK = 01  可以接受，但要写进记录
PRIMASK = 00  也要记录，并观察是否触发异常
```

只有这个阶段稳定后，才进入下一阶段：

```text
Zephyr 最小 C runtime 探针
  -> 清 BSS / 拷贝 DATA 后打印
  -> 再进入更完整的 Zephyr kernel bring-up
```

---

### 13.9 失败后优先级排查表

| 优先级 | 看什么 | 为什么 |
|---|---|---|
| 1 | 串口有没有 `BL` | 先确认 bootloader 还活着 |
| 2 | 有没有 `APP?`/`OK` | 确认 header 检查是否通过 |
| 3 | `mem32 0x02010000,2` | 看 MSP/reset 是否正确 |
| 4 | `mem8 0x02010100,8` | 看 BK7236 app magic 是否正确 |
| 5 | `mem32 0xE000ED08,1` | 看 VTOR 是否切到 app |
| 6 | `regs` 里的 `PC/MSP/IPSR/PRIMASK` | 判断是没跳、栈错、异常，还是中断状态问题 |
| 7 | UART/GPIO golden state | 如果 PC 正常但无输出，再查 UART 出脚 |

最重要的纪律：

```text
看到失败，不要同时改 linker、header、bootloader、Zephyr 启动代码。
一次只改一个变量。
每次都记录串口输出 + J-Link 现场。
```

---

### 13.10 本阶段不要做的事

暂时不要做：

- 不要直接跑 Zephyr `hello_world`。
- 不要直接启用一堆 Zephyr drivers。
- 不要一上来打开所有中断。
- 不要改 custom bootloader 的已验证跳转顺序。
- 不要把 `BK7236` magic 改成 `BK7258`。
- 不要改变 app base：仍然使用 `0x02010000`。

原因：

```text
当前要验证的是“Zephyr-built image 能否替代 app/probe 作为 bootloader 跳转目标”。
不是验证完整 Zephyr 系统。
```

---

### 13.11 学习 Zephyr `reset.S`：从 `R` 到 `z_prep_c`

> 本节只做文档学习和下一步实践规划，不直接修改 `startup.c` 或 `reset.S`。
>
> 当前实测已经看到：
>
> ```text
> BL
> APP?
> OK
> JMP
> R
> ```
>
> 其中 `R` 来自 Zephyr SoC 早期 C 钩子 `soc_reset_hook()`。这已经不是 bootloader 阶段，而是 Zephyr 镜像内部的启动流程。

#### 13.11.1 先给结论

当前已经证明：

```text
BootROM
  -> custom bootloader @ 0x02000000
      -> Zephyr app @ 0x02010000
          -> Zephyr reset.S
              -> soc_reset_hook()
                  -> UART1 打印 'R'
```

这一步是成功，不是失败。

为什么没有进入 `hello_world main()`：

```c
void soc_reset_hook(void)
{
    ...
    *fifo = (uint32_t)'R';
    while (1) {
        *dbg0 = 0xFFFFFFFF;
    }
}
```

`startup.c` 里的 `soc_reset_hook()` 现在故意 `while (1)` 死循环，所以 Zephyr 启动流程停在这里是预期行为。

当前还没有验证：

```text
soc_reset_hook() return
  -> reset.S 后半段继续执行
  -> z_prep_c()
  -> Zephyr kernel init
  -> hello_world main()
```

下一步实践不是猜，而是把 `soc_reset_hook()` 的死循环去掉，让它 `return`，再用串口和 J-Link 证明 CPU 是否继续走到 `z_prep_c/main`。

---

#### 13.11.2 `Reset_Handler` / `z_arm_reset` / `__start` 是什么

##### 这个词是什么意思

`Reset_Handler` 是 app vector table 的第 2 个 word 指向的入口地址。

当前 Zephyr header：

```text
0x02010000 = 2809FFFC 020106F9
```

含义：

| 地址 | 值 | 人话解释 |
|---|---|---|
| `0x02010000` | `0x2809FFFC` | app 希望 bootloader 先设置的初始 MSP |
| `0x02010004` | `0x020106F9` | app 的 Reset_Handler，最低位 `1` 表示 Thumb |

`0x020106F9` 去掉 Thumb bit 后是真实指令地址：

```text
0x020106F8
```

Zephyr 符号里这个地址对应：

```text
0x020106F8 = __start / z_arm_reset
```

所以这里可以这样理解：

```text
Reset_Handler = z_arm_reset = __start
```

它们不是三段完全不同的逻辑，而是同一个 Zephyr ARM reset 入口附近的不同名字。

##### 为什么现在要看它

custom bootloader 最后执行：

```asm
bx r7
```

而 `r7` 就是从 `0x02010004` 读出来的：

```text
R7 = 0x020106F9
```

所以只要看到 PC 进入 `0x020106F8` 之后，就说明 bootloader 已经成功把 CPU 交给 Zephyr。

##### 正常应该是什么样

J-Link 里应该看到：

```text
mem32 0x02010000,2
02010000 = 2809FFFC 020106F9
```

并且：

```text
Reset_Handler & 1 == 1
Reset_Handler 去掉 bit0 后在 0x02010000 之后
```

##### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| Reset 是 `FFFFFFFF` | app 没烧进去，或烧录 offset 错 |
| Reset 最低位是 `0` | 不是合法 Thumb 入口 |
| Reset 不在 `0x02010xxx` 附近 | Zephyr 链接地址可能错 |
| `JMP` 后 PC 仍在 `0x02000xxx` | 没真正跳出 bootloader |

##### 下一步怎么验证

```text
halt
regs
mem32 0x02010000,2
```

重点看：

```text
R7 = 020106F9
PC 是否进入 020106F8 之后
IPSR 是否仍是 000
```

---

#### 13.11.3 `soc_reset_hook()` 是什么

##### 这个词是什么意思

`soc_reset_hook()` 是 Zephyr 给 SoC 移植层预留的“很早期钩子”。

人话说：

```text
Zephyr reset.S 刚把最基本的栈准备好，就允许芯片厂商/SoC 代码先插一段初始化。
```

当前 BK7258 版本里，它做了这些事：

```text
1. 打开 SWD/debug
2. 打开 UART0 + UART1 clock
3. 往 UART1 FIFO 写 'R'
4. while(1) 死循环，方便 J-Link halt 看现场
```

源码位置：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
```

##### 为什么现在要看它

因为串口已经看到：

```text
R
```

这说明 CPU 已经执行到了 Zephyr 的 C 代码。

这个判断比“猜 Zephyr 有没有启动”可靠很多。

##### 正常应该是什么样

当前版本正常现象就是：

```text
BL
APP?
OK
JMP
R
```

J-Link halt 后：

```text
PC   = 0x02010924   # soc_reset_hook 附近
R0   = 0x00000052   # ASCII 'R'
IPSR = 000          # 没进异常
VTOR = 0x02010000   # 向量表已经切到 Zephyr app
```

##### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| 有 `JMP`，没有 `R` | 可能没进入 Zephyr reset.S，或 reset.S 早期异常 |
| 有 `R`，但 J-Link 不能 halt | SWD/debug 没保持住，或 debug 配置被改掉 |
| `IPSR != 000` | 进入异常，需要先看异常号 |
| `PC` 不在 `0x02010xxx` | 可能跳转目标或链接地址错 |

##### 下一步怎么验证

```text
halt
regs
mem32 0xE000ED08,1
```

期望：

```text
PC   在 0x02010904 附近或其后
VTOR = 0x02010000
IPSR = 000
```

---

#### 13.11.4 `z_main_stack` 和 MSP：为什么 MSP 变成 `0x28001DD8`

##### 这个词是什么意思

`MSP` 是 Main Stack Pointer，主栈指针。

`z_main_stack` 是 Zephyr 自己定义的一块主栈内存。

人话说：

```text
bootloader 先按 app header 给 Zephyr 一个临时入门栈。
Zephyr 一进自己的 reset.S，就把 MSP 改成 Zephyr 自己管理的主栈。
```

当前实测：

```text
bootloader 跳转前读到：R6 = 0x2809FFFC
进入 Zephyr 后 halt：  MSP = 0x28001DD8
```

这不是失败点。

对应 `reset.S` 代码：

```asm
ldr r0, =z_main_stack + CONFIG_MAIN_STACK_SIZE
msr msp, r0
```

##### 为什么现在要看它

因为如果只按 app header 理解，会以为：

```text
MSP 应该一直是 0x2809FFFC
```

但 Zephyr 实际会主动改 MSP。

所以现在看到：

```text
MSP = 0x28001DD8
```

反而说明 Zephyr `reset.S` 已经执行到“切 Zephyr 主栈”这一步之后。

##### 正常应该是什么样

分阶段看：

| 阶段 | MSP 正常值 |
|---|---|
| bootloader 读 app header | `0x2809FFFC` |
| bootloader `msr msp, r6` 后 | `0x2809FFFC` |
| 进入 Zephyr `reset.S` 后 | `z_main_stack + CONFIG_MAIN_STACK_SIZE`，当前实测 `0x28001DD8` |

##### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| 刚跳 app 后 MSP 不在 SRAM | app header 或 bootloader `msr msp` 有问题 |
| 进入 Zephyr 后 MSP 变成 `0x28001DD8` | 当前是正常现象 |
| MSP 变成 `0x00000000` / `FFFFFFFF` | 栈符号、链接地址或内存初始化可能错 |
| MSP 合法但 `IPSR != 0` | 不是单纯栈范围问题，要看异常原因 |

##### 下一步怎么验证

在 `R` 阶段 halt：

```text
regs
```

确认：

```text
MSP = 0x28001DD8
PC  = 0x020109xx
IPSR = 000
```

如果下一步让 `soc_reset_hook()` return，MSP 仍应保持在 Zephyr 自己的栈范围内，而不是回到 `0x2809FFFC`。

---

#### 13.11.5 `PRIMASK` 是什么：为什么现在仍是 `01`

##### 这个词是什么意思

`PRIMASK` 是 Cortex-M 的普通中断总开关。

```text
PRIMASK = 1  普通 IRQ 被屏蔽
PRIMASK = 0  普通 IRQ 可以响应
```

注意：HardFault、NMI 这类高级异常不完全受它控制。

##### 为什么现在要看它

custom bootloader 早期执行过：

```asm
cpsid i
```

这会把 `PRIMASK` 置为 `1`。

当前 Zephyr halt 现场：

```text
PRIMASK = 01
IPSR    = 000
```

这说明：

```text
普通中断仍关闭，但当前没有进入异常。
```

`soc_reset_hook()` 只是轮询写 UART FIFO，不依赖中断，所以 `PRIMASK=1` 不影响打印 `R`。

##### 正常应该是什么样

分阶段看：

| 阶段 | PRIMASK 正常判断 |
|---|---|
| custom bootloader | `1` 可以接受，环境更安静 |
| Zephyr `soc_reset_hook()` 打印 `R` | `1` 可以接受，因为不靠中断 |
| Zephyr kernel/scheduler 阶段 | 最终必须能允许中断，否则 tick/scheduler 会有问题 |

##### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| `PRIMASK=1` 且 `R` 正常 | 当前不是失败点 |
| `PRIMASK=1` 且后续 kernel 没 tick | 可能是中断一直没打开 |
| `PRIMASK=0` 后马上异常 | 可能有 pending IRQ、vector 或外设中断状态问题 |

##### 下一步怎么验证

下一步先不要急着手工打开中断。

先让 `soc_reset_hook()` return，然后记录：

```text
halt
regs
```

重点看：

```text
PRIMASK 是否仍为 01
BASEPRI 是否被设置
IPSR 是否仍为 000
PC 是否继续进入 z_prep_c 或后续 Zephyr 代码
```

如果已经进入 `main()` 但系统不继续跑，再回头看中断开关问题。

---

#### 13.11.6 `BASEPRI` 是什么：它和 `PRIMASK` 有什么区别

##### 这个词是什么意思

`BASEPRI` 也是 Cortex-M 的中断屏蔽寄存器，但它不是“总开关”。

人话说：

```text
PRIMASK 像总闸：一关，普通中断都进不来。
BASEPRI 像门槛：优先级低于某个门槛的中断进不来，高优先级的还可以进来。
```

Zephyr 在 Cortex-M mainline 上通常用 `BASEPRI` 管理内核临界区。

`reset.S` 里在 `soc_reset_hook()` 之后有：

```asm
movs.n r0, #_EXC_IRQ_DEFAULT_PRIO
msr BASEPRI, r0
```

##### 为什么现在要看它

当前 `soc_reset_hook()` 死循环，所以 CPU 还没执行到设置 `BASEPRI` 的位置。

也就是说，现在看到的现场：

```text
PRIMASK = 01
```

主要还是 bootloader 遗留下来的状态。

等 `soc_reset_hook()` return 后，`reset.S` 会继续执行到 `BASEPRI` 相关代码。

##### 正常应该是什么样

下一步实践里，如果 `soc_reset_hook()` return 成功，应该观察到：

```text
PC 继续离开 soc_reset_hook
reset.S 后半段设置 BASEPRI
之后准备 PSP
最后 bl z_prep_c
```

##### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| return 后立刻异常 | `soc_reset_hook()` 后面的 reset.S 或架构初始化触发问题 |
| `BASEPRI` 没变化但 PC 已经后移 | 可能配置路径不同，先以 PC 和符号为准 |
| `PRIMASK` 仍是 `1` | 需要重点关注，Zephyr 可能没有清掉 bootloader 关闭中断的状态 |

##### 下一步怎么验证

J-Link halt 后看：

```text
regs
```

如果 J-Link 显示 `BASEPRI`，记录它。

更重要的是记录：

```text
PC
LR
IPSR
PRIMASK
BASEPRI
```

判断顺序：

```text
先判断有没有异常。
再判断 PC 到了哪里。
最后再分析 PRIMASK/BASEPRI 对中断的影响。
```

---

#### 13.11.7 `z_prep_c` 是什么

##### 这个词是什么意思

`z_prep_c` 是 Zephyr ARM reset 汇编最后跳去的 C 侧准备函数。

人话说：

```text
reset.S 负责把 CPU/栈/中断屏蔽/PSP 等最底层状态准备好。
z_prep_c 开始继续做更像“C 程序启动”的事情，最终走向 Zephyr kernel 初始化。
```

`reset.S` 最后是：

```asm
bl z_prep_c
```

##### 为什么现在要看它

因为当前卡在 `soc_reset_hook()` 是人为的。

下一步把 `soc_reset_hook()` 改成 `return` 后，第一个大目标就是证明：

```text
CPU 能从 soc_reset_hook 返回 reset.S，并继续走到 z_prep_c。
```

##### 正常应该是什么样

逻辑顺序应该是：

```text
z_arm_reset / __start
  -> 设置 MSP = z_main_stack + CONFIG_MAIN_STACK_SIZE
  -> bl soc_reset_hook
  -> soc_reset_hook return
  -> 可选：z_arm_init_arch_hw_at_boot
  -> 设置 BASEPRI 或 cpsid i
  -> 设置 PSP = z_interrupt_stacks + CONFIG_ISR_STACK_SIZE
  -> CONTROL.SPSEL = 1，后续 Thread mode 使用 PSP
  -> bl z_prep_c
```

##### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| 只看到 `R` 后无后续迹象 | 可能 hook 仍在死循环，或 return 后异常 |
| return 后 `IPSR != 000` | 进入异常，先看异常号 |
| PC 回到 bootloader | VTOR/异常向量或跳转状态可能错 |
| PC 到了 `z_prep_c` 附近但没有 main | 说明已经过了 reset.S，下一步查 C runtime/kernel init |

##### 下一步怎么验证

建议下一步实践增加阶段标记，而不是直接期待 `hello_world`：

```text
R   已进入 soc_reset_hook
P   soc_reset_hook 即将 return，准备继续 reset.S
C   已尽量接近或进入 C prepare/kernel 之后的早期位置
M   main() 入口
```

但本轮先不改代码，只记录这个验证思路。

---

#### 13.11.8 `reset.S` 在 `soc_reset_hook()` 前后具体做了什么

当前关注的主路径可以简化成：

```text
__start / z_arm_reset
  |
  | 1. 可选：清 CONTROL / SPLIM
  | 2. 可选：soc_early_reset_hook
  | 3. 可选：S2RAM resume
  |
  | 4. 设置 MSP = z_main_stack + CONFIG_MAIN_STACK_SIZE
  |    当前实测结果：MSP = 0x28001DD8
  |
  | 5. bl soc_reset_hook
  |    当前实测结果：打印 'R' 后 while(1)
  |
  | 如果 soc_reset_hook return：
  v
  | 6. 可选：关闭 MPU
  | 7. 可选：z_arm_init_arch_hw_at_boot
  | 8. 用 BASEPRI/cpsid i 锁住中断
  | 9. 可选：填充 interrupt stack
  |10. 设置 PSP = z_interrupt_stacks + CONFIG_ISR_STACK_SIZE
  |11. 设置 CONTROL.SPSEL，让 Thread mode 使用 PSP
  |12. bl z_prep_c
```

现在为什么能看到 `R`：

```text
因为第 4 步已经完成，CPU 有可用 MSP；
第 5 步调用了 BK7258 的 soc_reset_hook；
soc_reset_hook 打开 UART1 clock 并写 UART1 FIFO；
所以 UART1 输出 'R'。
```

这说明至少这些条件已经成立：

```text
1. custom bootloader 跳转成功
2. Zephyr vector table/header 可用
3. Zephyr reset vector 可执行
4. Zephyr 的 z_main_stack 地址可用
5. C 函数调用 soc_reset_hook 可用
6. UART1 FIFO 轮询写仍可用
```

---

#### 13.11.9 `soc_reset_hook()` return 后，`reset.S` 后半段逐句学习

> 本小节只解释 `reset.S` 中 `bl soc_reset_hook` 返回之后的路径。
> 当前不会直接修改 `startup.c` 或 `reset.S`。

当前关键源码范围：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
```

对应代码顺序是：

```asm
#if defined(CONFIG_INIT_ARCH_HW_AT_BOOT)
#if defined(CONFIG_CPU_HAS_ARM_MPU)
    movs.n r0, #0
    ldr r1, =_SCS_MPU_CTRL
    str r0, [r1]
    dsb
#endif
    bl z_arm_init_arch_hw_at_boot
#endif

#if defined(CONFIG_ARMV6_M_ARMV8_M_BASELINE)
    cpsid i
#elif defined(CONFIG_ARMV7_M_ARMV8_M_MAINLINE)
    movs.n r0, #_EXC_IRQ_DEFAULT_PRIO
    msr BASEPRI, r0
#endif

#ifdef CONFIG_WDOG_INIT
    bl z_arm_watchdog_init
#endif

#ifdef CONFIG_INIT_STACKS
    ldr r0, =z_interrupt_stacks
    ldr r1, =0xaa
    ldr r2, =CONFIG_ISR_STACK_SIZE + MPU_GUARD_ALIGN_AND_SIZE
    bl arch_early_memset
#endif

    ldr r0, =z_interrupt_stacks
    ldr r1, =CONFIG_ISR_STACK_SIZE + MPU_GUARD_ALIGN_AND_SIZE
    adds r0, r0, r1
    msr PSP, r0
    mrs r0, CONTROL
    movs r1, #(2 | CONTROL_ARM_PAC_MASK | CONTROL_ARM_BTI_MASK)
    orrs r0, r1
    msr CONTROL, r0
    isb

    bl z_prep_c
```

##### 第 0 步：先理解“return”到底发生了什么

`soc_reset_hook()` 是一个普通 C 函数。`reset.S` 通过：

```asm
bl soc_reset_hook
```

调用它。

人话说：

```text
bl 像“跳过去办事，并记住回来地址”。
soc_reset_hook 如果执行 return，CPU 会回到 reset.S 的下一条指令继续执行。
```

当前还没有发生 return，因为 `startup.c` 里有：

```c
while (1) {
    *dbg0 = 0xFFFFFFFF;
}
```

所以下一步实践只改这一个变量：让它能 return。

正常应该看到：

```text
PC 不再长期停在 soc_reset_hook 的 while(1) 附近。
```

如果不正常：

| 现象 | 说明 |
|---|---|
| 仍只看到 `R` | 可能还在 while(1)，或新 app 没烧进去 |
| 看到 return 前标记后异常 | 问题发生在 reset.S 后半段或后续 C 初始化 |
| PC 回到 bootloader | 异常向量、返回地址或 VTOR 状态需要重点查 |

---

##### 第 1 步：可选关闭 MPU

代码：

```asm
#if defined(CONFIG_CPU_HAS_ARM_MPU)
    movs.n r0, #0
    ldr r1, =_SCS_MPU_CTRL
    str r0, [r1]
    dsb
#endif
```

###### MPU 是什么

MPU 是 Memory Protection Unit，内存保护单元。

人话说：

```text
MPU 像一张“哪些地址能读、能写、能执行”的规则表。
```

###### 为什么现在要看它

如果前一个阶段、BootROM、bootloader 或调试器留下了奇怪的 MPU 配置，Zephyr 继续跑时可能出现：

```text
明明地址存在，但 CPU 不允许访问或执行。
```

所以 Zephyr 在早期可能先把 MPU 关掉，再由自己后面重新配置。

###### 每句是什么意思

| 指令 | 人话解释 | 影响 |
|---|---|---|
| `movs.n r0, #0` | 把 0 放进 R0 | R0 = 0 |
| `ldr r1, =_SCS_MPU_CTRL` | 把 MPU 控制寄存器地址放进 R1 | R1 = MPU_CTRL 地址 |
| `str r0, [r1]` | 把 0 写到 MPU 控制寄存器 | MPU 被关闭 |
| `dsb` | 等前面的内存/系统寄存器写入真正完成 | 防止后续指令太早执行 |

###### 正常应该是什么样

如果这个配置路径打开，执行后不会异常，PC 会继续往后走到 `z_arm_init_arch_hw_at_boot` 或中断锁定代码。

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| 写 MPU 控制寄存器后 HardFault | 系统控制空间访问异常，或当前安全/权限状态不符合预期 |
| PC 停在这里附近 | 需要确认 BK7258 当前是否允许写 Cortex-M 系统控制寄存器 |

###### 下一步怎么验证

J-Link halt 后记录：

```text
PC
IPSR
LR
```

先判断有没有异常：

```text
IPSR = 000  正常 Thread mode
IPSR != 000 已经进异常
```

---

##### 第 2 步：可选调用 `z_arm_init_arch_hw_at_boot`

代码：

```asm
bl z_arm_init_arch_hw_at_boot
```

###### 这个函数是什么意思

`z_arm_init_arch_hw_at_boot` 是 Zephyr ARM 架构层的早期硬件初始化函数。

人话说：

```text
它不是 BK7258 专属 driver，而是 Zephyr ARM Cortex-M 通用启动准备的一部分。
```

可能涉及架构级状态，例如 FPU、异常优先级、系统控制块等，具体取决于 Kconfig。

###### 为什么现在要看它

因为它位于 `soc_reset_hook()` return 之后、设置 PSP/进入 `z_prep_c` 之前。

如果 return 后马上死在这里，说明问题还没到 kernel，也还没到 main。

###### 正常应该是什么样

```text
soc_reset_hook return
  -> 可选 z_arm_init_arch_hw_at_boot
  -> 继续执行中断屏蔽设置
```

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| PC 在 `z_arm_init_arch_hw_at_boot` 附近 | 说明已经离开 hook，这是进展 |
| IPSR 非 000 | 这个函数或其访问的系统寄存器触发异常 |
| LR 指向 reset.S 后半段 | 说明是从 reset.S 调进去的，调用链正常 |

###### 下一步怎么验证

对照 `zephyr.elf` 符号表判断 PC：

```text
PC 是否在 z_arm_init_arch_hw_at_boot 附近
LR 是否回到 reset.S 后续地址
```

本阶段只记录，不急着修。

---

##### 第 3 步：设置 `BASEPRI`，锁住一部分中断

代码：

```asm
movs.n r0, #_EXC_IRQ_DEFAULT_PRIO
msr BASEPRI, r0
```

BK7258/T5AI 是 Cortex-M33，属于 ARMv8-M Mainline，所以这里关注 `BASEPRI` 路径。

###### `BASEPRI` 是什么

`BASEPRI` 是 Cortex-M 的“按优先级屏蔽中断”的寄存器。

人话说：

```text
BASEPRI 不是总闸，而是门槛。
优先级不够高的普通 IRQ 暂时不让进。
更高优先级的异常仍可能进来。
```

###### 为什么现在要看它

Zephyr 在还没完成内核初始化前，不希望普通外设中断突然打断启动流程。

所以它会先锁住中断，等切到 main task / kernel 运行阶段再按 Zephyr 自己的规则解锁。

###### 每句是什么意思

| 指令 | 人话解释 | 影响 |
|---|---|---|
| `movs.n r0, #_EXC_IRQ_DEFAULT_PRIO` | 把默认 IRQ 优先级门槛放到 R0 | R0 = 一个优先级值 |
| `msr BASEPRI, r0` | 把 R0 写进 BASEPRI 特殊寄存器 | 低优先级 IRQ 被屏蔽 |

###### `BASEPRI` 和 `PRIMASK` 的区别

| 寄存器 | 人话比喻 | 影响 |
|---|---|---|
| `PRIMASK` | 总闸 | `1` 时普通 IRQ 全关 |
| `BASEPRI` | 门槛 | 只挡住优先级不够高的 IRQ |

当前特别要注意：

```text
bootloader 之前执行过 cpsid i，所以 PRIMASK = 01。
reset.S 设置 BASEPRI 并不等于自动清 PRIMASK。
```

也就是说，下一步实验如果看到：

```text
PRIMASK = 01
BASEPRI = 非 0
```

不要立刻判断失败。先看 PC 是否已经继续往 `z_prep_c` 走。

###### 正常应该是什么样

```text
PC 离开 soc_reset_hook
IPSR = 000
BASEPRI 被设置或处于 Zephyr 预期值
```

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| 设置 BASEPRI 后立刻异常 | 罕见，优先怀疑前后代码或异常状态，不先怀疑 BASEPRI 本身 |
| PRIMASK 仍为 1 | bootloader 遗留状态还在，后续 kernel/tick 需要专门验证 |
| BASEPRI 看不到 | 工具可能不显示，先以 PC/IPSR 为主 |

###### 下一步怎么验证

```text
regs
```

记录：

```text
PC
IPSR
PRIMASK
BASEPRI
```

判断顺序：

```text
先看有没有异常，再看 PC 到哪，再看中断屏蔽状态。
```

---

##### 第 4 步：可选 watchdog 初始化

代码：

```asm
#ifdef CONFIG_WDOG_INIT
    bl z_arm_watchdog_init
#endif
```

###### watchdog 是什么

watchdog 是看门狗。

人话说：

```text
如果系统长时间不喂狗，看门狗会认为程序卡死，然后复位芯片。
```

###### 为什么现在要看它

如果 Zephyr 配置里启用了早期 watchdog 初始化，return 后可能先走这里。

当前 BK7258 bring-up 重点不是 watchdog，所以这里只作为“可能经过的路径”记录。

###### 正常应该是什么样

如果未启用 `CONFIG_WDOG_INIT`，这段不会编进实际路径。

如果启用，应该能调用后继续往下走。

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| 周期性重启 | 可能 watchdog 没正确关闭或没喂 |
| PC 在 watchdog init 附近 | return 已成功，下一步要查 watchdog 配置 |

###### 下一步怎么验证

本阶段先不主动改 watchdog，只记录是否有复位循环。

---

##### 第 5 步：可选填充 `z_interrupt_stacks`

代码：

```asm
#ifdef CONFIG_INIT_STACKS
    ldr r0, =z_interrupt_stacks
    ldr r1, =0xaa
    ldr r2, =CONFIG_ISR_STACK_SIZE + MPU_GUARD_ALIGN_AND_SIZE
    bl arch_early_memset
#endif
```

###### `z_interrupt_stacks` 是什么

`z_interrupt_stacks` 是 Zephyr 给中断/异常准备的栈区域。

人话说：

```text
普通代码有自己的栈；中断突然进来时，Zephyr 希望它用专门的中断栈，避免把普通线程栈踩乱。
```

###### `CONFIG_INIT_STACKS` 是什么

这是 Zephyr 的调试/初始化选项。

如果打开，Zephyr 会用固定字节填充栈，例如 `0xaa`。

人话说：

```text
先把栈刷成 0xaa，后面看哪些位置被改过，就能估算栈用了多少。
```

###### 每句是什么意思

| 指令 | 人话解释 | 影响 |
|---|---|---|
| `ldr r0, =z_interrupt_stacks` | R0 = 中断栈起始地址 | 准备 memset 目标地址 |
| `ldr r1, =0xaa` | R1 = 填充值 0xaa | 准备 memset 填充值 |
| `ldr r2, =CONFIG_ISR_STACK_SIZE + MPU_GUARD_ALIGN_AND_SIZE` | R2 = 要填多少字节 | 准备 memset 长度 |
| `bl arch_early_memset` | 调用早期 memset | 把中断栈区域刷成 0xaa |

###### 正常应该是什么样

```text
如果 CONFIG_INIT_STACKS 开启，执行后 z_interrupt_stacks 一段内存会有 0xaa 痕迹。
如果没开启，这段不会执行。
```

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| memset 时 HardFault | z_interrupt_stacks 地址不在有效 SRAM，或 SRAM/链接脚本配置错 |
| R0 指向奇怪地址 | 链接符号或 SRAM region 配置需要检查 |

###### 下一步怎么验证

如果怀疑这里失败，halt 后看：

```text
PC
R0
R1
R2
IPSR
```

重点判断：

```text
R0 是否在 0x28000000..0x280A0000 SRAM 范围内。
```

---

##### 第 6 步：设置 `PSP = z_interrupt_stacks + CONFIG_ISR_STACK_SIZE`

代码：

```asm
ldr r0, =z_interrupt_stacks
ldr r1, =CONFIG_ISR_STACK_SIZE + MPU_GUARD_ALIGN_AND_SIZE
adds r0, r0, r1
msr PSP, r0
```

###### `PSP` 是什么

`PSP` 是 Process Stack Pointer，进程栈指针。

Cortex-M 有两个常见栈指针：

| 栈指针 | 全名 | 人话解释 |
|---|---|---|
| `MSP` | Main Stack Pointer | 主栈，常给异常/中断/启动早期用 |
| `PSP` | Process Stack Pointer | 进程/线程栈，Thread mode 可以切过去用 |

###### 为什么现在要看它

Zephyr 想把启动后半段的普通 C 代码切到 PSP 上跑，把 MSP 留给后续中断栈初始化。

这里容易误会：

```text
PSP 此刻被设置到 z_interrupt_stacks 顶部，并不是说“普通线程永远使用中断栈”。
这是启动早期的临时安排：系统还没创建真正线程栈，先借用这块已知合法的栈区域继续启动。
后续 Zephyr 初始化会再把 MSP/线程栈/中断栈关系整理成正式运行状态。
```

`reset.S` 文件开头注释已经说明了这个设计：

```text
希望使用 PSP，而不是继续使用 MSP。
因为后续 MSP 要被设置成唯一的 interrupt stack。
```

###### 每句是什么意思

| 指令 | 人话解释 | 影响 |
|---|---|---|
| `ldr r0, =z_interrupt_stacks` | R0 = 中断栈底部地址 | 准备计算栈顶 |
| `ldr r1, =CONFIG_ISR_STACK_SIZE + MPU_GUARD_ALIGN_AND_SIZE` | R1 = 中断栈大小加保护区大小 | 准备计算偏移 |
| `adds r0, r0, r1` | R0 = 栈底 + 大小 | R0 变成中断栈顶地址 |
| `msr PSP, r0` | 把 R0 写进 PSP | PSP 指向这个栈顶 |

注意：ARM 栈通常向低地址增长，所以“栈顶”是高地址。

###### 正常应该是什么样

下一步实验中，如果 CPU 走过这段，J-Link 应能看到：

```text
PSP 在 0x28000000..0x280A0000 SRAM 范围内
```

并且 `PSP` 通常会接近 `z_interrupt_stacks + CONFIG_ISR_STACK_SIZE`。

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| PSP = 0 | 没执行到设置 PSP，或符号/配置异常 |
| PSP 不在 SRAM | `z_interrupt_stacks` 或 SRAM 链接配置错 |
| 设置 PSP 后异常 | 后续切栈或访问栈时可能发现问题 |

###### 下一步怎么验证

```text
regs
```

记录：

```text
MSP
PSP
CONTROL
```

重点看：

```text
MSP、PSP 是否都在 0x28000000..0x280A0000。
```

---

##### 第 7 步：设置 `CONTROL.SPSEL`，让 Thread mode 使用 PSP

代码：

```asm
mrs r0, CONTROL
movs r1, #(2 | CONTROL_ARM_PAC_MASK | CONTROL_ARM_BTI_MASK)
orrs r0, r1
msr CONTROL, r0
isb
```

###### `CONTROL` 是什么

`CONTROL` 是 Cortex-M 的特殊控制寄存器。

人话说：

```text
CONTROL 决定当前 Thread mode 用哪个栈，以及一些执行状态。
```

这里最重要的是 bit 1，也就是 `SPSEL`。

| 位 | 名字 | 含义 |
|---|---|---|
| `CONTROL[1]` | `SPSEL` | `0` 用 MSP，`1` 用 PSP |

###### `SPSEL` 是什么

`SPSEL` 是 Stack Pointer Select。

人话说：

```text
它是一个“选栈开关”：普通代码接下来到底用 MSP 还是 PSP。
```

###### 为什么 return 后要设置 PSP 和 CONTROL.SPSEL

这是本阶段最关键的问题。

Zephyr 的目的不是“有栈就行”，而是要把栈职责分开：

```text
MSP：后续主要留给中断/异常使用
PSP：普通 Thread mode 代码继续往 z_prep_c / kernel 初始化走
```

如果一直用 MSP 跑普通 C 代码，会有一个风险：

```text
后续 Zephyr 想把 MSP 改成 interrupt stack 时，普通启动代码也正在用 MSP。
这样中断栈和普通代码栈的职责会混在一起。
```

所以 reset.S 做两件事：

```text
1. 先把 PSP 设置到一块合法 SRAM 栈顶。
2. 再设置 CONTROL.SPSEL，让后续 Thread mode 改用 PSP。
```

###### 每句是什么意思

| 指令 | 人话解释 | 影响 |
|---|---|---|
| `mrs r0, CONTROL` | 读取当前 CONTROL 到 R0 | R0 = 当前控制状态 |
| `movs r1, #(2 | ...)` | R1 = 要打开的 bit，其中 `2` 是 SPSEL bit | R1 bit1 = 1 |
| `orrs r0, r1` | 把 SPSEL bit 合并进 R0 | R0 的 bit1 被置 1 |
| `msr CONTROL, r0` | 写回 CONTROL | Thread mode 准备改用 PSP |
| `isb` | 指令同步屏障 | 确保后面的指令真的按新 CONTROL/栈状态执行 |

###### `isb` 是什么

`isb` 是 Instruction Synchronization Barrier，指令同步屏障。

人话说：

```text
刚改了 CPU 的控制寄存器，不能让 CPU 还按旧规则继续预取/执行后面的指令。
isb 告诉 CPU：前面的控制状态改完了，后面必须按新状态来。
```

###### 正常应该是什么样

执行后：

```text
CONTROL bit1 = 1
Thread mode 使用 PSP
IPSR 仍为 000
```

如果 J-Link 显示 CONTROL，可能看到：

```text
CONTROL = 0x00000002
```

实际值也可能包含 PAC/BTI/FPU 等其它 bit，所以不要只要求完全等于 2，重点看：

```text
CONTROL & 0x2 != 0
```

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| CONTROL bit1 仍为 0 | 可能没执行到切 PSP，或写 CONTROL 失败 |
| CONTROL bit1 为 1 但 PSP 非法 | 后续 C 代码很可能栈异常 |
| `msr CONTROL` 后异常 | 权限/安全状态或栈状态需要查 |

###### 下一步怎么验证

记录：

```text
MSP
PSP
CONTROL
IPSR
PC
```

判断：

```text
CONTROL bit1 是否为 1
PSP 是否在 SRAM
IPSR 是否仍为 000
```

---

##### 第 8 步：调用 `z_prep_c`

代码：

```asm
bl z_prep_c
```

###### `z_prep_c` 是什么

`z_prep_c` 是 Zephyr ARM Cortex-M 从 reset 汇编进入 C 初始化流程的入口。

源码位置：

```text
/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/prep_c.c
```

当前代码入口：

```c
FUNC_NORETURN void z_prep_c(void)
{
    soc_prep_hook();
    relocate_vector_table();
    arch_bss_zero();
    arch_data_copy();
#if defined(CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER)
    z_soc_irq_init();
#else
    z_arm_interrupt_init();
#endif
    z_cstart();
    CODE_UNREACHABLE;
}
```

人话说：

```text
reset.S 负责把 CPU 最底层状态准备好；
z_prep_c 开始做 C 世界的准备，例如清 bss、复制 data、初始化中断，然后进入 Zephyr C 启动。
```

###### 为什么现在要看它

因为下一步实验的第一个大目标不是“一定看到完整 hello_world”，而是证明：

```text
soc_reset_hook return 后，CPU 能离开 reset.S 并进入 z_prep_c 或其后续路径。
```

###### `bl z_prep_c` 为什么用 `bl`

`bl` 是 Branch with Link。

人话说：

```text
它能跳到比较远的函数地址，并把返回地址放进 LR。
```

虽然 `z_prep_c` 标记为 `FUNC_NORETURN`，理论上不会返回，但 `bl` 是跨平台安全的调用方式。

###### 正常应该是什么样

如果下一步实验成功，可能看到：

```text
PC 在 z_prep_c 附近
或 PC 已经进入 arch_bss_zero / arch_data_copy / z_arm_interrupt_init / z_cstart 等后续函数
IPSR = 000
VTOR = 0x02010000 或 Zephyr 后续 relocate 后的预期值
MSP/PSP 在 SRAM
```

###### 如果不正常说明什么

| 现象 | 说明 |
|---|---|
| PC 到 `z_prep_c` 附近后异常 | 进入 C 初始化了，下一阶段查 `prep_c.c` |
| 死在 `arch_bss_zero` | BSS 段地址/长度或 SRAM 配置可能错 |
| 死在 `arch_data_copy` | data load/run 地址可能错 |
| 死在 `z_arm_interrupt_init` | 中断控制器/vector/优先级配置可能错 |
| 能到 `z_cstart` 但没 main | kernel init 或线程切换阶段再查 |

###### 下一步怎么验证

下一步实验后，优先用符号表判断 PC：

```text
PC 是否 >= z_prep_c 地址
PC 是否落在 prep_c.c 后续函数附近
```

如果只有寄存器现场，也按这个顺序判断：

```text
1. IPSR 是否为 000
2. PC 是否离开 soc_reset_hook
3. CONTROL.SPSEL 是否为 1
4. PSP 是否合法
5. PC 是否到 z_prep_c 或后续 C 初始化
```

---

##### 本小节阶段图

```text
当前已验证：

BootROM
  -> custom bootloader
      -> Zephyr z_arm_reset
          -> MSP = z_main_stack + CONFIG_MAIN_STACK_SIZE
          -> soc_reset_hook 打印 R
          -> while(1)

下一步要验证：

BootROM
  -> custom bootloader
      -> Zephyr z_arm_reset
          -> MSP = z_main_stack + CONFIG_MAIN_STACK_SIZE
          -> soc_reset_hook 打印 R/P 后 return
          -> 可选关闭 MPU / arch hw init / watchdog
          -> BASEPRI 锁中断门槛
          -> PSP = z_interrupt_stacks + CONFIG_ISR_STACK_SIZE
          -> CONTROL.SPSEL = 1
          -> z_prep_c
          -> prep_c.c 后续 C 初始化
```

##### 本小节最小成功标准

下一步实践不要求一次跑完整 Zephyr，只要求至少证明：

```text
1. 串口能看到 R，说明仍进入 soc_reset_hook。
2. 串口能看到 return 前标记 P，说明 hook 没卡在 while(1)。
3. J-Link halt 后 PC 不在 soc_reset_hook 的死循环。
4. IPSR = 000，没有进入异常。
5. MSP/PSP 都在 0x28000000..0x280A0000。
6. 如果已经执行到切栈后，CONTROL bit1 应为 1。
7. 更进一步：PC 到 z_prep_c 或 prep_c.c 后续函数。
```

---

#### 13.11.10 下一步实践规划：让 `soc_reset_hook()` return

> 这里是实践指导，不在本轮直接改代码。

##### 目标

把当前链路从：

```text
Zephyr reset.S -> soc_reset_hook() -> while(1)
```

推进到：

```text
Zephyr reset.S -> soc_reset_hook() -> return -> reset.S 后半段 -> z_prep_c -> main 或更后续位置
```

##### 推荐最小改动

只改一个变量：

```text
把 soc_reset_hook() 里的 while(1) 临时去掉或改成可 return。
```

不要同时改：

```text
不要改 linker
不要改 app magic
不要改 bootloader
不要改 PRIMASK
不要加完整 UART driver
不要启用一堆 Zephyr 外设
```

原因：

```text
当前只想验证“R 后面能不能继续走”。
一次只改一个变量，失败后才知道是谁导致的。
```

##### 建议串口标记

下一步可以保留 `R`，并在 return 前再打一字符：

```text
R   已进入 soc_reset_hook
P   准备 return，继续 Zephyr reset.S
```

如果后续能到 `main()`，再在 `main()` 打印：

```text
M   hello_world/main 已执行
```

期望串口可能是：

```text
BL
APP?
OK
JMP
RP
M
```

如果 `main()` 还没有 UART 初始化，`M` 可以继续用 UART1 FIFO 轮询写，不依赖 Zephyr console driver。

##### J-Link 验证步骤

烧录后按顺序看：

```text
halt
regs
mem32 0xE000ED08,1
mem32 0x02010000,2
mem8  0x02010100,8
```

记录：

```text
PC
LR
MSP
PSP
CONTROL
IPSR
PRIMASK
BASEPRI
VTOR
```

##### 成功标准

最小成功不是“一定看到 hello_world 完整日志”，而是至少满足：

```text
1. 串口看到 R，说明仍能进入 soc_reset_hook
2. 串口看到 P，说明 hook 没卡死，准备 return
3. halt 后 PC 不再停在 soc_reset_hook 的 while(1)
4. IPSR = 000，没有进入异常
5. VTOR = 0x02010000
6. MSP/PSP 都在 0x28000000..0x280A0000
```

更进一步的成功是：

```text
PC 到 z_prep_c 或后续 Zephyr C 初始化路径
```

最终阶段成功才是：

```text
main() 执行，并能打印 M/hello_world
```

##### 失败后怎么看

| 现象 | 优先判断 | 怎么看 |
|---|---|---|
| 仍只看到 `R` | `while(1)` 可能还在，或没有重新烧录新 app | 查反汇编/确认烧录文件时间，halt 看 PC |
| 看到 `RP` 后死 | return 后的 reset.S 后半段或架构初始化异常 | `regs` 看 PC/IPSR/LR |
| `IPSR != 000` | 进入异常 | 看异常号；再看 VTOR 和异常 handler 地址 |
| `PC` 到奇怪地址 | 链接地址、函数返回地址或异常向量可能错 | 对照 `zephyr.elf` 符号表 |
| `MSP/PSP` 不在 SRAM | 栈配置或链接符号错 | 看 `z_main_stack`、`z_interrupt_stacks` 地址 |
| `PRIMASK=1` 且 main 后无 tick | 中断仍被 bootloader 关闭 | 后续专门查 Zephyr 何处清 PRIMASK/启用 IRQ |
| `BASEPRI` 非 0 | Zephyr 可能正处于中断锁定阶段 | 先结合 PC 判断是否正常临界区 |

##### 重要提醒

`PRIMASK=01` 是后续风险点，但下一步不要把所有问题都归因于它。

判断顺序应该是：

```text
1. 先看 PC 有没有离开 soc_reset_hook
2. 再看 IPSR 有没有异常
3. 再看 MSP/PSP 是否合法
4. 再看 VTOR 是否正确
5. 最后分析 PRIMASK/BASEPRI 是否影响 kernel tick
```

这样不会把“没 return”“异常”“栈错”“中断没开”混在一起。

---

### 13.12 实测：`soc_reset_hook()` return 后进入 `hello_world` 并看到 `tick`

> 本节记录 2026-07-01 的阶段性成功实验。
>
> 本次实验目标是验证：去掉 `soc_reset_hook()` 的死循环后，Zephyr 是否能继续执行 `reset.S` 后半段，并进入后续 C 初始化 / `main()`。

#### 13.12.1 本次唯一变量

本次只改一个变量：

```text
让 soc_reset_hook() 在打印早期标记后 return。
```

也就是把原来的：

```text
soc_reset_hook()
  -> 打印 R
  -> while(1)
```

推进为：

```text
soc_reset_hook()
  -> 打印 R
  -> 打印 P
  -> return
```

其中：

| 标记 | 含义 |
|---|---|
| `R` | 已经进入 Zephyr `soc_reset_hook()` |
| `P` | 准备从 `soc_reset_hook()` return，继续执行 `reset.S` 后半段 |

本次没有同时修改：

```text
bootloader
reset.S
linker
app magic
PRIMASK
UART driver
devicetree
Kconfig
```

这样可以保证实验结论只对应一个问题：

```text
soc_reset_hook return 后，Zephyr 能不能继续启动。
```

---

#### 13.12.2 重新生成 app 后的 CRC-expanded 信息

本次重新构建、patch、CRC-expand 后，工具输出：

```text
BK7258 app CRC-expanded image generated:
  input:                  /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_patched.bin
  output:                 /home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_app_crc.bin
  logical_size:           0x2488
  physical_size:          0x26ea
  app_burn_offset:        0x11000
  magic_logical_offset:   0x100
  magic_physical_offset:  0x110
  combined_magic_offset:  0x11110
  magic:                  424b373233360000
```

这里的关键点：

```text
physical_size = 0x26ea
```

所以 Windows `bk_loader` 的 app-only 烧录长度必须使用 `0x26ea`，不是旧的 `0x26c8`。

正确格式：

```bat
bk_loader.exe download -p 7 -b 6000000 --uart-type OTHER ^
    --mainBin-multi //wsl.localhost/Ubuntu-22.04/home/lijian/project/TuyaOpen/zephyr-bk7258-port/out/zephyr_bk7258_app_crc.bin@0x11000-0x26ea ^
    --reboot 1 --fast-link 1
```

注意：

```text
@0x11000-0x26ea
```

第二个数是“长度”，不是结束地址。

---

#### 13.12.3 串口实测结果

烧录后串口输出：

```text
BL
APP?
OK
JMP
RP
>>> BK7258 Zephyr hello_world ALIVE <<<
tick
tick
tick
tick
tick
```

#### 13.12.4 这说明什么

这次输出非常关键，按阶段拆开看：

| 输出 | 所在阶段 | 说明 |
|---|---|---|
| `BL` | custom bootloader | BootROM 已经启动自制 bootloader |
| `APP?` | custom bootloader | bootloader 正在检查 app header |
| `OK` | custom bootloader | Zephyr app 的 MSP / Reset / magic 检查通过 |
| `JMP` | custom bootloader | bootloader 准备跳转 Zephyr app |
| `R` | Zephyr `soc_reset_hook()` | 已经进入 Zephyr reset 流程中的 SoC 早期 C hook |
| `P` | Zephyr `soc_reset_hook()` | hook 准备 return，不再卡死 |
| `>>> BK7258 Zephyr hello_world ALIVE <<<` | Zephyr app/main 路径 | Zephyr 已经完成足够多的启动流程，进入应用层打印 |
| `tick` | Zephyr 运行态 | 周期性逻辑已经在运行，说明系统不是只打印一次后卡死 |

这说明当前链路已经从原来的：

```text
BootROM
  -> custom bootloader
      -> Zephyr reset.S
          -> soc_reset_hook
              -> while(1)
```

推进到：

```text
BootROM
  -> custom bootloader
      -> Zephyr reset.S
          -> soc_reset_hook 打印 R/P 后 return
          -> reset.S 后半段
          -> z_prep_c
          -> Zephyr C runtime / kernel init
          -> hello_world / app code
          -> tick 周期输出
```

---

#### 13.12.5 这次成功跨过了哪些关卡

这次结果至少证明：

```text
1. custom bootloader 到 Zephyr 的跳转仍然正确。
2. Zephyr app header / magic / CRC-expanded physical app 仍然正确。
3. soc_reset_hook 能 return。
4. reset.S 后半段没有立即 HardFault。
5. PSP / CONTROL.SPSEL / z_interrupt_stacks 相关路径至少没有阻止启动。
6. z_prep_c 已经执行到足以进入后续 C 初始化。
7. hello_world/main 级别代码已经执行。
8. tick 周期输出说明系统能持续运行一段时间，不是只启动一瞬间。
```

特别注意：

```text
这次已经超过了“只验证 z_prep_c”的最低目标。
```

原最低目标只是：

```text
PC 离开 soc_reset_hook，走到 z_prep_c 或后续 C 初始化。
```

现在串口已经证明：

```text
已经进入 hello_world，并且 tick 在持续输出。
```

---

#### 13.12.6 还不能过度推断什么

虽然这是重大成功，但还不能直接说明整个 Zephyr board/SoC 适配已经完成。

当前还不能过度推断：

| 不能过度推断的点 | 原因 |
|---|---|
| Zephyr UART driver 已经正式可用 | 当前早期输出可能仍依赖轮询 FIFO 或临时路径 |
| 所有中断都正确 | tick 出现是好信号，但还需要确认中断来源、优先级、清中断逻辑 |
| system timer 已经完全符合 Zephyr upstream 要求 | 还需要查 timer driver / clock source / tick 配置 |
| PRIMASK / BASEPRI 已经完全无风险 | 需要 J-Link 或后续实验确认运行态中断屏蔽状态 |
| linker / memory layout 已经最终可上游 | 当前只是 hello_world 阶段成功，还需清理实验性 hack |

---

#### 13.12.7 J-Link 固化成功现场

串口看到 `hello_world ALIVE` 和 `tick` 后，J-Link halt 现场如下：

```text
PC = 0201016E, CycleCnt = 138C9215
R0 = 0000000A, R1 = 00000000, R2 = 45830000, R3 = 00141767
R4 = 00000000, R5 = 002DC6BF, R6 = 02011FE6, R7 = 00000000
R8 = 00000000, R9 = 00000008, R10= FFFFFFFF, R11= FFFFFFFF
R12= 28001E0C
SP(R13)= 28001D88, MSP= 280009D8, PSP= 28001D88, R14(LR) = 020119DB
XPSR = 09000000: APSR = nzcvQ, EPSR = 01000000, IPSR = 000 (NoException)
CFBP = 02000000, CONTROL = 02, FAULTMASK = 00, BASEPRI = 00, PRIMASK = 00
```

内存检查：

```text
mem32 0x02010000,2
02010000 = 2809FFFC 020106F9

mem32 0x02010100,8
02010100 = 32374B42 00003633 020108BD 020108BD
02010110 = 020108BD 020108BD 020108BD 020108BD

mem32 0xE000ED08,1
E000ED08 = 02010000
```

结合 `zephyr.map`：

```text
0x02010158 = main
0x0201016E 位于 main 内部
0x020119BE = bk_uart0_puts
0x020119DB 位于 bk_uart0_puts 返回点附近
```

##### 这个现场说明什么

| 项 | 值 | 结论 |
|---|---|---|
| `PC` | `0x0201016E` | halt 时正在 `main` 内，不在异常 handler，不在 bootloader |
| `LR` | `0x020119DB` | 最近调用/返回点在 app 打印函数附近，符合正在输出 tick |
| `IPSR` | `000` | 当前是 Thread mode，没有进入异常 |
| `CONTROL` | `0x02` | bit1 `SPSEL=1`，Thread mode 正在使用 PSP |
| `SP/PSP` | `0x28001D88` | 当前普通代码使用 PSP，且在 SRAM 内 |
| `MSP` | `0x280009D8` | MSP 也在 SRAM 内，已和当前 Thread stack 分开 |
| `PRIMASK` | `0x00` | 普通 IRQ 总闸已打开 |
| `BASEPRI` | `0x00` | 当前没有用 BASEPRI 屏蔽普通 IRQ |
| `VTOR` | `0x02010000` | 向量表仍指向 Zephyr app base |
| app header | `2809FFFC 020106F9` | app MSP / Reset_Handler 仍正确 |
| magic | `32374B42 00003633` | 小端显示，对应字节 `42 4B 37 32 33 36 00 00`，即 `BK7236\0\0` |

##### 小白解释：为什么这是非常好的现场

这次我们最担心的几个点都被排除了：

```text
1. 不是异常态：IPSR = 000。
2. 不是中断被总关：PRIMASK = 00。
3. 不是 BASEPRI 卡住普通中断：BASEPRI = 00。
4. Thread mode 已经按 Zephyr 预期使用 PSP：CONTROL = 02，SP = PSP。
5. 栈都在 SRAM：MSP / PSP 都在 0x28000000..0x280A0000。
6. PC 在 main 里：说明已经真正进入应用层。
7. VTOR 仍正确指向 0x02010000。
```

也就是说，本次不是“偶然打印了几个字符”，而是 Zephyr 已经进入正常 Thread mode 运行状态，并且中断屏蔽寄存器处于可继续运行的状态。

##### 当前仍需继续确认的点

虽然 `tick` 在输出，且 `PRIMASK/BASEPRI` 都已经打开，但后续仍要确认：

```text
1. tick 是 Zephyr system timer 触发，还是当前 app 里的轮询/睡眠逻辑触发。
2. 当前 UART 输出路径是正式 Zephyr console/UART driver，还是临时 FIFO/putc helper。
3. system timer、interrupt controller、clock source 是否符合 Zephyr upstream 要求。
```

---

#### 13.12.8 下一步建议

下一步不要立刻大改 driver。

建议先做“成功现场固化”：

```text
1. 用 J-Link halt 一次，记录 PC / LR / MSP / PSP / CONTROL / IPSR / PRIMASK / BASEPRI / VTOR。
2. 确认当前不是异常态：IPSR 应为 000。
3. 确认 VTOR 仍是 Zephyr app 期望值，或记录 Zephyr 是否 relocate 过 vector table。
4. 确认 MSP / PSP 都在 SRAM 范围。
5. 记录 tick 运行时 PC 落在哪个函数附近。
```

然后进入下一阶段：

```text
阶段 9.2：学习 z_prep_c / C runtime / bss / data / z_cstart。
```

因为现在已经证明 `reset.S -> z_prep_c -> main/tick` 这条线能跑，下一步应该回头学习：

```text
z_prep_c 到底做了什么，为什么它能把系统带到 hello_world。
```

---

#### 13.12.8 下一阶段成功标准

下一阶段不是再证明“能不能跑”，而是把成功路径解释清楚：

```text
1. 看懂 z_prep_c 的每一步。
2. 看懂 arch_bss_zero / arch_data_copy 对 C 程序启动的意义。
3. 看懂 z_arm_interrupt_init 或 z_soc_irq_init 的当前路径。
4. 看懂 z_cstart 如何进入 Zephyr kernel/app。
5. 确认 tick 的来源：是 Zephyr system timer，还是当前应用里的轮询/临时打印。
6. 把临时 early print 和正式 Zephyr console/UART driver 分开记录。
```

---

## 14. 已知风险

1. 当前 bootloader 还没有初始化完整 clock tree
2. 当前只验证 UART1 和 SWD，不代表所有外设可用
3. GPIO0/1 与安全/调试/板级复用可能有关，后续需要结合原理图确认
4. WDT 当前使用 key sequence 关闭/喂狗，但还未系统性验证长时间运行
5. app 跳转前可能还需要配置 cache、PPC、TrustZone、flash controller 状态
6. 如果未来 Zephyr 直接从 `0x02000000` 启动，需要承担更多原 bootloader 初始化职责
7. `PRIMASK=01` 对 app/probe 不构成问题，但后续 Zephyr kernel/scheduler 需要重点验证中断何时打开

---

## 15. 重要经验

- 不要只看 SDK 宏名判断 UART 引脚，必须用现场 golden dump 验证
- UART FIFO empty 不代表已经出脚，可能是 pinmux/pad 没配好
- GPIO cfg 的 `0x70` 和 `0x78` 差一位就可能完全无输出
- 把所有 vector 都指向 reset handler 会掩盖 NMI/HardFault
- WDT 不能想当然写 0，要按硬件 key sequence
- BootROM 校验的是 CRC-expanded physical flash，但 CPU 看到的是 decoded logical XIP 视图
- 自制 bootloader 要一步一步做：先打印，再跳 app，再补完整初始化
- Zephyr bring-up 也要一步一步做：先入口探针，再 C runtime，再 kernel，不要直接跑完整系统
