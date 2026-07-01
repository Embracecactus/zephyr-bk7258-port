# BK7258/T5AI Zephyr 适配学习提示词手册

> 目的：按 BK7258/T5AI Zephyr 适配的真实历史阶段，保存每一阶段“怎么问、怎么学、怎么验证、怎么沉淀文档”的提示词。
>
> 使用方式：优先从 `H. 真实历史阶段提示词总览` 找当前阶段，复制对应提示词，补充当前串口/J-Link 现场和文件路径，再交给 AI 继续带学。

---

## 0. 总原则

### 0.1 学习目标

当前目标不是让 AI 直接“帮我修好”，而是：

```text
一步一步看懂 Zephyr 启动链路、每段代码、每个寄存器、每次实验结果。
```

每一阶段都要弄清楚：

1. 这一阶段在 Zephyr 启动流程中的位置。
2. 相关代码在哪里。
3. 每句话 / 每条汇编指令做什么。
4. 为什么现在需要它。
5. 正常现场应该是什么样。
6. 失败现场应该怎么看。
7. 下一步只验证什么。
8. 结论如何写入 `docs/`。

### 0.2 每次提示词都要带上的要求

以后每次学习或实践前，都建议带上这一段：

```text
我是 Zephyr / Cortex-M / BootROM / 汇编 / CPU 寄存器小白。

请按“小白学习 + 实战适配文档”的方式带我理解。

要求：
1. 不要跳步骤。
2. 不要只给结论，要解释为什么。
3. 不要直接改实践代码，除非我明确说可以。
4. 先解释整体流程，再按代码顺序逐段解释。
5. 每个专业词都按下面格式解释：
   - 这个词是什么意思
   - 为什么现在要看它
   - 正常应该是什么样
   - 如果不正常说明什么
   - 下一步怎么验证
6. 每段代码都要解释：
   - 这句代码做什么
   - 它影响哪个寄存器 / 地址 / 状态
   - 为什么现在必须做
   - 正常执行后我应该看到什么
   - 失败时该看哪些现场
7. 每一阶段最后给我：
   - 成功标准
   - 串口验证方法
   - J-Link 验证方法
   - 失败排查表
   - 下一阶段建议
8. 所有适配过程都要沉淀到 docs 里的生产文档。
```

### 0.3 后续阶段提示词瘦身规则

从阶段 9.8 起，每一阶段提示词都写入本文档，但提示词本身只保留学习和实践边界，不再写入重复的操作细节。

提示词里不要再包含：

```text
1. 下载 / 烧录工具的具体使用命令。
2. Zephyr 编译过程和完整 build 命令。
3. zephyr.map 的 grep / 搜索命令。
```

这些内容用户可以自己查看和执行。提示词只需要说明：

```text
1. 当前阶段在完整链路中的位置。
2. 当前阶段只验证什么。
3. 允许改什么、不允许改什么。
4. 成功现象应该是什么。
5. 失败时按什么方向判断。
6. 需要沉淀到哪个 docs 文件。
```

如果某阶段确实需要工具或构建命令，应写在对应生产文档的“操作说明”里，而不是写进阶段提示词正文。

---

## H. 真实历史阶段提示词总览

> 这一章按本项目真实推进历史组织提示词。
>
> 后面的章节是“按主题分类”的提示词；这一章是“按我们实际走过的路”来记录。
>
> 如果以后忘了某一阶段怎么学、怎么问、怎么验证，优先看这一章。

### H.0 历史主线图

当前 BK7258/T5AI Zephyr 适配不是一步完成的，而是按下面阶段逐步推进：

```text
阶段 0  项目背景和命名澄清
  -> T5AI 是 BK7258，启动格式 magic 仍用 BK7236

阶段 1  BootROM / Tuya bootloader 分析
  -> 看懂 BootROM、t5ai_bootloader、BK7236 magic、CRC-expanded flash

阶段 2  自制 custom bootloader 被 BootROM 启动
  -> BootROM -> custom bootloader @ 0x02000000

阶段 3  UART1 / GPIO golden state bring-up
  -> custom bootloader 能用 UART1 打印

阶段 4  custom bootloader 检查 app/probe header
  -> 读取 0x02010000 的 MSP / Reset / magic

阶段 5  custom bootloader 跳转 app/probe
  -> BootROM -> custom bootloader -> app/probe，串口看到 U1

阶段 6  Zephyr app 镜像准备
  -> zephyr.bin -> patched app -> CRC-expanded app

阶段 7  custom bootloader 跳进 Zephyr
  -> BL / APP? / OK / JMP / R

阶段 8  学习 Zephyr reset.S：从 R 到 z_prep_c
  -> 当前阶段，准备让 soc_reset_hook return

阶段 9  后续：C runtime / main / tick / driver / upstream
  -> 还没完成，后续继续沉淀
```

---

### H.1 阶段 0：项目背景和命名澄清

#### 当时要解决的问题

一开始最容易混淆的是：

```text
硬件/平台到底叫 BK7258/T5AI，还是 BK7236？
```

实测结论是：

```text
硬件/平台：T5AI / BK7258
启动格式兼容标识：BK7236
```

#### 本阶段适合使用的提示词

```text
请帮我整理 BK7258/T5AI 和 BK7236 命名关系。

我是小白，请不要直接下结论，要结合当前项目文件和实测现象解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
3. TuyaOpen 中 T5AI/bk7258 相关构建路径或文档

请解释：
1. T5AI 是什么。
2. BK7258 是什么。
3. BK7236 magic 是什么。
4. 为什么硬件是 BK7258，但 boot image 里仍看到 BK7236。
5. 哪些地方应该写 bk7258/t5ai。
6. 哪些地方必须保留 BK7236 magic。
7. 如果把 magic 改成 BK7258，会有什么风险。
8. 后续 Zephyr board/SoC 命名应该怎么做。

要求：
- 用小白能懂的话解释。
- 最后写入 docs。
- 不改代码。
```

#### 本阶段成功标准

```text
能清楚区分：
- board/SoC 命名：bk7258 / t5ai
- boot image magic：BK7236
```

---

### H.2 阶段 1：BootROM / Tuya bootloader / flash 格式分析

#### 当时要解决的问题

要先知道芯片上电后到底找什么格式的镜像，否则 Zephyr app 即使编出来也不能启动。

本阶段关注：

```text
BootROM -> bootloader 区域 -> magic -> CRC-expanded flash -> app 区域
```

#### 本阶段适合使用的提示词

```text
请带我学习 BK7258/T5AI 的 BootROM 和启动镜像格式。

我是 BootROM 和 flash 格式小白，请一步一步解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

目标：
看懂 BootROM 为什么能启动 Tuya bootloader，以及后续为什么我们能替换成 custom bootloader。

请解释：
1. BootROM 是什么，上电后负责什么。
2. t5ai_bootloader 是什么。
3. bootloader magic `BK7236\x10\x00` 是什么。
4. app magic `BK7236\0\0` 是什么。
5. logical 地址和 physical flash offset 有什么区别。
6. Beken `32-byte data + 2-byte CRC` 是什么。
7. 为什么 logical `0x10000` 对应 physical `0x11000`。
8. 为什么 CPU 看到的是 `0x02010000`，烧录工具写的是 `0x11000`。
9. 如果 magic、CRC 或 offset 错，会分别出现什么现象。

要求：
- 每个专业词按“小白五问”解释。
- 给出一张 BootROM 到 app 的流程图。
- 给出 J-Link 验证命令。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
能解释清楚：
logical 0x02010000 是 CPU 视角；
physical 0x11000 是烧录视角；
两者通过 32+2 CRC-expanded 格式对应。
```

---

### H.3 阶段 2：自制 custom bootloader 被 BootROM 启动

#### 当时要解决的问题

证明可以不依赖 Tuya bootloader，本项目可以让 BootROM 直接启动自制最小 bootloader。

本阶段链路：

```text
BootROM -> custom bootloader @ 0x02000000
```

#### 本阶段适合使用的提示词

```text
请带我学习自制 custom bootloader 如何被 BootROM 启动。

我是汇编和启动镜像小白，请从 vector table 开始解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.S
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.ld
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk7236_pack_min_bootloader.py

请解释：
1. custom bootloader 为什么链接到 `0x02000000`。
2. vector table 第一个 word 为什么是 initial MSP。
3. vector table 第二个 word 为什么是 reset handler。
4. reset handler 地址为什么要带 Thumb bit。
5. bootloader magic 放在 logical offset `0x100` 是什么目的。
6. 为什么 physical magic offset 是 `0x110`。
7. packer 做了哪些检查。
8. 为什么 raw bin 不能直接烧录。
9. CRC-expanded bootloader 为什么大小是 `0x11000`。
10. 串口看到 bootloader 标记说明了什么。

要求：
- 逐段解释 bootloader 汇编。
- 每个寄存器第一次出现都解释。
- 给构建、打包、烧录、J-Link 验证步骤。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
BootROM 能启动 custom bootloader；
PC 在 0x02000000 之后；
IPSR = 000；
UART1 能打印 bootloader 标记。
```

---

### H.4 阶段 3：UART1 / GPIO golden state bring-up

#### 当时要解决的问题

bootloader 活着不等于能打印。需要找到 UART1 clock、FIFO、GPIO pinmux/pad 的正确状态。

本阶段关键发现：

```text
UART1 FIFO port = 0x4583001C
GPIO0 = 0x00000078
GPIO1 = 0x00150078
```

#### 本阶段适合使用的提示词

```text
请带我复盘 BK7258/T5AI UART1 bring-up 过程。

我是 GPIO、pinmux、UART 寄存器小白，请按 golden state 对比法解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
2. 当前 custom bootloader UART 初始化相关代码

请解释：
1. UART 控制器是什么。
2. UART FIFO port 是什么。
3. clock gate 是什么，为什么 UART 要先开 clock。
4. GPIO cfg 是什么。
5. pinmux/pad 是什么。
6. 为什么一开始看 GPIO10/11 会误导。
7. 为什么最终 UART1 打印依赖 GPIO0/1 golden state。
8. `0x70` 和 `0x78` 差一位为什么会导致无输出。
9. UART FIFO empty 不等于已经出脚是什么意思。
10. 如何用 J-Link dump GPIO/UART/SYS 寄存器判断问题。

要求：
- 用小白语言解释每个寄存器。
- 给正常 golden state。
- 给失败排查表。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
custom bootloader 能稳定通过 UART1 打印；
GPIO0/1 golden state 被记录；
后续 Zephyr reset hook 能复用 UART1 FIFO 打印早期字符。
```

---

### H.5 阶段 4：custom bootloader 只检查 app/probe header

#### 当时要解决的问题

跳 app 前不能盲跳。先证明 bootloader 能从 logical `0x02010000` 读到 app header。

本阶段链路：

```text
BootROM -> custom bootloader -> 读取 app header -> OK/BAD
```

#### 本阶段适合使用的提示词

```text
请带我学习 custom bootloader 如何检查 app/probe header。

我是 vector table、MSP、Reset_Handler、magic 小白，请逐步解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.S

当前目标：
只检查 app header，不跳转。

请解释：
1. app base `0x02010000` 是什么。
2. `0x02010000` 的第一个 word 为什么是 MSP。
3. `0x02010004` 的第二个 word 为什么是 Reset_Handler。
4. Reset_Handler 最低位为什么必须是 1。
5. app magic 为什么在 `0x02010100`。
6. `BK7236\0\0` 用十六进制怎么看。
7. 为什么用两个 32-bit word 检查 magic。
8. 为什么 OK 后要死循环，不直接跳。
9. J-Link halt 后为什么要保留 R6/R7。
10. `BAD` 后应该优先查什么。

要求：
- 逐句解释 header 检查汇编。
- 给 `BL / APP? / OK / BAD` 的含义表。
- 给 J-Link 验证命令。
- 给失败排查表。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
串口看到：
BL
APP?
OK

J-Link 看到：
R6 = app MSP
R7 = app Reset_Handler
0x02010100 = 42 4B 37 32 33 36 00 00
```

---

### H.6 阶段 5：custom bootloader 真正跳转 app/probe

#### 当时要解决的问题

验证 bootloader 能把 CPU 控制权交给 app/probe。

本阶段链路：

```text
BootROM -> custom bootloader -> app/probe @ 0x02010000
```

#### 本阶段适合使用的提示词

```text
请带我学习 custom bootloader 如何真正跳转 app/probe。

我是 VTOR、MSP、bx 指令小白，请按跳转前后 CPU 状态解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
2. custom bootloader 跳转 app 的汇编代码

当前已完成：
bootloader 可以检查 app header 并打印 OK。

本阶段目标：
理解为什么要按 `JMP -> VTOR -> MSP -> bx` 的顺序跳 app。

请解释：
1. 为什么必须先确认 app header OK。
2. 为什么跳转前要打印 JMP。
3. VTOR 是什么，为什么写 `0x02010000`。
4. `msr msp, r6` 是什么，为什么切 app MSP。
5. 为什么切 MSP 后不要再做复杂事情。
6. `bx r7` 是什么。
7. 为什么 `r7` 必须带 Thumb bit。
8. app/probe 打印 U1 说明了什么。
9. 跳转后 PC、MSP、VTOR、IPSR 正常应该是什么。
10. PRIMASK=01 为什么当前不是失败点，但后续要关注。

要求：
- 逐句解释跳转汇编。
- 给成功基线。
- 给失败排查表。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
串口看到：
BL
APP?
OK
JMP
U1
U1

J-Link 看到：
PC = 0x02010246
VTOR = 0x02010000
MSP = 0x2809F700
IPSR = 000
PRIMASK = 01
```

---

### H.7 阶段 6：Zephyr app 镜像准备和烧录

#### 当时要解决的问题

Zephyr 原始 `zephyr.bin` 不能直接作为 BK app 烧录，需要 patch header，再转成 CRC-expanded physical app。

本阶段链路：

```text
zephyr.bin
  -> zephyr_bk7258_patched.bin
      -> zephyr_bk7258_app_crc.bin
          -> burn physical 0x11000
```

#### 本阶段适合使用的提示词

```text
请带我学习 Zephyr app 镜像准备流程。

我是 binary、header、patch、CRC-expanded flash 小白，请按文件变化解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/check_bk7258_app_header.py
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk7258_crc_expand_app.py
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/02-environment.md

当前已知：
- 原始 zephyr.bin size = 0x2480
- 原始 SP = 0x28001DD8
- 原始 Reset = 0x020106F9
- 原始 magic @ 0x100 不对
- patched app SP = 0x2809FFFC
- patched magic @ 0x100 = BK7236\0\0
- CRC-expanded physical size = 0x26c8
- app burn offset = 0x11000

请解释：
1. 为什么 Zephyr 要用 Docker 构建。
2. zephyr.bin 是什么。
3. zephyr.elf / zephyr.bin / zephyr.map 分别有什么用。
4. 为什么原始 magic 不符合 BK app header。
5. 为什么要 patch SP 到 0x2809FFFC。
6. Reset `0x020106F9` 为什么是合法 Zephyr 入口。
7. 为什么 patch 后还要 CRC-expand。
8. physical size `0x26c8` 怎么来。
9. `--mainBin-multi 文件@起始地址-长度` 怎么理解。
10. 为什么 app-only 烧录用 `0x11000-0x26c8`。

要求：
- 给 host 文件级检查。
- 给烧录后 J-Link 检查。
- 给失败排查表。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
check_bk7258_app_header.py 全 True；
CRC-expanded app 生成成功；
烧录后 bootloader 能对 Zephyr app 打印 OK。
```

---

### H.8 阶段 7：custom bootloader 跳进 Zephyr，看到 `R`

#### 当时要解决的问题

证明 custom bootloader 不只能跳手写 app/probe，也能跳进 Zephyr 构建产物。

本阶段链路：

```text
BootROM -> custom bootloader -> Zephyr image -> soc_reset_hook
```

#### 本阶段适合使用的提示词

```text
请带我分析 custom bootloader 跳进 Zephyr 后看到 R 的意义。

我是 Zephyr 启动流程小白，请结合串口和 J-Link 现场解释。

当前串口：
BL
APP?
OK
JMP
R

当前 J-Link 现场：
PC      = 02010924
R0      = 00000052
R2      = 45830000
R3      = 44010000
R5      = 02010000
R6      = 2809FFFC
R7      = 020106F9
SP/MSP  = 28001DD8
LR      = 02010703
IPSR    = 000
PRIMASK = 01
VTOR    = 02010000
Header  = 2809FFFC 020106F9
Magic   = 42 4B 37 32 33 36 00 00

请读取：
1. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
2. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

请解释：
1. `R` 来自哪里。
2. 为什么 `R` 说明已经进入 Zephyr。
3. 为什么没有进入 hello_world main 是预期行为。
4. PC=0x02010924 说明什么。
5. R0=0x52 说明什么。
6. R6/R7 说明 bootloader 读到了什么。
7. VTOR=0x02010000 为什么重要。
8. MSP=0x28001DD8 为什么不是失败。
9. PRIMASK=01 当前是否阻塞。
10. 下一步应该怎么验证到 z_prep_c。

要求：
- 小白解释。
- 每个寄存器都说明意义。
- 给成功证据和风险点。
- 给下一步最小实践方案。
- 最后写入 docs。
- 不直接改代码。
```

#### 本阶段成功标准

```text
串口看到 R；
PC 在 Zephyr soc_reset_hook 附近；
IPSR = 000；
VTOR = 0x02010000；
MSP 已切到 Zephyr z_main_stack。
```

---

### H.9 阶段 8：学习 Zephyr `reset.S`：从 `R` 到 `z_prep_c`

#### 当前要解决的问题

现在 `soc_reset_hook()` 里故意死循环。下一步要先看懂：如果它 return，`reset.S` 后半段会继续做什么。

本阶段链路：

```text
z_arm_reset
  -> set MSP = z_main_stack + CONFIG_MAIN_STACK_SIZE
  -> soc_reset_hook 打印 R
  -> soc_reset_hook return
  -> BASEPRI / PSP / CONTROL
  -> z_prep_c
```

#### 本阶段适合使用的提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习。

我是小白，请不要跳步骤。

当前状态：
custom bootloader 已经能跳进 Zephyr，串口看到：
BL
APP?
OK
JMP
R

R 来自 soc_reset_hook()。
现在 soc_reset_hook() 里故意 while(1)，所以还没有继续到 z_prep_c/main。

本次目标：
请带我认真学习下一步实践：让 soc_reset_hook return 后，Zephyr reset.S 后半段会继续做什么。

请读取：
1. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
2. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/13-zephyr-learning-prompts.md

要求：
1. 先不要改代码。
2. 按 reset.S 代码顺序解释 soc_reset_hook return 之后的每一步。
3. 每句汇编都要说明作用。
4. 解释 MSP、PSP、CONTROL、BASEPRI、PRIMASK、z_interrupt_stacks、z_prep_c。
5. 给我下一步最小改动方案。
6. 给串口验证标准。
7. 给 J-Link 验证命令。
8. 给失败排查表。
9. 最后只更新 docs，不改实践代码。
```

#### 本阶段成功标准

```text
不是立刻看到完整 hello_world，
而是先证明：
soc_reset_hook 能 return，PC 能离开 hook，IPSR 仍为 000，并继续走向 z_prep_c 或后续 Zephyr C 初始化。
```

#### 本阶段补充提示词：逐句学习 return 后半段

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习。

我是 Zephyr / Cortex-M / BootROM / 汇编 / CPU 寄存器小白，请不要跳步骤。

当前状态：
- custom bootloader 已经能跳进 Zephyr。
- 串口已看到 BL / APP? / OK / JMP / R。
- R 来自 soc_reset_hook()。
- startup.c 里的 soc_reset_hook() 目前故意 while(1)，所以还没有验证 return 后流程。

本次只学习，不直接改代码。

请读取：
1. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
2. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/prep_c.c
3. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

目标：
按 reset.S 代码顺序解释 soc_reset_hook return 之后到 z_prep_c 的每一步。

必须解释这些词：
1. return / bl / LR
2. MSP
3. PSP
4. CONTROL
5. SPSEL
6. BASEPRI
7. PRIMASK
8. z_interrupt_stacks
9. z_prep_c
10. ISB / DSB

请特别解释：
1. 为什么 return 后不是直接 main。
2. 为什么 reset.S 要先锁住中断门槛。
3. 为什么 Zephyr 要设置 PSP。
4. 为什么还要设置 CONTROL.SPSEL。
5. 为什么 PRIMASK=01 仍然要记录，但不能马上断定失败。
6. 如果 PC 到 z_prep_c 附近说明什么。
7. 如果 PC 到 arch_bss_zero / arch_data_copy / z_arm_interrupt_init 说明什么。

每一条汇编都按下面格式解释：
- 这句是什么意思
- 改变哪个寄存器 / 内存 / CPU 状态
- 为什么现在要做
- 正常执行后 J-Link 应该看到什么
- 如果不正常说明什么
- 下一步怎么验证

最后输出：
1. reset.S 后半段流程图
2. 串口验证标准
3. J-Link 要记录的寄存器清单
4. 失败排查表
5. 下一步最小实践方案：只让 soc_reset_hook return，不改其他变量
6. 最后写入 docs，不改实践代码
```

---

### H.10 阶段 9.1：`soc_reset_hook return` 后进入 `hello_world` / `tick`

#### 当时要解决的问题

阶段 8 的目标是：先学习 `soc_reset_hook()` return 后，`reset.S` 后半段到 `z_prep_c` 会做什么。

阶段 9.1 的实践目标是：

```text
只让 soc_reset_hook() 从 while(1) 变成可 return，验证 Zephyr 是否能继续启动。
```

#### 本阶段实测结果

本次重新生成 CRC-expanded app 后：

```text
logical_size  = 0x2488
physical_size = 0x26ea
app offset    = 0x11000
```

所以 app-only 烧录长度应使用：

```text
@0x11000-0x26ea
```

串口实测：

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

#### 本阶段结论

这说明：

```text
BootROM
  -> custom bootloader
      -> Zephyr reset.S
          -> soc_reset_hook 打印 R/P 后 return
          -> reset.S 后半段
          -> z_prep_c
          -> Zephyr C runtime / kernel init
          -> hello_world / tick
```

本阶段已经超过“只证明到 z_prep_c”的最低目标。

#### 本阶段成功标准

```text
1. 串口看到 RP。
2. 后续看到 hello_world ALIVE。
3. 后续 tick 持续输出。
4. J-Link halt 时 PC 位于 main 内。
5. IPSR = 000，没有异常。
6. CONTROL = 02，Thread mode 使用 PSP。
7. PRIMASK = 00，BASEPRI = 00，普通中断没有被总屏蔽。
8. VTOR = 0x02010000。
```

本阶段实测 J-Link 关键值：

```text
PC      = 0x0201016E  # zephyr.map 显示位于 main 内
LR      = 0x020119DB  # app 打印函数 bk_uart0_puts 返回点附近
MSP     = 0x280009D8
PSP/SP  = 0x28001D88
CONTROL = 0x02        # SPSEL=1，Thread mode 使用 PSP
IPSR    = 000         # NoException
PRIMASK = 00
BASEPRI = 00
VTOR    = 0x02010000
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| 只有 R 没有 P | hook 仍未 return，或 app 未更新 |
| 有 RP 但没有 hello_world | return 后已继续，下一步查 reset.S 后半段 / z_prep_c |
| RP 后异常 | 查 IPSR / PC / LR，判断死在 z_prep_c、bss、data、irq init 还是 z_cstart |
| tick 不持续 | 查 system timer / interrupt / PRIMASK / BASEPRI |

---

### H.11 阶段 9.2：`z_prep_c / C runtime / z_cstart / tick 来源`

#### 当时要解决的问题

阶段 9.1 已经证明 `soc_reset_hook()` 打印 `R/P` 后 return，Zephyr 可以继续进入 `hello_world ALIVE` 和 `tick`。

本阶段要避免误判：

```text
看到 tick 不等于 system timer 已正式验证；
看到串口输出不等于 Zephyr UART console driver 已正式适配。
```

本阶段学习链路：

```text
reset.S
  -> z_prep_c
      -> soc_prep_hook
      -> relocate_vector_table
      -> arch_bss_zero
      -> arch_data_copy
      -> z_arm_interrupt_init / z_soc_irq_init
      -> z_cstart
          -> kernel init
          -> main thread
              -> main()
```

本阶段文档：

```text
docs/14-z-prep-c-c-runtime-tick.md
```

#### 本阶段适合使用的提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习和文档化工作。

我是 Zephyr / Cortex-M / BootROM / 汇编 / CPU 寄存器小白，请不要跳步骤。

当前已验证：
- 串口看到 BL / APP? / OK / JMP / RP / hello_world ALIVE / tick。
- J-Link halt 时 PC 在 main 内。
- CONTROL=0x02，IPSR=000，PRIMASK=00，BASEPRI=00，VTOR=0x02010000。

本次目标：
学习并文档化 z_prep_c / C runtime / z_cstart / tick 来源。

请读取：
1. docs/13-zephyr-learning-prompts.md
2. docs/12-custom-bootloader.md
3. docs/11-bootrom-analysis.md
4. Zephyr arch/arm/core/cortex_m/reset.S
5. Zephyr arch/arm/core/cortex_m/prep_c.c
6. Zephyr kernel/init.c
7. Zephyr arch/common/init.c
8. Zephyr arch/common/xip.c
9. Zephyr samples/hello_world/src/main.c
10. Zephyr samples/hello_world/build/zephyr/zephyr.map
11. Zephyr samples/hello_world/build/zephyr/.config

请解释：
1. z_prep_c 是什么，为什么 reset.S 最后跳到它。
2. soc_prep_hook 当前是否启用。
3. relocate_vector_table 为什么让 VTOR 仍是 0x02010000。
4. arch_bss_zero 为什么要清 BSS。
5. arch_data_copy 为什么要复制 data 段。
6. 当前走 z_arm_interrupt_init 还是 z_soc_irq_init。
7. z_cstart 如何进入 kernel/main thread/main。
8. hello_world ALIVE 和 tick 的真实打印路径。
9. tick 是 system timer/k_sleep 还是 busy loop。
10. UART 输出是正式 driver 还是临时 helper。
11. 下一阶段如何最小验证 k_sleep、UART driver、interrupt、Kconfig/devicetree。

要求：
- 每个专业词按小白五问解释。
- 先用 map/config/source 解释现象。
- 给串口、J-Link、map/source 验证方法。
- 最后写入 docs，不改实践代码。
```

#### 本阶段成功标准

```text
能清楚解释：
1. Zephyr 已经走过 z_prep_c -> z_cstart -> main。
2. 当前 tick 是 main.c busy loop 打印，不是 k_sleep/system timer 证明。
3. 当前 UART 是临时寄存器 helper，不是 Zephyr console/UART driver。
4. 当前中断初始化走 z_arm_interrupt_init，不是 z_soc_irq_init。
5. 下一步最小实践应先只验证 k_sleep。
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| `RP` 后无 `hello_world` | 查 `z_prep_c` / BSS / data / `z_cstart` |
| `hello_world` 有但 `tick` 不持续 | 查 main busy loop / UART FIFO / fault |
| 改成 `k_sleep()` 后不再打印 | 查 SysTick、VTOR、中断 mask、scheduler |
| `printk()` 无输出但 helper 有输出 | 查 Zephyr UART driver / console / DTS / chosen |

---

### H.12 阶段 9.3：`k_sleep / SysTick / scheduler / idle` 最小验证

#### 当时要解决的问题

阶段 9.2 发现 `tick` 仍是 busy loop，不证明 Zephyr system timer。

本阶段只把 busy loop 延时替换为：

```c
k_sleep(K_MSEC(1000));
```

实测结论：

```text
串口 tick 持续多轮打印；
PC 可 halt 在 arch_cpu_idle()；
SysTick CTRL = 0x00000007；
VTOR = 0x02010000。
```

这说明：

```text
main thread -> k_sleep -> SysTick -> scheduler -> idle/wakeup
```

基础链路通过。

本阶段文档：

```text
docs/14-z-prep-c-c-runtime-tick.md
```

#### 本阶段成功标准

```text
1. tick 持续每秒左右打印多轮。
2. SysTick CTRL bit0/1/2 均为 1。
3. VTOR 仍为 0x02010000。
4. halt 在 arch_cpu_idle() 时 PRIMASK=01 可视为正常 idle 现场。
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| 只打印一次 tick | SysTick / scheduler 未唤醒 main thread |
| SysTick CTRL 不是 0x7 | system timer 未正确启动 |
| VTOR 不对 | exception 入口可能跳错 |
| PRIMASK=01 且 PC 不在 idle | 可能普通中断被错误屏蔽 |

---

### H.13 阶段 9.4：UART driver / Zephyr console 最小化学习

#### 当时要解决的问题

当前 UART 输出仍来自 `main.c` 临时 helper，直接写：

```text
UART1 FIFO port = 0x4583001C
```

而不是 Zephyr 标准链路：

```text
printk -> uart_console.c -> uart_poll_out -> UART driver -> BK7258 UART1 FIFO
```

本阶段先学习，不直接改实践代码。

本阶段文档：

```text
docs/15-uart-console-driver.md
```

#### 本阶段适合使用的提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习。

当前已验证：
- Zephyr 已进入 main。
- k_sleep / SysTick / scheduler / idle 基础链路通过。
- UART 输出仍是 main.c 直接写 UART1 FIFO 的临时 helper。

本次目标：
学习 Zephyr UART console 最小 bring-up，不急着改代码。

请读取：
1. docs/14-z-prep-c-c-runtime-tick.md
2. docs/15-uart-console-driver.md
3. zephyr/samples/hello_world/src/main.c
4. zephyr/boards/beken/bk7258_evb/bk7258_evb.dts
5. zephyr/samples/hello_world/build/zephyr/.config
6. zephyr/drivers/console/uart_console.c
7. zephyr/include/zephyr/drivers/uart.h
8. 一个简单 Zephyr UART driver 参考，例如 drivers/serial/uart_apbuart.c

请解释：
1. printk 到 UART 输出的完整链路。
2. Zephyr console 是什么。
3. UART driver 最小需要实现哪些 API。
4. devicetree chosen zephyr,console 的作用。
5. 为什么第一版只做 polling TX，不做 RX/IRQ/DMA/shell。
6. Kconfig / CMake / DTS / binding 分别要承担什么。
7. 如何保留 helper 做 A/B 对照。
8. 成功和失败分别怎么看。

要求：
- 每个专业词按小白五问解释。
- 先不要改代码。
- 最后给最小实践方案，并写入 docs。
```

#### 本阶段成功标准

```text
能清楚说明下一步最小实践：
1. 添加 beken,bk7258-uart binding。
2. 在 DTS 中添加 uart1 节点和 zephyr,console chosen。
3. 添加 CONFIG_UART_BK7258 并 select SERIAL_HAS_DRIVER。
4. 添加 polling-only uart_bk7258.c。
5. main.c 保留 helper，同时用 printk 做 A/B 对照。
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| helper 有输出，printk 无输出 | console/driver/DTS 链路问题 |
| map 无 uart_bk7258 | CMake/Kconfig 未接入 |
| CONFIG_UART_BK7258 不出现 | binding compatible 未匹配 |
| 卡在 poll_out | FIFO status / TX full 判断问题 |

---

### H.14 阶段 9.5：UART polling console 实践验证

#### 当时要解决的问题

阶段 9.4 已经学习清楚 UART console 最小链路，但 UART 输出仍然来自 `main.c` 临时 helper。

本阶段实践目标是打通：

```text
printk()
  -> uart_console.c
      -> uart_poll_out()
          -> uart_bk7258_poll_out()
              -> UART1 FIFO 0x4583001C
```

同时保留 helper 做 A/B 对照。

#### 本阶段实测结果

烧录后串口实测：

```text
RP*** Booting Zephyr OS build v4.3.0-2555-gc3229f04b57d ***
HELPER
PRINTK
tick
tick
tick
```

这说明：

```text
BootROM -> custom bootloader -> Zephyr reset.S -> z_cstart -> uart_console_init -> main -> printk/tick
```

已经成立。

#### 本阶段关键改动

```text
1. 添加 dts/bindings/serial/beken,bk7258-uart.yaml
2. 在 bk7258_evb.dts 添加 uart1: serial@45830000
3. 在 chosen 中添加 zephyr,console = &uart1
4. 添加 drivers/serial/Kconfig.beken，并在 drivers/serial/Kconfig rsource
5. 在 defconfig 启用 CONFIG_SERIAL / CONFIG_CONSOLE / CONFIG_UART_CONSOLE
6. 在 CMakeLists.txt 接入 uart_bk7258.c
7. 添加 polling-only uart_bk7258.c
8. main.c 保留 HELPER，再用 printk 输出 PRINTK/tick
```

#### 本阶段成功标准

```text
1. 构建通过。
2. 串口看到 Zephyr boot banner。
3. 串口看到 HELPER。
4. 串口看到 PRINTK。
5. tick 通过 printk 持续输出。
6. 不需要 RX / IRQ / DMA / shell。
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| binding 报 missing description | YAML 顶层缺少 description |
| SERIAL_HAS_DRIVER warning | CONFIG_SERIAL 没开，或 driver Kconfig 放错层级 |
| `__device_dts_ord_x` undefined | DTS chosen 找到设备，但 driver 没有 DEVICE_DT_INST_DEFINE |
| `sys_read32/sys_write32` undefined | MMIO 访问头文件没包含到实际 inline 实现 |
| HELPER 有但 PRINTK 无 | console/driver/hook 链路问题 |
| PRINTK 有但 tick 不持续 | k_sleep/SysTick/scheduler 需复查 |

本阶段文档：

```text
docs/15-uart-console-driver.md
```

---

### H.15 阶段 9.7：移除 main.c helper，验证纯 printk hello_world

#### 当时要解决的问题

阶段 9.5 已经打通 UART polling console，但 `main.c` 仍保留 `bk_uart1_puts("HELPER\n")` 做 A/B 对照。

阶段 9.7 要解决的问题是：

```text
删除 main.c 直接写 UART1 FIFO 的临时 helper，验证 Zephyr 原生 hello_world 是否仍能通过 UART console 输出。
```

本阶段只验证一件事：

```text
hello_world main()
  -> printf / printk
      -> uart_console.c
          -> uart_bk7258_poll_out()
              -> UART1 FIFO
```

#### 本阶段适合使用的提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习和文档化工作。

当前已验证：
- 阶段 9.5 已经通过 UART polling console。
- 串口已看到 RP、Zephyr boot banner、HELPER、PRINTK、tick。
- PRINTK/tick 已经走 Zephyr console -> uart_bk7258_poll_out。

本次目标：
阶段 9.7，移除 main.c 临时 helper，验证纯 Zephyr hello_world。

本阶段只允许：
1. 删除或停用 main.c 里的 bk_uart1_putc / bk_uart1_puts helper。
2. main.c 回到原生 hello_world 或只保留 printk/printf 输出。
3. 不改 UART driver。
4. 不改 DTS。
5. 不改 Kconfig。
6. 不改 CMake。
7. 不改 soc_reset_hook。
8. 不改 bootloader。
9. 不改镜像 patch / CRC-expanded 格式。
10. 不做 RX / IRQ / DMA / shell / pinctrl / clock_control。

请输出：
1. 阶段 9.7 在完整启动链路中的位置。
2. 为什么现在可以移除 helper。
3. 移除 helper 后成功和失败分别说明什么。
4. 最小代码改动清单。
5. 需要复核哪些构建产物类别，不写具体检索命令。
6. 串口成功标准。
7. J-Link 验证点。
8. 失败排查表。
9. 最后写入 docs/15-uart-console-driver.md 和 docs/13-zephyr-learning-prompts.md。

不要在提示词里写下载/烧录工具使用、完整编译命令、map 文件 grep 命令；这些我会自己看。
```

#### 本阶段实测结果

烧录后串口实测：

```text
BL
APP?
OK
JMP
RP*** Booting Zephyr OS build v4.3.0-2556-gadcd32d8e4c1 ***
Hello World! bk7258_evb/bk7258
```

#### 本阶段成功标准

```text
1. 串口看到 BL / APP? / OK / JMP / RP。
2. 串口看到 Zephyr boot banner。
3. 串口看到 Hello World! bk7258_evb/bk7258。
4. 不再看到 HELPER。
5. main.c 不再直接写 UART1 FIFO。
6. zephyr.map 中 bk_uart1_putc / bk_uart1_puts 消失。
7. UART driver / DTS / Kconfig / CMake / bootloader 均未引入新变量。
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| 仍看到 `HELPER` | 烧的不是新 app，或 helper 没删干净 |
| 有 `RP`，无 boot banner | UART console hook 或 driver device 初始化失败 |
| 有 boot banner，无 hello_world | app main 未执行或 sample 内容异常 |
| 卡在 `uart_bk7258_poll_out` | TX FIFO full 判断、UART clock 或 FIFO 状态问题 |
| `BL/APP?/BAD` | app header / CRC-expanded / 烧录 offset 问题 |

本阶段文档：

```text
docs/15-uart-console-driver.md
```

---

### H.16 下一阶段上下文清理提示词

#### 使用场景

当上下文太长、准备进入新阶段时，先复制这个提示词，让 AI 只恢复必要背景，不重新展开下载、编译、烧录、map 检索细节。

#### 推荐提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习和文档化工作。

我是 Zephyr / Cortex-M / BootROM / 汇编 / CPU 寄存器 / Zephyr driver 小白，请不要跳步骤。

本次先做上下文清理和下一阶段计划，不直接改代码。

请先读取：
1. /home/lijian/.claude/projects/-home-lijian-project-TuyaOpen/memory/MEMORY.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/13-zephyr-learning-prompts.md
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/15-uart-console-driver.md
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/14-z-prep-c-c-runtime-tick.md
5. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
6. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
7. 当前 Zephyr 的 BK7258 UART driver / DTS / Kconfig 相关文件
8. 当前 hello_world main.c

当前已验证：
- T5AI 是 BK7258，启动格式 magic 使用 BK7236 兼容字符串。
- BootROM 可以启动 custom bootloader。
- custom bootloader logical base = 0x02000000。
- app logical base = 0x02010000。
- app-only 烧录 offset = 0x11000。
- Zephyr 已经从 reset.S -> soc_reset_hook return -> z_prep_c -> z_cstart -> main。
- k_sleep / SysTick / scheduler / idle 基础链路已验证。
- UART1 TX polling console 已验证。
- 阶段 9.7 已验证原生 hello_world：
  BL
  APP?
  OK
  JMP
  RP*** Booting Zephyr OS build v4.3.0-2556-gadcd32d8e4c1 ***
  Hello World! bk7258_evb/bk7258
- 这说明 main.c 临时 helper 已移除，输出走 Zephyr console -> uart_bk7258_poll_out。

协作要求：
1. 把我当成小白。
2. 专业词先用人话解释。
3. 每一步解释为什么做、怎么验证、失败后怎么看。
4. 只按我明确允许的最小代码范围改动。
5. 不做无关格式整理。
6. 所有阶段提示词都要写入 docs/13-zephyr-learning-prompts.md。
7. 下载/烧录工具使用、完整编译过程、map 文件 grep 命令不要写进提示词；我可以自己看。

请输出：
1. 当前上下文压缩后的关键事实清单。
2. 下一阶段建议。
3. 下一阶段只验证什么。
4. 下一阶段允许改什么、不允许改什么。
5. 下一阶段成功标准和失败排查方向。
6. 需要写入 docs/13-zephyr-learning-prompts.md 的提示词草案。
```

---

### H.17 阶段 9.8：RX polling / UART IRQ 前置学习

#### 当时要解决的问题

阶段 9.7 已经验证 TX 输出链路：

```text
hello_world printf/stdout
  -> uart_console.c
      -> uart_bk7258_poll_out()
          -> UART1 FIFO
```

下一步不能直接跳到 shell 或 UART IRQ。要先理解并验证 RX polling：

```text
PC 串口发送一个字符
  -> BK7258 UART1 RX
      -> uart_bk7258_poll_in()
          -> Zephyr 应用读到这个字符
```

本阶段先学习和制定最小实践方案，不直接改代码。

#### 本阶段适合使用的提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习和文档化工作。

我是 Zephyr driver / UART / IRQ / 寄存器小白，请不要跳步骤。

当前已验证：
- 阶段 9.7 已通过原生 hello_world。
- main.c 临时 UART helper 已移除。
- Zephyr boot banner 和 Hello World 都通过 UART console 输出。
- 当前 BK7258 UART driver 只验证了 TX polling console。
- uart_bk7258_poll_out() 已可用。
- uart_bk7258_poll_in() 目前还没有真实 RX 能力。

本次目标：
阶段 9.8，学习 RX polling，并为后续 UART IRQ / console input / shell 做前置准备。

本阶段先不要改代码。

请解释：
1. RX / TX 分别是什么意思。
2. polling RX 是什么，和 TX polling 有什么不同。
3. Zephyr UART API 里 poll_in / poll_out 分别承担什么。
4. 为什么当前不能直接进入 UART IRQ / shell。
5. 要实现 BK7258 uart_bk7258_poll_in，必须先确认哪些寄存器事实。
6. 当前已知 TX 寄存器事实有哪些，RX 还缺什么。
7. RX polling 最小实践应该只验证什么。
8. 成功和失败分别说明什么。
9. 下一阶段允许改什么、不允许改什么。
10. 最后把阶段 9.8 提示词和学习结果写入 docs/13-zephyr-learning-prompts.md 和 docs/15-uart-console-driver.md。

本阶段提示词不要包含：
- 下载/烧录工具使用命令。
- 完整编译命令。
- zephyr.map grep / 检索命令。

这些操作细节我可以自己查看和执行。
```

#### 本阶段成功标准

```text
1. 能解释清楚 TX 和 RX 的区别。
2. 能解释清楚 poll_in 返回 0 和 -1 分别代表什么。
3. 能列出实现 RX polling 前必须确认的 BK7258 UART RX 寄存器事实。
4. 能说明为什么 RX polling 应该早于 UART IRQ / shell。
5. 能给出下一步最小实践边界，但不直接扩大到 IRQ / DMA / shell。
```

#### 本阶段失败排查重点

| 现象 | 优先判断 |
|---|---|
| 直接跳到 shell 方案 | 范围过大，应退回 RX polling |
| 只知道 TX full bit，不知道 RX ready/empty bit | 还不能实现 poll_in |
| TX 正常但 RX 不工作 | RX pinmux、RX enable、FIFO 状态位可能不同 |
| poll_in 一直返回 -1 | RX FIFO 状态位或输入路径未验证 |
| poll_in 读到乱码 | 波特率、RX pin、数据位或 FIFO 读法需复查 |

本阶段文档：

```text
docs/15-uart-console-driver.md
docs/13-zephyr-learning-prompts.md
```

---

### H.18 清理上下文后直接复制的阶段 9.8 提示词

#### 使用场景

执行 `/clear` 后，如果要直接进入阶段 9.8，可以复制下面完整提示词。它已经包含必要上下文和阶段目标，但不包含下载/烧录工具、完整编译命令、map grep 命令。

#### 可直接复制提示词

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习和文档化工作。

我是 Zephyr driver / UART / IRQ / 寄存器小白，请不要跳步骤。

本次先恢复上下文并进入阶段 9.8：RX polling / UART IRQ 前置学习。
先不要改代码。

请先读取：
1. /home/lijian/.claude/projects/-home-lijian-project-TuyaOpen/memory/MEMORY.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/13-zephyr-learning-prompts.md
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/15-uart-console-driver.md
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/14-z-prep-c-c-runtime-tick.md
5. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
6. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
7. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/drivers/serial/uart_bk7258.c
8. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/include/zephyr/drivers/uart.h
9. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/drivers/console/uart_console.c
10. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/boards/beken/bk7258_evb/bk7258_evb.dts
11. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/src/main.c

当前已验证：
- T5AI 是 BK7258，启动格式 magic 使用 BK7236 兼容字符串。
- BootROM 可以启动 custom bootloader。
- custom bootloader logical base = 0x02000000。
- app logical base = 0x02010000。
- app-only 烧录 offset = 0x11000。
- Zephyr 已经从 reset.S -> soc_reset_hook return -> z_prep_c -> z_cstart -> main。
- k_sleep / SysTick / scheduler / idle 基础链路已验证。
- UART1 TX polling console 已验证。
- 阶段 9.7 已验证原生 hello_world：
  BL
  APP?
  OK
  JMP
  RP*** Booting Zephyr OS build v4.3.0-2556-gadcd32d8e4c1 ***
  Hello World! bk7258_evb/bk7258
- 这说明 main.c 临时 helper 已移除，输出走 Zephyr console -> uart_bk7258_poll_out。

协作要求：
1. 把我当成小白。
2. 专业词先用人话解释：
   - 这个词是什么意思
   - 为什么现在要看它
   - 正常应该是什么样
   - 如果不正常说明什么
   - 下一步怎么验证
3. 每一步解释为什么做、怎么验证、失败后怎么看。
4. 只按我明确允许的最小代码范围改动。
5. 不做无关格式整理。
6. 所有阶段提示词都要写入 docs/13-zephyr-learning-prompts.md。
7. 下载/烧录工具使用、完整编译过程、map 文件 grep 命令不要写进提示词；我可以自己看。

本次目标：
阶段 9.8，学习 RX polling，并为后续 UART IRQ / console input / shell 做前置准备。

请解释：
1. RX / TX 分别是什么意思。
2. polling RX 是什么，和 TX polling 有什么不同。
3. Zephyr UART API 里 poll_in / poll_out 分别承担什么。
4. 为什么当前不能直接进入 UART IRQ / shell。
5. 要实现 BK7258 uart_bk7258_poll_in，必须先确认哪些寄存器事实。
6. 当前已知 TX 寄存器事实有哪些，RX 还缺什么。
7. RX polling 最小实践应该只验证什么。
8. 成功和失败分别说明什么。
9. 下一阶段允许改什么、不允许改什么。
10. 最后把阶段 9.8 提示词和学习结果写入 docs/13-zephyr-learning-prompts.md 和 docs/15-uart-console-driver.md。

注意：
不要在回答里写下载/烧录工具使用命令、完整编译命令、zephyr.map grep / 检索命令。
```

---

### H.19 后续历史阶段占位

建议后续阶段如下：

```text
阶段 9.8-A  RX polling 最小实践
阶段 9.9    UART IRQ / console input / shell 前置学习
阶段 9.9-A  UART IRQ 最小实践
阶段 9.10   Kconfig / devicetree / pinctrl / clock_control 正式化
阶段 9.11   去掉实验性 hack，准备 upstream
```

每完成一个阶段，都追加：

```text
### H.x 阶段名

#### 当时要解决的问题

#### 本阶段适合使用的提示词

#### 本阶段成功标准

#### 本阶段失败排查重点
```

---

## 1. 通用学习提示词模板

适合任何阶段使用。

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习。

我是小白，请不要跳步骤。

当前目标：
【写这次想学习或验证什么】

当前状态：
【写串口输出、J-Link 现场、已完成结果】

请读取这些文件：
1. 【文件路径 1】
2. 【文件路径 2】
3. 【文件路径 3】

要求：
1. 先不要改代码。
2. 先解释这一阶段在完整启动链路中的位置。
3. 再按代码顺序逐段解释。
4. 每个专业词都按“小白五问”解释：
   - 这个词是什么意思
   - 为什么现在要看它
   - 正常应该是什么样
   - 如果不正常说明什么
   - 下一步怎么验证
5. 每段代码都要说明：
   - 做了什么
   - 为什么做
   - 改变了哪个寄存器 / 内存 / CPU 状态
   - 正常现场是什么
   - 失败现场怎么看
6. 最后给出：
   - 本阶段成功标准
   - 串口验证标准
   - J-Link 验证命令
   - 失败排查表
   - 下一步最小实践方案
7. 最后只更新 docs，不直接改实践代码。
```

---

## 2. 阶段 A：恢复上下文

适合每次新会话开始时使用。

```text
请继续 TuyaOpen 的 BK7258/T5AI Zephyr 适配学习和文档化工作。

工作目录：
/home/lijian/project/TuyaOpen/zephyr-bk7258-port

请先读取这些文件恢复上下文：
1. /home/lijian/.claude/projects/-home-lijian-project-TuyaOpen/memory/MEMORY.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/02-environment.md
5. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
6. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S

我的协作要求：
- 把我当成汇编、BootROM、CPU 寄存器、Zephyr 启动流程的小白。
- 遇到专业词汇时，必须先用人话解释：
  1. 这个词是什么意思
  2. 为什么现在要看它
  3. 正常应该是什么样
  4. 如果不正常说明什么
  5. 下一步怎么验证
- 只生成/更新文档，不直接改实践代码，代码我自己来改。
- 每一步都要解释为什么做、怎么验证、失败后怎么看。
- 所有适配过程都要沉淀到 docs 里的生产文档。
- 最终目标是一步步完成 Zephyr 适配，并整理到可以提交上游的程度。

请先恢复上下文，然后告诉我当前最适合继续学习的下一阶段是什么。
```

---

## 3. 阶段 B：学习 BootROM / bootloader / app 跳转链路

适合复盘或学习：

```text
BootROM -> custom bootloader -> app/probe
```

提示词：

```text
请带我从小白视角复盘 BK7258/T5AI 当前启动链路。

目标：
看懂 BootROM、custom bootloader、app/probe 之间的关系。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

请解释：
1. BootROM 是什么，它在上电后做什么。
2. custom bootloader 为什么放在 logical 0x02000000。
3. app/probe 为什么放在 logical 0x02010000。
4. physical flash offset 和 logical XIP 地址有什么区别。
5. Beken 32-byte data + 2-byte CRC 是什么。
6. 为什么 app physical offset 是 0x11000，不是 0x10000。
7. bootloader magic 和 app magic 分别是什么。
8. 为什么硬件叫 BK7258/T5AI，但 magic 仍然是 BK7236。
9. bootloader 跳 app 前为什么要检查 MSP / Reset_Handler / magic。
10. 为什么跳 app 前要设置 VTOR 和 MSP。

要求：
- 每个专业词都按小白五问解释。
- 按实际已验证数据解释。
- 最后给一张启动链路图。
- 最后写入 docs。
```

---

## 4. 阶段 C：逐句学习 custom bootloader 汇编

适合看 `bk7236_min_bl.S`。

```text
请逐句带我学习 custom bootloader 汇编。

我是汇编小白，请不要跳过任何关键指令。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/bootloader/bk7236_min_bl.S
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

目标：
看懂 custom bootloader 如何完成：
BootROM -> bootloader 启动 -> UART1 打印 -> 检查 app header -> 设置 VTOR/MSP -> bx 跳 app。

请按代码顺序解释：
1. vector table
2. initial MSP
3. Reset_Handler
4. cpsid i
5. SWD/debug 打开
6. WDT key sequence
7. GPIO0/1 UART golden state
8. UART1 clock enable
9. UART1 FIFO 打印
10. 读取 app MSP / Reset_Handler / magic
11. 检查 app header
12. 写 VTOR
13. msr msp
14. bx r7
15. nmi/default handler

每条关键汇编都要解释：
- 这句是什么意思
- 哪个寄存器变了
- 为什么要这么写
- 正常现场是什么
- 如果错了会是什么现象

最后给我：
- 阶段成功标准
- J-Link 验证命令
- 失败排查表
- 文档更新内容

只写文档，不直接改代码。
```

---

## 5. 阶段 D：学习 Zephyr app header 和打包流程

适合学习 `zephyr.bin -> patched bin -> CRC-expanded app`。

```text
请带我学习 Zephyr app 从 zephyr.bin 到可烧录 BK7258 app 的完整流程。

我是小白，请按文件格式一步步解释。

请读取：
1. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/check_bk7258_app_header.py
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/tools/bk7258_crc_expand_app.py

当前已知：
- 原始 zephyr.bin size = 0x2480
- 原始 SP = 0x28001DD8
- 原始 Reset = 0x020106F9
- 原始 magic @ 0x100 不对
- patched app SP = 0x2809FFFC
- patched magic @ 0x100 = BK7236\0\0
- CRC-expanded physical size = 0x26c8
- app burn offset = 0x11000

请解释：
1. zephyr.bin 是 logical/raw app 还是 physical app。
2. 为什么要 patch SP。
3. 为什么要 patch magic。
4. patch magic 会不会覆盖 vector table 内容。
5. 为什么当前阶段可以先接受这种 patch。
6. CRC-expanded 是什么。
7. logical offset 0x100 为什么对应 physical offset 0x110。
8. 为什么 app-only 烧录 offset 是 0x11000。
9. Windows bk_loader 的 `文件@起始地址-长度` 怎么理解。
10. 如果烧错 offset，会出现什么现象。

要求：
- 用小白能懂的方式解释 binary / header / offset。
- 给文件级验证命令。
- 给板上 J-Link 验证命令。
- 给失败排查表。
- 最后写入 docs。
```

---

## 6. 阶段 E：学习 Zephyr `reset.S` 从入口到 `soc_reset_hook`

适合当前已看到 `R` 的阶段。

```text
请带我学习 Zephyr ARM Cortex-M reset.S：从 Reset_Handler 到 soc_reset_hook。

我是小白，请逐句解释，不要跳步骤。

当前现象：
custom bootloader 已经跳进 Zephyr，串口看到：
BL
APP?
OK
JMP
R

请读取：
1. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
2. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

目标：
看懂为什么能看到 R，以及 Zephyr 在调用 soc_reset_hook 前做了什么。

请解释：
1. Reset_Handler / z_arm_reset / __start 是什么关系。
2. app vector table 第二个 word 为什么是 0x020106F9。
3. 为什么真实入口是 0x020106F8。
4. reset.S 前半段做了什么。
5. 为什么 Zephyr 会把 MSP 改成 z_main_stack + CONFIG_MAIN_STACK_SIZE。
6. 为什么 MSP 从 0x2809FFFC 变成 0x28001DD8 是正常的。
7. soc_reset_hook 是什么。
8. 为什么看到 R 说明已经进入 Zephyr C 代码。
9. 当前为什么没有进入 hello_world main。
10. 当前 PRIMASK=01 是否是失败点。

要求：
- 按 reset.S 代码顺序解释。
- 每个寄存器第一次出现都解释。
- 每个专业词都按小白五问解释。
- 给 J-Link 验证标准。
- 给失败排查表。
- 最后只更新 docs，不改代码。
```

---

## 7. 阶段 F：学习 `soc_reset_hook return -> z_prep_c`

适合下一步实践前使用。

```text
请继续 BK7258/T5AI Zephyr 适配学习。

我是小白，请不要跳步骤。

当前状态：
custom bootloader 已经能跳进 Zephyr，串口看到：
BL
APP?
OK
JMP
R

R 来自 soc_reset_hook()。
现在 soc_reset_hook() 里故意 while(1)，所以还没有继续到 z_prep_c/main。

本次目标：
请带我认真学习下一步实践：让 soc_reset_hook return 后，Zephyr reset.S 后半段会继续做什么。

请读取：
1. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
2. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md

要求：
1. 先不要改代码。
2. 按 reset.S 代码顺序解释 soc_reset_hook return 之后的每一步。
3. 每句汇编都要说明作用。
4. 解释 MSP、PSP、CONTROL、BASEPRI、PRIMASK、z_interrupt_stacks、z_prep_c。
5. 给我下一步最小改动方案。
6. 给串口验证标准。
7. 给 J-Link 验证命令。
8. 给失败排查表。
9. 最后只更新 docs，不改实践代码。
```

---

## 8. 阶段 G：实验结果分析提示词

适合你手工改完代码、烧录、拿到串口和 J-Link 现场后使用。

```text
这是我刚才实验的结果，请帮我判断现在走到哪一步了。

我做的改动：
【写清楚只改了什么，比如：去掉 soc_reset_hook 的 while(1)，return 前打印 P】

串口输出：
【粘贴完整串口输出】

J-Link 现场：
PC =
LR =
MSP =
PSP =
CONTROL =
IPSR =
PRIMASK =
BASEPRI =
VTOR =
R0 =
R1 =
R2 =
R3 =
R4 =
R5 =
R6 =
R7 =

内存检查：
mem32 0x02010000,2 =
mem8  0x02010100,8 =
mem32 0xE000ED08,1 =

请按下面格式分析：
1. 当前 CPU 走到哪个阶段？
2. 哪些现象说明是成功？
3. 哪些现象是风险点？
4. 如果失败，最可能的 3 个原因是什么？
5. 下一步应该只验证什么？
6. 不要让我同时改多个东西。
7. 请把这次实验结果沉淀到 docs。
```

---

## 9. 阶段 H：逐句解释某个函数 / 汇编片段

适合单独学习一段代码。

```text
请逐句解释下面这个文件/函数，我是小白。

文件：
【文件路径】

范围：
【比如 reset.S 第 147 行到 233 行】

解释格式请固定为：

代码：
```asm
原始代码
```

解释：
1. 这句代码是什么意思？
2. CPU 执行后哪个寄存器/内存会变化？
3. 为什么 Zephyr 启动流程现在要做这件事？
4. 正常执行后 J-Link 里应该怎么看？
5. 如果这句不对，会表现成什么失败现象？

要求：
- 不要只翻译注释。
- 不要跳过汇编指令。
- 每个寄存器第一次出现都要解释。
- 每一阶段最后总结“我现在应该懂了什么”。
- 最后写入 docs。
```

---

## 10. 阶段 I：单独学习专业词

适合学习某个概念，例如 `BASEPRI`、`VTOR`、`PSP`。

```text
请用小白能听懂的方式解释【专业词】。

请按这个格式：
1. 【专业词】是什么？
2. 它解决什么问题？
3. 为什么 Zephyr 要用它？
4. 当前 BK7258/T5AI 适配阶段为什么要关注它？
5. 它在代码哪里出现？
6. J-Link 里怎么看它？
7. 正常值可能是什么？
8. 如果值不正常，可能导致什么现象？
9. 下一步怎么验证？
10. 请结合我们当前的 Zephyr 启动链路说明。
11. 最后写入 docs。
```

可替换的专业词：

```text
Reset_Handler
z_arm_reset
__start
MSP
PSP
CONTROL
VTOR
IPSR
PRIMASK
BASEPRI
HardFault
NMI
vector table
z_main_stack
z_interrupt_stacks
z_prep_c
link address
XIP
CRC-expanded flash
Kconfig
device tree
linker script
```

---

## 11. 阶段 J：学习 Zephyr Kconfig / board / SoC 配置

适合后续进入 Zephyr 正式 board/SoC 上游化时使用。

```text
请带我从小白视角学习 Zephyr Kconfig / board / SoC 配置在当前 BK7258 适配里的作用。

请读取当前 board/soc 相关文件：
1. boards/beken/bk7258_evb 下的 Kconfig / defconfig / board 文件
2. soc/beken/bk7258 下的 Kconfig / linker / startup 相关文件
3. 当前 sample 的 prj.conf

请解释：
1. Kconfig 是什么？
2. 为什么 Zephyr 不直接写死配置？
3. board Kconfig、SoC Kconfig、defconfig、prj.conf 分别是什么？
4. 当前 bk7258_evb 启用了哪些关键配置？
5. 哪些配置影响 reset.S？
6. 哪些配置影响 stack / interrupt / scheduler？
7. 哪些配置影响 UART / console？
8. 哪些配置影响 linker address？
9. 每个关键配置正常应该是什么？
10. 配错会出现什么现象？
11. 下一步怎么验证？

要求：
- 小白解释。
- 不直接改代码。
- 给验证命令。
- 给失败排查表。
- 最后写入 docs。
```

---

## 12. 阶段 K：学习 device tree

适合后续开始接 UART、timer、interrupt controller 时使用。

```text
请带我从小白视角学习 Zephyr device tree 在 BK7258/T5AI 适配里的作用。

目标：
看懂 Zephyr 如何通过 dts 描述 UART、timer、memory、flash、interrupt。

请读取：
1. boards/beken/bk7258_evb 相关 dts 文件
2. soc/beken/bk7258 相关 dtsi 文件
3. 当前 UART / timer / interrupt 相关 binding

请解释：
1. device tree 是什么？
2. 它和 Kconfig 有什么区别？
3. memory 节点如何影响链接地址和 SRAM 范围？
4. chosen 节点是什么？
5. UART 节点如何描述 base address、clock、pin、interrupt？
6. 当前 UART1 golden state 和 dts 应该如何对应？
7. timer / system clock 后续为什么关键？
8. 如果 dts 写错，会出现什么现象？
9. 如何从 build 产物验证最终 dts？
10. 下一步怎么验证？

要求：
- 不直接改代码。
- 先讲原理，再结合当前 BK7258。
- 给验证命令。
- 给失败排查表。
- 最后写入 docs。
```

---

## 13. 阶段 L：准备上游化文档 / 代码审查

适合后期整理成可提交 Zephyr upstream 的状态。

```text
请帮我从 Zephyr upstream 视角审查当前 BK7258/T5AI 适配状态。

目标：
把当前实验性 bring-up 逐步整理成可提交上游的 board/SoC 支持。

请读取：
1. docs/12-custom-bootloader.md
2. 当前 boards/beken/bk7258_evb
3. 当前 soc/beken/bk7258
4. Zephyr 上游类似 SoC/board 的实现

请分析：
1. 当前哪些内容是实验性 hack。
2. 哪些内容可以保留为正式 SoC 初始化。
3. 哪些内容不能进上游，比如临时死循环、硬编码调试打印。
4. board 命名是否合理。
5. SoC 命名是否合理。
6. Kconfig 是否符合 Zephyr 风格。
7. dts 是否符合 Zephyr 风格。
8. driver 是否应该拆分。
9. boot image 打包工具是否应放在 Zephyr 外部。
10. 上游化前还缺哪些验证。

要求：
- 不直接改代码。
- 先给审查清单。
- 再给阶段性整改计划。
- 最后写入 docs。
```

---

## 14. 每次实验记录模板

每做一次板上实验，都建议复制这个模板到提示词里。

```text
## 实验记录

### 我改了什么

【只写本次唯一变量，例如：soc_reset_hook 去掉 while(1)，return 前打印 P】

### 我没有改什么

- 没改 bootloader
- 没改 app base
- 没改 magic
- 没改 linker
- 没改 PRIMASK
- 没改 UART driver

### 构建产物

logical app:
【路径】

CRC-expanded app:
【路径】

烧录命令：
【命令】

### 串口输出

```text
【完整串口输出】
```

### J-Link 现场

```text
PC =
LR =
MSP =
PSP =
CONTROL =
IPSR =
PRIMASK =
BASEPRI =
VTOR =
R0 =
R1 =
R2 =
R3 =
R4 =
R5 =
R6 =
R7 =
```

### 内存检查

```text
mem32 0x02010000,2 =
mem8  0x02010100,8 =
mem32 0xE000ED08,1 =
```

### 请你分析

1. 当前走到哪一步？
2. 成功证据是什么？
3. 风险点是什么？
4. 如果失败，优先查什么？
5. 下一步只改什么？
6. 请写入 docs。
```

---

## 15. 不推荐的提示词

这些问法太大，容易让 AI 跳步骤：

```text
帮我适配 Zephyr
```

```text
帮我把 BK7258 跑起来
```

```text
为什么 Zephyr 不启动？
```

```text
直接修好
```

更推荐：

```text
请只分析 z_prep_c / z_cstart / main / tick 来源这一段。
不要改代码。
先结合 zephyr.map 和源码解释当前已成功现象。
最后给验证方法，并写入 docs。
```

或者：

```text
现在串口已经看到 RP、hello_world ALIVE 和 tick。
J-Link halt 时 PC 在 main 内，IPSR=000，CONTROL=02，PRIMASK=00，BASEPRI=00。
请解释这代表 Zephyr 启动到了哪一层。
下一步只学习 z_prep_c 到 main/tick 的路径。
不要直接改代码。
```

---

## 16. 当前最推荐的下一条提示词

当前阶段建议下一次清理上下文后直接复制：

```text
请继续 TuyaOpen BK7258/T5AI Zephyr 适配学习和文档化工作。

工作目录：
/home/lijian/project/TuyaOpen/zephyr-bk7258-port

我是 Zephyr / Cortex-M / BootROM / 汇编 / CPU 寄存器小白，请不要跳步骤。

协作要求：
- 遇到专业词汇，必须先用人话解释：
  1. 这个词是什么意思
  2. 为什么现在要看它
  3. 正常应该是什么样
  4. 如果不正常说明什么
  5. 下一步怎么验证
- 只生成/更新文档，不直接改实践代码，除非我明确允许。
- 每一步都要解释为什么做、怎么验证、失败后怎么看。
- 所有适配过程都要沉淀到 docs 里的生产文档。
- 提示词/学习文档要按真实历史阶段组织，而不是只按抽象主题分类。
- Zephyr 构建和工具链命令必须在 Docker 容器内运行，不要在宿主机直接跑 west / arm-zephyr-eabi-*。

请先读取这些文件恢复上下文：
1. /home/lijian/.claude/projects/-home-lijian-project-TuyaOpen/memory/MEMORY.md
2. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/13-zephyr-learning-prompts.md
3. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/12-custom-bootloader.md
4. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/11-bootrom-analysis.md
5. /home/lijian/project/TuyaOpen/zephyr-bk7258-port/docs/02-environment.md
6. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/reset.S
7. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/arch/arm/core/cortex_m/prep_c.c
8. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/soc/beken/bk7258/src/startup.c
9. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/src/main.c
10. /home/lijian/project/zephyr/mcu-zephyr-project/zephyr/samples/hello_world/build/zephyr/zephyr.map

当前最新已验证进展：
- T5AI 是 BK7258，启动格式 magic 使用 BK7236 兼容字符串。
- BootROM 可以启动 custom bootloader。
- custom bootloader logical base = 0x02000000。
- app logical base = 0x02010000。
- flash 物理格式是 Beken 32-byte data + 2-byte CRC。
- app-only 烧录 offset = 0x11000。
- custom bootloader 已经能检查 Zephyr app header，并跳转 Zephyr。
- Zephyr app header 当前仍正确：
  - 0x02010000 = 2809FFFC 020106F9
  - magic @ 0x02010100 = BK7236\0\0
- soc_reset_hook 早期探针已从 while(1) 改为打印 R/P 后 return。
- 串口已实测：
  BL
  APP?
  OK
  JMP
  RP
  >>> BK7258 Zephyr hello_world ALIVE <<<
  tick
  tick
  tick
- J-Link halt 现场已实测：
  PC      = 0x0201016E，zephyr.map 显示位于 main 内
  LR      = 0x020119DB，位于 app 打印函数 bk_uart0_puts 返回点附近
  MSP     = 0x280009D8
  PSP/SP  = 0x28001D88
  CONTROL = 0x02，说明 Thread mode 使用 PSP
  IPSR    = 000，NoException
  PRIMASK = 00
  BASEPRI = 00
  VTOR    = 0x02010000
- 这说明 Zephyr 已经从 reset.S -> soc_reset_hook return -> z_prep_c -> z_cstart -> main，并进入正常 Thread mode 运行态。

本次目标：
进入下一阶段学习，不急着改代码。
请带我学习并文档化：

主题：`z_prep_c / C runtime / z_cstart / tick 来源`。

需要回答：
1. `z_prep_c` 是什么，为什么 reset.S 最后跳到它。
2. `soc_prep_hook()` 做什么，当前 BK7258 是否有自定义实现。
3. `relocate_vector_table()` 做什么，为什么当前 VTOR 仍是 0x02010000。
4. `arch_bss_zero()` 是什么，为什么 C 程序启动前要清 BSS。
5. `arch_data_copy()` 是什么，为什么要复制 data 段。
6. 当前走的是 `z_arm_interrupt_init()` 还是 `z_soc_irq_init()`，怎么从 Kconfig / map / 源码验证。
7. `z_cstart()` 是什么，它如何进入 kernel/app/main。
8. 当前 `main.c` 里的 `hello_world ALIVE` 和 `tick` 是怎么打印出来的。
9. `tick` 是 Zephyr system timer / k_sleep 驱动的，还是 busy loop / 临时轮询打印。
10. 当前 UART 输出是正式 Zephyr console/UART driver，还是临时 putc/helper。
11. 这些结论如何影响下一阶段：UART driver、system timer、interrupt controller、Kconfig/devicetree 正式化。

要求：
- 先不要改代码。
- 先用 zephyr.map 和源码解释现象。
- 每个专业词都按“小白五问”解释。
- 每一步都给验证方法：串口怎么看、J-Link 怎么看、map/source 怎么看。
- 最后给下一阶段最小实践方案。
- 最后把学习结果写入 docs，不直接改实践代码。
```
