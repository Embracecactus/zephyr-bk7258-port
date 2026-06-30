# BK7236/T5AI 自制 Bootloader 实战记录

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

BK7236/T5AI flash 镜像不是普通 raw binary。代码区使用 Beken CRC-expanded 格式：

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

### 12.5 文档版伪代码

先用伪代码理解，不要急着写汇编：

```c
#define APP_BASE   0x02010000
#define APP_MAGIC  0x02010100
#define SCB_VTOR   0xE000ED08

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

if (magic != "BK7236\0\0") {
    print("BAD\r\n");
    while (1) {}
}

print("OK\r\n");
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

#### 设置 VTOR

```asm
ldr  r0, =0xE000ED08
ldr  r1, =0x02010000
str  r1, [r0]
```

解释：

- `0xE000ED08` 是 CPU 内部寄存器 VTOR
- 写入 app base 后，异常向量切到 app

#### 设置 MSP

```asm
msr  msp, r6
```

解释：

- 把 app 要求的栈顶写进 MSP
- 这一步之后 bootloader 自己原来的栈就不再使用

#### 跳转 app

```asm
bx   r7
```

解释：

- `bx` 跳到 `r7` 指向的函数
- `r7` bit0 必须是 1，表示 Thumb state

---

### 12.7 强烈建议的实践顺序

#### 实践 A：只检查，不跳转

目标：确认 bootloader 能读到 app header。

行为：

```text
BL
APP?
OK
```

如果 app 不合法：

```text
BL
APP?
BAD
```

这一步不要写 VTOR/MSP/BX。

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

#### 实践 C：真正跳转

只有 A/B 都确认后，再加：

```asm
str  r1, [VTOR]
msr  msp, r6
bx   r7
```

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

## 13. 已知风险

1. 当前 bootloader 还没有初始化完整 clock tree
2. 当前只验证 UART1 和 SWD，不代表所有外设可用
3. GPIO0/1 与安全/调试/板级复用可能有关，后续需要结合原理图确认
4. WDT 当前使用 key sequence 关闭/喂狗，但还未系统性验证长时间运行
5. app 跳转前可能还需要配置 cache、PPC、TrustZone、flash controller 状态
6. 如果未来 Zephyr 直接从 `0x02000000` 启动，需要承担更多原 bootloader 初始化职责

---

## 14. 重要经验

- 不要只看 SDK 宏名判断 UART 引脚，必须用现场 golden dump 验证
- UART FIFO empty 不代表已经出脚，可能是 pinmux/pad 没配好
- GPIO cfg 的 `0x70` 和 `0x78` 差一位就可能完全无输出
- 把所有 vector 都指向 reset handler 会掩盖 NMI/HardFault
- WDT 不能想当然写 0，要按硬件 key sequence
- BootROM 校验的是 CRC-expanded physical flash，但 CPU 看到的是 decoded logical XIP 视图
- 自制 bootloader 要一步一步做：先打印，再跳 app，再补完整初始化
