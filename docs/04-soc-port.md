# SoC 移植实战

> 本章节目标：让 Zephyr 能识别 **BK7258** 这颗 SoC，并能跑通最简单的 `hello_world`。
> 不涉及外设驱动（UART/SPI/I2C…），那些在 [06 章](06-peripheral-drivers.md) 处理。

---

## 0. 心智模型：Zephyr 的"三层架构"

在动手之前先建立一张图，否则之后每一步都会迷茫：

```
┌─────────────────────────────────────────────────────────┐
│  Application 层 (samples/hello_world)                   │
│  └─ 只调 Zephyr API，不关心具体芯片                       │
├─────────────────────────────────────────────────────────┤
│  Board 层 (boards/beken/bk7258_evb/)                    │
│  └─ 描述"这块板子有什么"：DTS、外设 pinmux、板级 init     │
├─────────────────────────────────────────────────────────┤
│  SoC 层 (soc/beken/bk7258/)                             │
│  └─ 描述"这颗芯片有什么"：CPU 核、中断控制器、时钟、内存   │
├─────────────────────────────────────────────────────────┤
│  Arch 层 (arch/arm/)                                    │
│  └─ Zephyr 自带，描述 Cortex-M 内核通用的启动/中断/栈     │
└─────────────────────────────────────────────────────────┘
```

**我们这一章的工作 = SoC 层 + 一个最小 Board 用于验证。**

关键认知：
- **Arch 层是 Zephyr 自带的**，Cortex-M33 的启动流程、NVIC 调用、`z_arm_irq_*`、PendSV/SVC 异常处理……这些 Zephyr 都已经写好了，我们**不要重写**它们。SoC 移植只做"芯片特有"的部分。
- **Board 是 SoC 的"实例"**。SoC 描述芯片，Board 描述板子。BK7258 这颗芯片可以做出很多板子（BK7258 EVB、BK7258 开发板 v2…），所以 SoC 和 Board 必须分开。
- **所有"自动发现"靠三个约定**：文件命名、目录结构、`*.yml` 元数据。**不要试图去 `source`/`include` 任何东西到 Zephyr 的全局文件里**——Zephyr 自己会扫描。

---

## 1. ★ bk_idk —— 硬件真相之源（**必读**）

### 1.1 为什么先讲这个？

移植 SoC 就是把"这颗芯片的真实参数"翻译成 Zephyr 看得懂的格式（Kconfig / DTS / CMake）。**参数必须有一个出处，出处就是 bk_idk**（Beken 官方 SDK）。

如果你跳过这一节直接抄网上 STM32 移植教程，会犯两个新手都会犯的错：
1. 把 Flash 地址写成 `0x0`（其实是 `0x02000000`，`0x0` 那段是 ITCM）
2. 把 SRAM 当作一块连续区域（其实是 6 个分块）

> ⚠️ **本节核心原则**：**Zephyr 配置里的每一个数字，都要能追溯到 bk_idk 的某个文件某一行**。本章节后续所有代码会在数字旁标注 `(来源: bk_idk/xxx)`，养成同样习惯，未来移植其他芯片也能少踩坑。

### 1.2 bk_idk 的关键文件速查

```
bk_idk/
├── include/soc/bk7258/                  ← SoC 头文件
│   ├── reg_base.h            ★ 内存映射 + 外设寄存器基地址（最重要）
│   ├── soc.h                            SoC 级辅助宏（REG_READ 等）
│   ├── soc_cap.h                        各外设数量、引脚数
│   ├── sys_cap.h                        系统能力
│   ├── uart_cap.h / gpio_cap.h / ...    各外设具体能力
│   └── mapping.h                        内存块映射
├── middleware/soc/bk7258/
│   ├── bk7258.defconfig      ★ 默认配置（晶振/DCO/Flash 大小等）
│   ├── bk7258_bsp.ld                    Beken 自家链接脚本（看分区用）
│   ├── interrupts.h          ★ 中断号 enum（决定 NUM_IRQS）
│   ├── interrupts.c                     中断初始化（看实现思路）
│   └── hal/                             各外设 HAL 实现
├── middleware/boards/bk7258/
│   └── partitions/partitions.h          Flash 分区表
└── components/bk_libs/bk7258/config/
    └── sdkconfig.h                      实际编译时的配置快照
```

> 💡 **本章只用 3 个文件**：`reg_base.h`、`bk7258.defconfig`、`interrupts.h`。其他文件留给 05/06 章。

### 1.3 BK7258 关键参数表（**直接对照，不要凭记忆**）

#### 内存映射（来源：`bk_idk/include/soc/bk7258/reg_base.h`）

```c
// 注意：CONFIG_SPE=1 时 SOC_ADDR_OFFSET=0，下面是 Secure world 视角的地址
// Non-Secure world 视角所有地址 + 0x10000000

#define SOC_ITCM_DATA_BASE       0x00000000    /* 指令紧耦合内存 */
#define SOC_FLASH_DATA_BASE      0x02000000  ★ /* 片内 Flash */
#define SOC_ROM_DATA_BASE        0x06000000    /* 片内 ROM */
#define SOC_DTCM_DATA_BASE       0x20000000    /* 数据紧耦合内存 */
#define SOC_SRAM0_DATA_BASE      0x28000000    /*   64 KB */
#define SOC_SRAM1_DATA_BASE      0x28010000    /*   64 KB */
#define SOC_SRAM2_DATA_BASE      0x28020000    /*  128 KB */
#define SOC_SRAM3_DATA_BASE      0x28040000    /*  128 KB */
#define SOC_SRAM4_DATA_BASE      0x28060000    /*  128 KB */
#define SOC_SRAM5_DATA_BASE      0x28080000    /*  128 KB */
                                          /*  ─────── */
                                          /*  合计 640 KB */
#define SOC_PSRAM_DATA_BASE      0x60000000    /* 外部 PSRAM (可选) */
```

> ⚠️ **新手必看的两个陷阱**：
> 1. `0x0` 不是 Flash！是 ITCM。Flash 在 `0x02000000`。
> 2. `0x20000000` 不是 SRAM！是 DTCM。SRAM 从 `0x28000000` 开始。

#### 中断（来源：`bk_idk/middleware/soc/bk7258/interrupts.h`）

```c
typedef enum {
    INT_ID_DMA0_NSEC = 0,
    INT_ID_ENC_SEC,
    INT_ID_ENC_NSEC,
    INT_ID_TIMER0,
    INT_ID_UART0,
    /* ... 共 ~63 个 INT_ID_* ... */
} IRQn_Type;

#define InterruptMAX_IRQn  64     /* 来源: interrupts.c + arch_interrupt.h */
```

→ Zephyr 的 `CONFIG_NUM_IRQS=64`（取整对齐 NVIC 向量表大小）。

#### 时钟（来源：`bk_idk/middleware/soc/bk7258/bk7258.defconfig`）

```ini
CONFIG_XTAL_FREQ_26M=y                # 外部晶振 26 MHz
CONFIG_XTAL_FREQ=26000000
CONFIG_DCO_FREQ=120000000             # DCO 120 MHz
CONFIG_CPU_DEFAULT_FREQ_60M=y         # CPU 默认 60 MHz（可配置到 120 MHz）
CONFIG_FLASH_SIZE_4M=y                # 片内 Flash 4 MB
```

→ Zephyr 的 `CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000` 用 DCO 频率。

#### CPU 特性（来源：同上）

```ini
CONFIG_SOC_ARCH="cm33"                # Cortex-M33
CONFIG_ARCH_CM33=y
CONFIG_CMSIS=y                        # 使用 CMSIS
CONFIG_SPE=1                          # 启用 Secure Partition Extension
CONFIG_CPU_CNT=3                      # 三核（CPU0 + 2 个协处理器）
```

→ Zephyr 的 Kconfig 选 `CPU_CORTEX_M33` + `CPU_HAS_FPU` + `ARMV8_M_DSP` + `ARMV8_M_SAUL`。

### 1.4 使用 bk_idk 的两种方式

bk_idk 目前在 `/home/lijian/project/TuyaOpen/bk_idk`。怎么把它接入 Zephyr 工程有**两种方案**，对应不同阶段的目标：

#### 方案 1：本地引用（**本章使用**，适合学习/调试）

**核心思路**：bk_idk 不进入 Zephyr 构建系统，只当**只读参考**。

**做法**：
- 在写 Kconfig/DTS 时，**打开 bk_idk 对应文件对照数字**
- 写注释 `(来源: bk_idk/include/soc/bk7258/reg_base.h)` 标出处
- 不在 CMake 里 `include_directories(bk_idk/...)`，因为 bk_idk 的头依赖它自己的 `sdkconfig.h`，引入会很复杂

**优点**：
- 零侵入，不动 Zephyr 仓库
- 改完就能编译，最适合学习阶段
- 不用搞清楚 bk_idk 的构建系统怎么工作

**缺点**：
- 换机器/CI 跑不动（bk_idk 路径是硬编码的）
- 寄存器位定义要在 `soc.h` 里手动抄一遍（容易抄错）
- bk_idk 版本升级了，你不会自动同步

**适用场景**：你正在做 SoC 移植（04 章），目标是**理解 Zephyr 的 SoC 抽象怎么工作**。这时不需要工程化集成，方案 1 完全够用。

---

#### 方案 2：注册成 Zephyr Module（**长期目标**，工程化标准做法）

**核心思路**：把 bk_idk 包装成一个 Zephyr Module，由 `west` 自动 clone 和管理，能 `#include <beken/...>` 直接访问。

这是 **STM32 / Nordic / Microchip / NXP 等所有 in-tree 厂商**的标准做法。看 `zephyr/west.yml` 第 257 行：

```yaml
- name: hal_stm32                              # ← ST 的 HAL 模块
  revision: 9d05ebdff47b5071fa092de243a1244e7c27f518
  path: modules/hal/stm32
```

它对应 `modules/hal/stm32/`，里面有完整的 STM32 HAL 头文件，STM32 SoC 移植可以直接 `#include <stm32l4xx.h>`。

我们要让 bk_idk 也变成这样。**4 步走**：

##### 步骤 1：Fork 或 mirror bk_idk 到自己的仓库

```bash
# 在 GitHub 上 fork（假设原仓库是 Beken/zf_bk_idk）
# 或者新建一个 mirror：
git clone https://github.com/<your-org>/bk_idk.git
cd bk_idk
git remote add upstream <bk_idk 原始地址>
```

> 💡 为什么要 fork？因为 Zephyr Module 需要锁定一个 commit hash，**你不对 bk_idk 仓库有写权限就没法定版本**。

##### 步骤 2：在 bk_idk 根目录加 `zephyr/module.yml`

```yaml
# bk_idk/zephyr/module.yml
build:
  cmake: .
  kconfig: Kconfig
```

`module.yml` 是 Zephyr Module 的入口清单：
- `cmake: .` → 告诉 Zephyr 进入这个模块时执行根目录的 `CMakeLists.txt`
- `kconfig: Kconfig` → 告诉 Zephyr 这个模块有自己的 Kconfig 入口

然后还需要：
- `bk_idk/CMakeLists.txt`：把 `include/` 暴露给 Zephyr 全局 include path
  ```cmake
  zephyr_include_directories(${ZEPHYR_BK_IDK_MODULE_DIR}/include)
  ```
- `bk_idk/Kconfig`：模块级 Kconfig 入口（可以是空壳）
  ```kconfig
  # SPDX-License-Identifier: Apache-2.0
  # bk_idk 模块入口，目前没有独立的 Kconfig 选项
  ```

> ⚠️ **bk_idk 头文件的依赖问题**：bk_idk 的 `include/soc/bk7258/soc.h` 会 `#include "sdkconfig.h"`，而 sdkconfig.h 是 bk_idk 自己的构建系统生成的。**直接 include 会让 Zephyr 编译失败**。解决方案有两个：
> - **方案 2a（轻）**：在 `module.yml` 里只暴露**不依赖 sdkconfig.h 的子集**（比如 `include/soc/bk7258/reg_base.h` 单独 copy 一份出来）
> - **方案 2b（重）**：在 bk_idk 的 fork 里把 `#include "sdkconfig.h"` 改成 Zephyr 兼容的 Kconfig 引用（`#include <zephyr/kernel.h>` 等），完整改造

新手推荐 2a，2b 是上游 PR 的目标。

##### 步骤 3：把 bk_idk 加到 `zephyr/west.yml`

打开 `/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/west.yml`，在 `projects:` 列表里加一项：

```yaml
manifest:
  # ... 已有内容 ...
  projects:
    # ... 其他模块 ...
    - name: hal_beken                          # ← 新增
      revision: <bk_idk 的某个 commit hash>
      path: modules/hal/beken
      groups:
        - hal
```

按字母序插入（west.yml 第 30 行有 `zephyr-keep-sorted` 注释要求保持排序）。

##### 步骤 4：`west update` 自动 clone

```bash
cd /workspace/zephyr-workspace
west update
```

执行后：
- bk_idk 自动 clone 到 `modules/hal/beken/`
- `west` 会校验 commit hash 一致性
- Zephyr 构建时自动 source 它的 `module.yml`

之后你的 `soc.h` 就能写：

```c
#include <soc/bk7258/reg_base.h>    /* 直接用 bk_idk 的真实地址定义 */
#include <soc/bk7258/soc.h>          /* 直接用 bk_idk 的寄存器宏 */
```

不再需要手动抄 `SOC_FLASH_DATA_BASE` 这些常量到自己的头文件里。

##### 方案 2 的优缺点

**优点**：
- 完全工程化，CI/团队协作友好
- bk_idk 升级 → 改 `revision:` 一行 → `west update` 自动同步
- 寄存器定义零重复（DRY 原则）
- 符合 Zephyr 上游规范，未来可以提交到 upstream

**缺点**：
- 需要 fork bk_idk 并维护
- bk_idk 头依赖问题需要单独处理（2a 或 2b）
- 学习曲线陡，不适合第一次移植

##### 何时切换到方案 2？

| 阶段 | 推荐方案 |
|---|---|
| 04 章 SoC 基础移植 | 方案 1 |
| 05 章 Board 移植（GPIO/pinmux） | 方案 1 |
| 06 章 外设驱动（UART/SPI/I2C）| **方案 2**（开始大量用 bk_idk 寄存器位定义时） |
| 07 章 烧写测试 | 方案 2 |
| 08 章 Upstreaming | 方案 2（必须） |

---

#### 本章选择：方案 1

接下来所有代码示例都基于方案 1：
- 数字直接写死在 DTS / Kconfig 里，注释标 bk_idk 出处
- 寄存器宏（`REG_WRITE` 等）在 `soc.h` 里手动抄一份
- 不修改 Zephyr 的 `west.yml`

---

## 2. 最终文件总览（先看整体再下手）

```
zephyr/
├── soc/beken/                           # ← 厂商（family）层
│   ├── soc.yml                          # 声明 Beken family 的 series/soc 树
│   ├── Kconfig.soc                      # 定义 SOC_FAMILY_BEKEN，rsource 子级 Kconfig.soc
│   ├── Kconfig                          # ★ 容易漏！rsource 子级 Kconfig（含 NUM_IRQS 等）
│   ├── CMakeLists.txt                   # 进入 bk7258/ 子目录
│   └── bk7258/                          # ← 具体 SoC
│       ├── Kconfig.soc                  # 定义 SOC_BK7258、SOC_SERIES_BEKEN_BK7258，select CPU 特性
│       ├── Kconfig                      # SoC 内部默认值：NUM_IRQS、时钟频率等
│       ├── CMakeLists.txt               # 把源文件编进 library，并把 soc.h 加到全局 include
│       ├── soc.h                        # ★ CMSIS 桥接：引入 core_cm33.h、定义寄存器宏
│       └── src/                         # (可选，hello_world 不需要)
│           ├── soc.c                    # SYS_INIT 钩子（早期硬件初始化占位）
│           ├── clock.c                  # 时钟初始化占位
│           └── startup.c                # 可选：覆写 z_arm_platform_init
│
└── boards/beken/bk7258_evb/             # ← 配套最小开发板（用来跑 hello_world 验证）
    ├── board.yml                        # 新 board model 的元数据
    ├── bk7258_evb.dts                   # ★ 必须放在板子根目录！不要放 dts/ 子目录
    ├── bk7258_evb_defconfig             # 板级默认 Kconfig 值
    ├── Kconfig.bk7258_evb               # 声明 BOARD_BK7258_EVB
    ├── Kconfig.defconfig                # 板级 if BOARD_BK7258_EVB 块
    └── CMakeLists.txt                   # 可以是空文件
```

> 💡 **必须 vs 可选**：
> - **必须**（缺一不编译）：`soc.yml` / 两层 `Kconfig` + `Kconfig.soc` / `CMakeLists.txt` / `soc.h` + 板子那一套
> - **可选**（hello_world 不需要）：`src/soc.c` / `src/clock.c` / `src/startup.c`
>
> `src/` 是给 06 章外设驱动用的扩展点，本章可以不创建。

---

## 3. Step 1：声明 SoC 树（`soc.yml`）

新建 `soc/beken/soc.yml`：

```yaml
# SPDX-License-Identifier: Apache-2.0

family:
  - name: beken
    series:
      - name: bk7258
        socs:
          - name: bk7258
```

**作用**：告诉 Zephyr"存在一个 Beken family，它下面有 bk7258 series，series 下有 bk7258 这颗 SoC"。
Zephyr 的构建系统读这个文件来决定要 source 哪些 Kconfig、生成哪些 `CONFIG_SOC_*` 选项。

**层级名词解释**：
- `family`（家族）= 厂商分组，比如 `st`、`nordic`、`beken`
- `series`（系列）= 同系列芯片共享架构特性，比如 STM32F4 系列、BK7258 系列
- `soc`（具体型号）= 一颗具体芯片

BK7258 只有一颗，所以 series 和 soc 都叫 `bk7258` 没问题。

---

## 4. Step 2：Kconfig 两层结构（最容易踩坑 ⚠️）

Zephyr 的 SoC Kconfig 是**两层**：family 层和 SoC 层。每层都有一对 `Kconfig` + `Kconfig.soc`，**少一个都会出问题**。

### 4.1 为什么有两个文件？

| 文件 | 何时被 source | 放什么 |
|---|---|---|
| `Kconfig.soc` | **选 SoC 之前** | 定义 `SOC_BK7258`、`SOC_SERIES_BEKEN_BK7258`、`SOC_FAMILY_BEKEN` —— 这些符号用来在 Kconfig 菜单里选芯片 |
| `Kconfig` | **选完 SoC 之后** | SoC 内部配置默认值：`NUM_IRQS`、`SYS_CLOCK_HW_CYCLES_PER_SEC` 等 |

记住一句话：**`.soc` 是身份证明，`Kconfig` 是配置内容**。

### 4.2 Family 层（`soc/beken/`）

#### `soc/beken/Kconfig.soc` —— family 身份

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config SOC_SERIES
	default "beken-bk7258" if SOC_SERIES_BEKEN_BK7258

config SOC_FAMILY_BEKEN
	bool

config SOC_FAMILY
	default "beken" if SOC_FAMILY_BEKEN

rsource "*/Kconfig.soc"
```

最后一行 `rsource "*/Kconfig.soc"` 会把 `bk7258/Kconfig.soc` 引入进来。

#### `soc/beken/Kconfig` —— family 入口（★ 容易漏！）

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if SOC_FAMILY_BEKEN

rsource "*/Kconfig"

endif # SOC_FAMILY_BEKEN
```

> ⚠️ **踩坑警告 #1**：原版文档**没有**这个文件。结果就是 `bk7258/Kconfig` 里定义的 `NUM_IRQS=64` 永远进不到最终的 `.config`，编译时链接脚本生成会报 `math cannot parse the expression: "4 * (16 + )"`（空值代入）。
> **症状识别**：看到 `4 * (16 + )` 这种空表达式的 `math` 错误，99% 是某个 `CONFIG_*` 变量没进 `.config`，去查 Kconfig 链路是否完整。

### 4.3 SoC 层（`soc/beken/bk7258/`）

#### `soc/beken/bk7258/Kconfig.soc` —— 芯片身份

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config SOC_SERIES_BEKEN_BK7258
	bool
	select ARM
	select CPU_CORTEX_M33                # 来源: bk_idk CONFIG_SOC_ARCH="cm33"
	select CPU_CORTEX_M_HAS_SYSTICK
	select CPU_HAS_FPU                   # 来源: bk_idk CMSIS + cm33 自带 FPU
	select ARMV8_M_DSP                   # 来源: M33 DSP 扩展
	select ARMV8_M_SAUL                  # 来源: bk_idk CONFIG_SPE=1 (SAU)
	select SOC_FAMILY_BEKEN
	imply XIP                            # 片内 Flash 支持 XIP

config SOC_BK7258
	bool "Beken BK7258"
	select SOC_SERIES_BEKEN_BK7258

config SOC
	default "bk7258" if SOC_BK7258
```

**`select` 是什么意思？**
- 当用户（或 board）选了 `SOC_BK7258`，会自动 `select SOC_SERIES_BEKEN_BK7258`
- `SOC_SERIES_BEKEN_BK7258` 又 select 了一堆 CPU 特性：`CPU_CORTEX_M33`、`CPU_HAS_FPU`、`ARMV8_M_DSP`…
- 这些被 select 的 Kconfig 会进一步驱动 Zephyr 编译不同的 arch 代码、链接不同的库

> 💡 `SOC_SERIES_BEKEN_BK7258` 写成 `bool`（没有提示字符串）表示是**隐藏选项**，用户不能在 menuconfig 里直接勾，只能被别的选项 select。

#### `soc/beken/bk7258/Kconfig` —— 芯片配置默认值

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if SOC_SERIES_BEKEN_BK7258

config SYS_CLOCK_HW_CYCLES_PER_SEC
	int
	default 120000000                    # 来源: bk_idk CONFIG_DCO_FREQ=120000000

config KERNEL_LOAD_PIN
	int
	default 0

config NUM_IRQS
	int
	default 64                           # 来源: bk_idk interrupts.h InterruptMAX_IRQn

endif # SOC_SERIES_BEKEN_BK7258
```

**几个要点**：
- 所有数值型 / 字符串型 `config` 必须显式写类型（`int` / `string`），不然 Zephyr 会"warning → 当 error 处理"。
- `NUM_IRQS = 64` 来自 bk_idk `interrupts.h` 的 `InterruptMAX_IRQn`，决定 Zephyr 生成的中断向量表大小。
- `if SOC_SERIES_BEKEN_BK7258` 守卫确保这些默认值只在选了 BK7258 series 时才生效。

> ⚠️ **踩坑警告 #2**：原版文档把 `KERNEL_LOAD_PIN` 写成只有 `default 0`，没写 `int`，会触发 `KERNEL_LOAD_PIN defined without a type` 错误。

---

## 5. Step 3：构建脚本 `CMakeLists.txt`

#### `soc/beken/CMakeLists.txt`

```cmake
# SPDX-License-Identifier: Apache-2.0

if(CONFIG_ARM)
  set(SOC_LINKER_SCRIPT ${ZEPHYR_BASE}/include/zephyr/arch/arm/cortex_m/scripts/linker.ld CACHE INTERNAL "SoC Linker script")
endif()

add_subdirectory(bk7258)
```

这里**关键**：我们没有自己写链接脚本，而是告诉 Zephyr 用 Cortex-M 通用的那个。存储区大小由 DTS 推导，不需要在 `MEMORY{}` 里硬编码。

#### `soc/beken/bk7258/CMakeLists.txt`

```cmake
# SPDX-License-Identifier: Apache-2.0

zephyr_library()
zephyr_library_sources(src/soc.c src/startup.c src/clock.c)

zephyr_include_directories(.)
```

**两个关键差异**（和原版文档相比）：

1. **路径要写 `src/xxx.c`**：原版写 `soc.c startup.c irq.c clock.c`，但文件实际在 `src/` 子目录，CMake 找不到会报 `Cannot find source file: soc.c`。
2. **用 `zephyr_include_directories(.)` 而不是 `zephyr_library_include_directories(.)`**：

| API | 作用范围 | 用在哪 |
|---|---|---|
| `zephyr_library_include_directories(.)` | **只**给当前 library（也就是 SoC 自己的源文件） | 私有头文件 |
| `zephyr_include_directories(.)` | **全局**，整个 Zephyr build 都能搜到 | 公开 SoC API（`soc.h` 就是） |

`soc.h` 必须全局可见——CMSIS、kernel、driver 全都 `#include <soc.h>`，所以**必须用全局版本**。

> ⚠️ **踩坑警告 #3**：用错 API 会报 `fatal error: soc.h: No such file or directory`。

> 💡 注意：原版文档列了 `irq.c`，但**我们故意不放**。原因见下面 Step 6 的说明。
>
> 💡 如果选择不要 `src/`（最小化），把 `zephyr_library_sources(...)` 那行整行删掉，只留 `zephyr_library()` 和 `zephyr_include_directories(.)` 即可，hello_world 照样编。

---

## 6. Step 4：`soc.h` —— CMSIS 桥接（**必读**）

这是新手最容易写错的文件。先看正确版本：

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef _BK7258_SOC_H_
#define _BK7258_SOC_H_

#ifndef _ASMLANGUAGE

/* 通过 Zephyr 的 CMSIS 模块拉入 Cortex-M33 内核头文件。
 * 它会自动把 __FPU_PRESENT / __MPU_PRESENT / __DSP_PRESENT /
 * __NVIC_PRIO_BITS / __VTOR_PRESENT 等宏设置成与 Kconfig 选择一致，
 * 然后 #include <core_cm33.h>，于是 SCB / NVIC_SetPriority /
 * PendSV_IRQn / __get_BASEPRI 等符号全部可用。
 */
#include <cmsis_core_m_defaults.h>

#include <zephyr/sys/util.h>

#endif /* !_ASMLANGUAGE */

/* BK7258 寄存器访问宏（沿用 bk_idk/include/soc/bk7258/soc.h 风格） */
#ifndef _ASMLANGUAGE

#define REG_WRITE(_r, _v) ({ \
	(*(volatile uint32_t *)(_r)) = (_v); \
})

#define REG_READ(_r) ({ \
	(*(volatile uint32_t *)(_r)); \
})

#define REG_GET_BIT(_r, _b) ({ \
	(*(volatile uint32_t *)(_r) & (_b)); \
})

#define REG_SET_BIT(_r, _b) ({ \
	(*(volatile uint32_t *)(_r) |= (_b)); \
})

#define REG_CLR_BIT(_r, _b) ({ \
	(*(volatile uint32_t *)(_r) &= ~(_b)); \
})

#ifndef BIT
#define BIT(i)  (1U << (i))
#endif

#ifndef BIT64
#define BIT64(i) (1ULL << (i))
#endif

#define __IRAM_SEC

#endif /* !_ASMLANGUAGE */

#endif /* _BK7258_SOC_H_ */
```

### 6.1 为什么 `soc.h` 这么重要？

Zephyr 的 arch 代码里有大量地方写 `#include <soc.h>`：
- `arch/arm/include/cortex_m/exception.h` —— 异常处理
- `arch/arm/include/aarch32/asm_inline_gcc.h` —— 中断锁
- `modules/cmis_6/cmsis_core_m.h` —— CMSIS 接口

`soc.h` 是**芯片向 Zephyr 其余代码暴露自己的窗口**。它至少要做两件事：
1. 引入 CMSIS-Core 头文件（`core_cm33.h`），这样 `SCB`、`NVIC_*`、`*_IRQn` 等符号才有定义。
2. 提供 `__FPU_PRESENT` / `__MPU_PRESENT` / `__NVIC_PRIO_BITS` 等宏，让 CMSIS 知道这颗 M33 长什么样。

### 6.2 为什么用 `cmsis_core_m_defaults.h`？

Zephyr CMSIS 模块提供一个"自动填默认值"的头文件：

```
zephyr/modules/cmis_6/cmsis_core_m_defaults.h
```

它会做这样的转换：

```c
#ifndef __FPU_PRESENT
#define __FPU_PRESENT   CONFIG_CPU_HAS_FPU     // ← 自动从 Kconfig 同步
#endif

#ifndef __MPU_PRESENT
#define __MPU_PRESENT   CONFIG_CPU_HAS_ARM_MPU
#endif

#ifndef __NVIC_PRIO_BITS
#define __NVIC_PRIO_BITS  NUM_IRQ_PRIO_BITS    // ← 自动从 DTS 同步
#endif

// ...

#if defined(CONFIG_CPU_CORTEX_M33)
#include <core_cm33.h>                         // ← 拉入 M33 内核头文件
#endif
```

只要 include 这一个文件，所有 CMSIS 必需的宏都自动配好，而且保证和 Kconfig 选择一致。

> ⚠️ **踩坑警告 #4**：原版 `soc.h` 内容是 `#include <soc.h>`（自引用空壳）。后果：
> - 编译报 `error: __FPU_PRESENT and CONFIG_CPU_HAS_FPU are not set to the same value`（CMSIS 校验失败）
> - 报 `implicit declaration of function '__get_BASEPRI'`、`SCB undeclared`、`PendSV_IRQn undeclared` 等（core_cm33.h 没被引入）
>
> 这些看似不同的错误其实是**同一根因**：`soc.h` 没 include CMSIS。

### 6.3 不要参考的"反模式"

去网上搜其他 SoC 移植，你可能会看到这种写法：

```c
// STM32 风格 —— 别抄到 BK7258
#include <stm32l0xx.h>
```

那是 ST 自己提供了完整的 HAL 头（`stm32l0xx.h` 里已经 `#include <core_cm0.h>` 并定义了所有 `__XXX_PRESENT`）。

**Beken 没有提供这样的 Zephyr-ready HAL 头**（bk_idk 的 `include/soc/bk7258/soc.h` 依赖 `sdkconfig.h`，引入会很复杂），所以我们要用 Zephyr CMSIS 模块的"通用默认值"机制：`<cmsis_core_m_defaults.h>`。

参考真实案例：`soc/microchip/mec/mec172x/soc.h` 就是这样做的。

---

## 7. Step 5：源文件（**全部可选，hello_world 不需要**）

> 💡 如果你的目标是"以最少代码跑通 hello_world"，**这一节可以完全跳过**——CMakeLists 里 `zephyr_library_sources(...)` 那行删掉，`src/` 目录不创建。

下面三个文件是给后续章节（06 外设驱动、08 PMU 等）用的扩展点，留在这里做参考：

### 7.1 `src/soc.c` —— SoC 初始化钩子

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <soc.h>

static int beken_bk7258_init(void)
{
    /* TODO: 后续添加硬件初始化 */
    return 0;
}

SYS_INIT(beken_bk7258_init, PRE_KERNEL_1, 0);
```

`SYS_INIT(..., PRE_KERNEL_1, 0)` 表示这个函数会在内核启动早期（调度器还没跑起来时）被调用。

### 7.2 `src/clock.c` —— 时钟占位

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <soc.h>

/* 来源: bk_idk middleware/soc/bk7258/bk7258.defconfig */
#define BK7258_XTAL_FREQ        26000000   /* CONFIG_XTAL_FREQ */
#define BK7258_DCO_FREQ         120000000  /* CONFIG_DCO_FREQ */
#define BK7258_CPU_DEFAULT_FREQ 120000000  /* CPU 实际跑到 120M (虽然默认 60M) */

static int beken_bk7258_clock_init(void)
{
    /* TODO: 参考 bk_idk/middleware/soc/bk7258/hal/ 中的 clk.c 实现具体寄存器配置 */
    return 0;
}

SYS_INIT(beken_bk7258_clock_init, PRE_KERNEL_1, 0);
```

### 7.3 `src/startup.c` —— 可选

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/arch/cpu.h>

/* Zephyr 提供了一个 weak 版本，覆盖它即可在 C 入口之前插入芯片特定初始化 */
void z_arm_platform_init(void)
{
    /* TODO: BK7258 早期初始化（cache、SAU、secure extension 配置等） */
}
```

### 7.4 ⚠️ 为什么**没有** `irq.c`？

原版文档写了一个 `irq.c`，里面实现了 `z_arm_interrupt_init` / `z_arm_irq_enable` / `z_arm_irq_priority_set` 等。**这些全部是 Zephyr 已经提供的**：

| 你想重写的函数 | Zephyr 实际位置 |
|---|---|
| `z_arm_interrupt_init` | `arch/arm/core/aarch32/irq_manage.c` |
| `z_arm_irq_enable/disable` | 同上 |
| `z_arm_irq_priority_set` | `arch/arm/include/aarch32/irq.h`（是个 **3 参数宏**） |
| `z_arm_irq_is_enabled` | `arch/arm/core/aarch32/irq_manage.c` |
| `z_arm_irq_lock/unlock` | `arch/arm/include/aarch32/asm_inline_gcc.h` |

重写它们至少踩三个坑：
1. `#include <zephyr/swirq.h>` —— Zephyr 没这个文件（bk_idk 也没）
2. `NVIC_SetPriorityGrouping` / `NVIC_PRIORITYGROUP_4` —— 这是 ST HAL 的扩展，不是 CMSIS 标准（bk_idk 自己用 `PRI_GOURP_BITS_7_5` 但同样非标准）
3. `z_arm_irq_priority_set(irq, prio)` —— Zephyr 的版本是 3 参数 `(irq, prio, flags)`，宏展开会报 `requires 3 arguments, but only 2 given`

**正确做法**：除非你要加 BK7258 私有的中断逻辑（比如外设 IRQ 路由表），否则**永远不要写 irq.c**。Zephyr 的 NVIC 默认实现完全够用。

---

## 8. Step 6：链接脚本 —— **不用写！**

原版文档给了一份自定义 `linkers/linker.ld`，里面写 `MEMORY { FLASH ...; SRAM ... }`。**这是错的**：

1. Zephyr 自带的 `arch/arm/cortex_m/scripts/linker.ld` 已经是 Cortex-M 通用版本，能处理所有标准 section。
2. Zephyr 的存储区**从 DTS 推导**，不需要在链接脚本里硬编码 `FLASH ORIGIN = 0x0`。
3. 自定义链接脚本里的 section 排布会和 Zephyr 期望的不一致，导致后续链接报错。

所以 `soc/beken/CMakeLists.txt` 里我们这样设：

```cmake
set(SOC_LINKER_SCRIPT ${ZEPHYR_BASE}/include/zephyr/arch/arm/cortex_m/scripts/linker.ld
    CACHE INTERNAL "SoC Linker script")
```

直接用 Zephyr 自带的，把存储区大小留给 DTS（见 Step 9）。

> 💡 bk_idk 自己的 `bk7258_bsp.ld` 包含复杂分区（bootloader/TF-M/PSRAM/SMP 多核支持等）。**那套是为 bk_idk 完整应用设计的**，hello_world 不需要。如果未来要匹配 bk_idk 的镜像布局，可以在 06/07 章引入自定义 `linker.ld`，但 04 章先走最简方案。

---

## 9. Step 7：配套最小开发板（验证用）

> Board 的完整移植在 [05 章](05-board-port.md)。这里只做一个"刚好够编译 hello_world"的最小配置。

新建以下文件：

### `boards/beken/bk7258_evb/board.yml`

```yaml
board:
  name: bk7258_evb
  full_name: BK7258 EVB
  vendor: beken
  socs:
  - name: bk7258
```

> 💡 注意是 **`board.yml`**（新 board model），不是 `board.yaml`（旧格式）。Zephyr 现在两个都支持，但推荐新格式。

### `boards/beken/bk7258_evb/Kconfig.bk7258_evb`

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config BOARD_BK7258_EVB
	bool "BK7258 EVB"
	select SOC_BK7258
```

### `boards/beken/bk7258_evb/Kconfig.defconfig`

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if BOARD_BK7258_EVB

config ZEPHYR_SIZE_OPTIMIZATIONS
	string
	default "S"

endif # BOARD_BK7258_EVB
```

### `boards/beken/bk7258_evb/bk7258_evb_defconfig`

```ini
# BK7258 EVB 配置

# 系统选项
# 来源: bk_idk CONFIG_DCO_FREQ = 120000000
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000

# 内存配置
CONFIG_MAIN_STACK_SIZE=4096
CONFIG_IDLE_STACK_SIZE=1024
CONFIG_ISR_STACK_SIZE=2048

# 串口控制台（暂时禁用，UART 驱动完成后再启用）
# CONFIG_UART_CONSOLE=y
# CONFIG_UART_1=y
```

> ⚠️ **踩坑警告 #7：`.conf` / `defconfig` 文件不能写行尾注释！**
>
> Zephyr 的 conf 解析器和 Kconfig 文件解析器规则**不同**：
>
> | 文件类型 | 行尾注释 `KEY=value # xxx` | 正确写法 |
> |---|---|---|
> | `Kconfig` / `Kconfig.*` | ✓ 可以 | `default 120000000 # 来源...` |
> | `*_defconfig` / `prj.conf` / 任意 `.conf` | ✗ **不行**！ | 注释必须**单独一行**写在值之前 |
>
> 在 defconfig 里写 `CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000    # 来源: bk_idk`，会被 conf 解析器当成把整个 `120000000    # 来源: bk_idk` 字符串赋值给一个 `int` 选项，于是触发：
>
> ```
> warning: the value '120000000    # 来源: bk_idk CONFIG_DCO_FREQ' is invalid
> error: Aborting due to Kconfig warnings
> ```
>
> **规则**：在 defconfig / prj.conf 这类文件里，所有 `#` 注释必须**独占一行**，写在 `KEY=value` 的上一行。上面代码块里 "来源: bk_idk..." 就是这么做的，照抄即可。

### `boards/beken/bk7258_evb/CMakeLists.txt`

```cmake
# SPDX-License-Identifier: Apache-2.0
```

> 💡 可以是空文件，Zephyr 要求存在但内容可为空。

---

## 10. Step 8：DTS（设备树）—— 三大必备节点

#### `boards/beken/bk7258_evb/bk7258_evb.dts`

> ⚠️ **必须放在板子根目录**！原版文档放在 `dts/` 子目录会导致 Zephyr 找不到，整个 board DTS 完全不生效（最终 `zephyr.dts` 只剩 skeleton）。

```dts
/dts-v1/;
#include <arm/armv8-m.dtsi>

/ {
    model = "BK7258 EVB";
    compatible = "beken,bk7258-evb";

    chosen {
        zephyr,flash = &flash0;
        zephyr,sram  = &sram0;
        /* zephyr,console = &uart1;  -- 等 UART 驱动完成后再启用 */
    };

    cpus {
        #address-cells = <1>;
        #size-cells = <0>;

        cpu@0 {
            compatible = "arm,cortex-m33";
            reg = <0>;
            clock-frequency = <120000000>;  /* 来源: bk_idk CONFIG_DCO_FREQ */
        };
    };

    /*
     * ★★★ 内存映射（来源: bk_idk/include/soc/bk7258/reg_base.h）★★★
     *
     * 注意！BK7258 的真实地址：
     *   - Flash 在 0x02000000（不是 0x0！0x0 是 ITCM）
     *   - SRAM 在 0x28000000（不是 0x20000000！0x20000000 是 DTCM）
     *
     * hello_world 先用 SRAM0+SRAM1（连续 128 KB），跑得稳后再扩到 640 KB
     */

    /* 片内 Flash: 4 MB @ 0x02000000
     * 来源: SOC_FLASH_DATA_BASE + CONFIG_FLASH_SIZE_4M */
    flash0: flash@02000000 {
        compatible = "soc-nv-flash";
        reg = <0x02000000 0x00400000>;    /* 4 MB */
    };

    /* SRAM0+SRAM1 连续区段: 128 KB @ 0x28000000
     * 来源: SOC_SRAM0_DATA_BASE(64K) + SOC_SRAM1_DATA_BASE(64K)
     * 这两块在物理地址上紧邻，可以合并成一块。 */
    sram0: memory@28000000 {
        compatible = "mmio-sram";
        reg = <0x28000000 0x00020000>;    /* 128 KB */
    };

    /* 时钟树（占位，等驱动完善后扩展）
     * 来源: bk_idk CONFIG_XTAL_FREQ=26000000, CONFIG_DCO_FREQ=120000000 */
    sysclk: clock-system {
        compatible = "fixed-clock";
        clock-frequency = <120000000>;
        #clock-cells = <0>;
    };
};

/* NVIC：3 位优先级（8 个优先级等级）
 * 来源: bk_idk interrupts.c 用 PRI_GOURP_BITS_7_5，对应 3 位 preemption + 1 位 subpriority，
 *       Zephyr 不使用分组，所以取 preemption 部分的位数 = 3。
 *       (后续实际烧写验证时再校准) */
&nvic {
    arm,num-irq-priority-bits = <3>;
};
```

### 10.1 DTS 三大必备节点

如果**缺少任意一个**，编译会失败：

#### ① `chosen` 里的 `zephyr,flash` 和 `zephyr,sram`

链接器通过这两个属性决定 `FLASH` / `RAM` 区域大小。**没写 = size = 0 = 立即溢出**：

```
section `rom_start' will not fit in region `FLASH'
region `FLASH' overflowed by 9276 bytes
```

> ⚠️ **踩坑警告 #5**：原版 DTS 完全没写这两个 chosen。链接时报内存溢出。

#### ② `flash0` / `sram0` 节点本身

`compatible` 要写对：
- Flash 用 `"soc-nv-flash"`
- SRAM 用 `"mmio-sram"`

**地址和大小必须按 bk_idk `reg_base.h` 填**，不要按通用 Cortex-M 经验填。

> ⚠️ **踩坑警告 #6**：原版 DTS 写成 `flash@0` + `reg = <0x00000000 ...>`，但 BK7258 的 Flash 实际在 `0x02000000`。这意味着即使编译过了，烧到芯片根本跑不起来——向量表位置全错。
> **修正方法**：每次写地址前，去 bk_idk `reg_base.h` 查 `SOC_FLASH_DATA_BASE` / `SOC_SRAM0_DATA_BASE` 等宏。

#### ③ `&nvic` 的 `arm,num-irq-priority-bits`

`armv8-m.dtsi` 提供了一个空的 nvic 节点，但 `arm,v8m-nvic.yaml` binding 要求必须填这个属性。**没填会报**：

```
'DT_N_INST_0_arm_v8m_nvic_P_arm_num_irq_priority_bits' undeclared
```

### 10.2 关于 `#clock-cells = <0>`

`fixed-clock` binding 通过 `clock-controller.yaml` 间接 require `#clock-cells`，**必须写**：

```
'#clock-cells' is marked as required ... but does not appear in <Node>
```

`<0>` 表示这个时钟源不向其他节点提供 clock 引用（一个"叶子"时钟）。当前阶段够用。

### 10.3 不要引用未定义的 label

原版 DTS 里有 `&uart1 { status = "okay"; };` 但**根本没定义 uart1 这个 label**，这会让 DT 生成直接失败。等 UART 驱动做完（06 章）再加回来。

### 10.4 关于 SRAM 区域选择的策略

BK7258 有 6 块 SRAM（640 KB 总量），但本节先用 SRAM0+SRAM1 共 128 KB。**理由**：

| 选项 | 优点 | 缺点 |
|---|---|---|
| **只用 SRAM0+1（128 KB）** ★ | 简单，hello_world 绰绰有余 | 复杂应用要扩 |
| 合并 SRAM0~5（640 KB） | 一次性配齐 | SRAM2~5 在 bk_idk 里给 WiFi/BT 用，有冲突风险 |
| 用 DTCM（0x20000000） | 速度最快 | 容量小，且其他内核可能共用 |

hello_world 128 KB 远远够用（链接后 < 100 KB），所以先用最小集。**等你跑实际应用（带 WiFi）时，要重新规划 SRAM 分配**，那时再读 bk_idk 的 `bk7258_bsp.ld` 看它怎么分。

---

### 10.5 ★ 把固件烧到 BK7258（在 Windows 上做，WSL2 只负责编译）

> 💡 **分工建议**：WSL2/Docker 做编译，Windows 做烧录。BK7258 没有标准 J-Link/OpenOCD 路线，官方烧录工具是 **BKFIL**（Beken Flash Image Loader），只跑在 Windows 上。这种分工最务实。

#### 10.5.1 烧录工具与硬件

| 项 | 内容 |
|---|---|
| 工具 | **BKFIL**（Beken 官方烧录器，Windows GUI） |
| 下载页 | https://dl.bekencorp.com/tools/flash/ 取最新版（如 `BEKEN_BKFIL_V2.1.6.0_20231123.zip`） |
| 传输方式 | **UART**（不是 J-Link/USB/SDIO），用 CH340 串口小板 |
| 下载串口 | 板上的 **DL_UART0**（不是 log 的 UART0；BK7258 用 UART0 进 ROM 下载模式） |
| 资料来源 | bk_idk 文档：`docs/bk7258/zh_CN/get-started/index.rst` |

接线示意：

```
[PC USB] ←→ [CH340 串口小板] ←→ RX/TX ←→ [BK7258 EVB 的 DL_UART0]
```

> ⚠️ 一定要接到 **DL_UART0**。接错到 UART1 / UART2 烧不进去。具体引脚看 EVB 原理图。

#### 10.5.2 把 bin 从 WSL2/Docker 拿到 Windows

编译产物是 `build/zephyr/zephyr.bin`（约 10 KB 裸 bin）。看你的工程挂载方式选一种：

**方案 A：build 目录在 WSL2 主机文件系统**（多数情况）

```bash
# 在 WSL2 里直接 cp 出来
cp /workspace/zephyr-workspace/zephyr/samples/hello_world/build/zephyr/zephyr.bin \
   ~/zephyr_hello.bin

# 用 explorer 打开所在目录（在 Windows 资源管理器里直接看到）
explorer.exe $(wslpath -w ~)
# 或者直接复制到 Windows 的某个盘（例如 C:\Temp）
cp ~/zephyr_hello.bin /mnt/c/Temp/zephyr_hello.bin
```

**方案 B：build 目录在 docker 容器内部**（不在 WSL2 挂载）

```bash
# 在 WSL2 里从容器 cp 出来（<容器名或ID> 用 docker ps 查）
docker cp <容器名或ID>:/workspace/zephyr-workspace/zephyr/samples/hello_world/build/zephyr/zephyr.bin \
        ~/zephyr_hello.bin
```

> 💡 判断的快速方法：在 WSL2 里 `ls /workspace/zephyr-workspace/zephyr/samples/hello_world/build/zephyr/zephyr.bin`，能列到就是方案 A；列不到说明 build 在容器内，用方案 B。

#### 10.5.3 BKFIL 烧录步骤

1. **接好 CH340 + DL_UART0**，在 Windows 设备管理器确认有新 COM 口
2. 解压 BKFIL，运行 `BKFIL.exe`
3. 选串口 = 上面那个 COM 口
4. 选 bin 文件 = `zephyr_hello.bin`
5. （如有"烧写起始地址"字段，**填 `0x02000000`**——对应 DTS 里 `flash0` 的 reg 起点，来源 `bk_idk/include/soc/bk7258/reg_base.h` 的 `SOC_FLASH_DATA_BASE`）
6. 点击 **烧录** → 等进度条走完
7. **板子掉电重启**（拔插 USB），观察现象

#### 10.5.4 ⚠️ 第一次烧的预期与试错

Zephyr 的 `zephyr.bin` 是**裸 bin**，可能不带 BK7258 ROM bootloader 期望的 header。bk_idk 自家 `all-app.bin` 是经过 `beken_packager.exe` 打包加 header 的。三种可能结果：

| 结果 | 含义 | 下一步 |
|---|---|---|
| ✅ 直接跑起来 | BKFIL 默认配置正好把 bin 写到 `0x02000000`，向量表对上了 | 验证（看 10.5.5） |
| ⚠️ 烧完成但跑不起来 | bin 地址符不上、或需要 header | 在 BKFIL 里手动选起始地址 = `0x02000000`；或用 `beken_packager.exe` 给 bin 加 header |
| ❌ BKFIL 报错 / 不识别 | 裸 bin 不被接受 | 同上，先打包再烧；或确认 EVB 进了下载模式（按住 BOOT 按键上电） |

> 💡 **这是预期的移植期试错，不要慌**。Zephyr 的 `zephyr.bin` 是"原始镜像"，BK7258 的烧录约定需要逐步对齐。第一次以"先烧上去能跑"为最小目标，跑起来再优化。

#### 10.5.5 验证 hello_world 运行

烧完重启后，判断成功：

| 现象 | 结论 |
|---|---|
| 板侧 LED    状态变化（如果 hello_world 有 GPIO 输出） | 大概率跑起来了 |
| 串口 UART0 输出（但前提是接的是串口 Log 的 UART，不是 DL_UART0） | 推荐先看这个 |
| 完全没反应、上电即复位 | hello_world 没 RTC/很可能是 boot/向量地址没对上 |

> ⚠️ 注意：`hello_world` 默认依赖 **UART console** 输出 `Hello World!`，但本移植 **UART 驱动还没做**（见 04 章 defconfig 里 `# CONFIG_UART_CONSOLE=y` 被注释）。所以**第一次烧大概率没有 printf 输出**，只能靠 LED / GDB / RTT 判断。这是预期，等 06 章 UART 驱动做完才能见 log。

#### 10.5.6 调试（可选，对 hello_world 来说建议跳过）

如果你想配 GDB 单步调试，BK7258 一般用专门的 Lauterbach（TRACE32）或 BK 自家工具，docker 里的 openocd **没有 BK7258 的 target cfg**，所以 Zephyr 的 `west debug` 暂时不能用。hello_world 这种简单测试，加 `printk` 远比配 GDB 快——把验证留到 06/07 章 UART 通了之后。

---

## 11. Step 9：编译验证

```bash
# 在 docker / 主机里
cd /workspace/zephyr-workspace/zephyr/samples/hello_world

# 清理后第一次编译
rm -rf build
west build -b bk7258_evb .
```

成功标志：

```
[125/125] Linking C executable zephyr/zephyr.elf
```

### 验证生成的 .config

```bash
grep -E "NUM_IRQS|SOC_BK7258|CPU_CORTEX_M33" build/zephyr/.config
```

应该看到：
```
CONFIG_NUM_IRQS=64
CONFIG_SOC_BK7258=y
CONFIG_CPU_CORTEX_M33=y
```

### 验证生成的 DTS

```bash
grep -E "flash0|sram0|nvic" build/zephyr/zephyr.dts
```

应该能看到三个节点都正常解析，而且 `flash0` 的地址是 `0x02000000`，不是 `0x0`。

---

## 12. 踩坑实录（按错误信息索引）

把这一路遇到的错整理成速查表，按错误关键字找：

| 错误信息 | 根因 | 修复 |
|---|---|---|
| `math cannot parse "4 * (16 + )"` | `${CONFIG_NUM_IRQS}` 为空 | 缺 `soc/beken/Kconfig`（family 入口），补上 `rsource "*/Kconfig"` |
| `KERNEL_LOAD_PIN defined without a type` | Kconfig 选项漏写类型 | 加 `int` / `string` 等类型行 |
| `Cannot find source file: soc.c` | CMake 源文件路径错 | 改成 `src/soc.c src/startup.c …` |
| `No SOURCES given to target: soc__beken__bk7258` | 同上 | 同上 |
| `fatal error: soc.h: No such file or directory` | include 范围太小 | `zephyr_library_include_directories` 改 `zephyr_include_directories` |
| `__FPU_PRESENT and CONFIG_CPU_HAS_FPU are not set to the same value` | soc.h 没 include CMSIS | `#include <cmsis_core_m_defaults.h>` |
| `SCB undeclared` / `PendSV_IRQn undeclared` / `__get_BASEPRI implicit declaration` | 同上（core_cm33.h 没拉入） | 同上 |
| `'DT_N_INST_0_arm_v8m_nvic_P_arm_num_irq_priority_bits' undeclared` | DTS 没填优先级位数 | `&nvic { arm,num-irq-priority-bits = <3>; };` |
| 最终 `zephyr.dts` 只有 skeleton | DTS 文件放错位置 | 从 `boards/.../dts/bk7258_evb.dts` 移到 `boards/.../bk7258_evb.dts` |
| `'#clock-cells' is marked as required` | fixed-clock 节点漏属性 | 加 `#clock-cells = <0>;` |
| `region 'FLASH' overflowed by N bytes` | DTS 没声明存储区 | 补 `chosen { zephyr,flash = &flash0; zephyr,sram = &sram0; };` 和对应节点 |
| `fatal error: zephyr/swirq.h: No such file` | 错误 include | 删掉这行（移植仓脏 include） |
| `NVIC_SetPriorityGrouping undeclared` | 用了 ST HAL 的非标准宏 | 整个 irq.c 不要参与编译 |
| `z_arm_irq_priority_set requires 3 arguments` | 重定义了 Zephyr 已提供的 API | 同上，删掉 irq.c |
| **镜像烧进去跑不起来**（编译过但运行错） | DTS 地址写错（如 Flash 写成 0x0） | 对照 bk_idk `reg_base.h` 核实所有地址 |
| `the value '120000000    # 来源...' is invalid for ...SYS_CLOCK_HW_CYCLES_PER_SEC` | defconfig / prj.conf 行尾写了 `#` 注释 | 注释改到独占上一行，conf 文件禁止行尾注释（见 §9 警告 #7） |
| BKFIL 烧完成但板子无反应（hello_world） | UART 驱动未做，没有 console 输出靠不上 printf 判断 | 先用 LED/RTT 验证；或推到 06 章 UART 通了再看（见 §10.5.5） |
| BKFIL 不识别 `zephyr.bin` | Zephyr 是裸 bin，可能需要 header | 在 BKFIL 里手动设起始地址 `0x02000000`；或用 `beken_packager.exe` 打包（见 §10.5.4） |

---

## 13. 文件清单（全量复制粘贴）

把所有最终文件的完整内容汇总在此，方便对照：

<details>
<summary>📁 soc/beken/soc.yml</summary>

```yaml
# SPDX-License-Identifier: Apache-2.0

family:
  - name: beken
    series:
      - name: bk7258
        socs:
          - name: bk7258
```
</details>

<details>
<summary>📁 soc/beken/Kconfig.soc</summary>

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config SOC_SERIES
	default "beken-bk7258" if SOC_SERIES_BEKEN_BK7258

config SOC_FAMILY_BEKEN
	bool

config SOC_FAMILY
	default "beken" if SOC_FAMILY_BEKEN

rsource "*/Kconfig.soc"
```
</details>

<details>
<summary>📁 soc/beken/Kconfig（★ family 入口，不能漏）</summary>

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if SOC_FAMILY_BEKEN

rsource "*/Kconfig"

endif # SOC_FAMILY_BEKEN
```
</details>

<details>
<summary>📁 soc/beken/CMakeLists.txt</summary>

```cmake
# SPDX-License-Identifier: Apache-2.0

if(CONFIG_ARM)
  set(SOC_LINKER_SCRIPT ${ZEPHYR_BASE}/include/zephyr/arch/arm/cortex_m/scripts/linker.ld CACHE INTERNAL "SoC Linker script")
endif()

add_subdirectory(bk7258)
```
</details>

<details>
<summary>📁 soc/beken/bk7258/Kconfig.soc</summary>

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config SOC_SERIES_BEKEN_BK7258
	bool
	select ARM
	select CPU_CORTEX_M33                # bk_idk CONFIG_SOC_ARCH="cm33"
	select CPU_CORTEX_M_HAS_SYSTICK
	select CPU_HAS_FPU
	select ARMV8_M_DSP
	select ARMV8_M_SAUL                  # bk_idk CONFIG_SPE=1
	select SOC_FAMILY_BEKEN
	imply XIP

config SOC_BK7258
	bool "Beken BK7258"
	select SOC_SERIES_BEKEN_BK7258

config SOC
	default "bk7258" if SOC_BK7258
```
</details>

<details>
<summary>📁 soc/beken/bk7258/Kconfig</summary>

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if SOC_SERIES_BEKEN_BK7258

config SYS_CLOCK_HW_CYCLES_PER_SEC
	int
	default 120000000                    # bk_idk CONFIG_DCO_FREQ

config KERNEL_LOAD_PIN
	int
	default 0

config NUM_IRQS
	int
	default 64                           # bk_idk InterruptMAX_IRQn

endif # SOC_SERIES_BEKEN_BK7258
```
</details>

<details>
<summary>📁 soc/beken/bk7258/CMakeLists.txt</summary>

```cmake
# SPDX-License-Identifier: Apache-2.0

zephyr_library()
zephyr_library_sources(src/soc.c src/startup.c src/clock.c)
# 注：上面这行可以整行删掉，只留 zephyr_library()，hello_world 照样编

zephyr_include_directories(.)
```
</details>

<details>
<summary>📁 soc/beken/bk7258/soc.h</summary>

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef _BK7258_SOC_H_
#define _BK7258_SOC_H_

#ifndef _ASMLANGUAGE

#include <cmsis_core_m_defaults.h>
#include <zephyr/sys/util.h>

#endif /* !_ASMLANGUAGE */

#ifndef _ASMLANGUAGE

#define REG_WRITE(_r, _v) ({ (*(volatile uint32_t *)(_r)) = (_v); })
#define REG_READ(_r)      ({ (*(volatile uint32_t *)(_r)); })
#define REG_GET_BIT(_r, _b) ({ (*(volatile uint32_t *)(_r) & (_b)); })
#define REG_SET_BIT(_r, _b) ({ (*(volatile uint32_t *)(_r) |= (_b)); })
#define REG_CLR_BIT(_r, _b) ({ (*(volatile uint32_t *)(_r) &= ~(_b)); })

#ifndef BIT
#define BIT(i)   (1U << (i))
#endif
#ifndef BIT64
#define BIT64(i) (1ULL << (i))
#endif

#define __IRAM_SEC

#endif /* !_ASMLANGUAGE */

#endif /* _BK7258_SOC_H_ */
```
</details>

<details>
<summary>📁 soc/beken/bk7258/src/soc.c (可选)</summary>

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <soc.h>

static int beken_bk7258_init(void)
{
    /* TODO: 后续添加硬件初始化 */
    return 0;
}

SYS_INIT(beken_bk7258_init, PRE_KERNEL_1, 0);
```
</details>

<details>
<summary>📁 soc/beken/bk7258/src/clock.c (可选)</summary>

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <soc.h>

#define BK7258_XTAL_FREQ        26000000   /* bk_idk CONFIG_XTAL_FREQ */
#define BK7258_CPU_DEFAULT_FREQ 120000000  /* bk_idk CONFIG_DCO_FREQ */

static int beken_bk7258_clock_init(void)
{
    /* TODO: 参考 bk_idk/middleware/soc/bk7258/hal/clk.c */
    return 0;
}

SYS_INIT(beken_bk7258_clock_init, PRE_KERNEL_1, 0);
```
</details>

<details>
<summary>📁 soc/beken/bk7258/src/startup.c (可选)</summary>

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/arch/cpu.h>

void z_arm_platform_init(void)
{
    /* TODO: BK7258 早期初始化（cache、SAU、secure ext 等） */
}
```
</details>

<details>
<summary>📁 boards/beken/bk7258_evb/board.yml</summary>

```yaml
board:
  name: bk7258_evb
  full_name: BK7258 EVB
  vendor: beken
  socs:
  - name: bk7258
```
</details>

<details>
<summary>📁 boards/beken/bk7258_evb/Kconfig.bk7258_evb</summary>

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config BOARD_BK7258_EVB
	bool "BK7258 EVB"
	select SOC_BK7258
```
</details>

<details>
<summary>📁 boards/beken/bk7258_evb/Kconfig.defconfig</summary>

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if BOARD_BK7258_EVB

config ZEPHYR_SIZE_OPTIMIZATIONS
	string
	default "S"

endif # BOARD_BK7258_EVB
```
</details>

<details>
<summary>📁 boards/beken/bk7258_evb/bk7258_evb_defconfig</summary>

```ini
# BK7258 EVB 配置
# bk_idk CONFIG_DCO_FREQ = 120000000
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000
CONFIG_MAIN_STACK_SIZE=4096
CONFIG_IDLE_STACK_SIZE=1024
CONFIG_ISR_STACK_SIZE=2048

# UART 控制台（暂时禁用，驱动完成后再启用）
# CONFIG_UART_CONSOLE=y
# CONFIG_UART_1=y
```
</details>

<details>
<summary>📁 boards/beken/bk7258_evb/bk7258_evb.dts</summary>

（见 [Step 8 §10](#10-step-8dts设备树--三大必备节点) 完整内容）
</details>

<details>
<summary>📁 boards/beken/bk7258_evb/CMakeLists.txt</summary>

```cmake
# SPDX-License-Identifier: Apache-2.0
```
</details>

---

## 14. 移植心法（给新手的 5 条原则）

1. **优先用 Zephyr 自带的东西**：链接脚本、NVIC 管理、启动代码、CMSIS 默认值——能不自己写就不写。
2. **文件位置 > 文件内容**：DTS 放板子根目录、`Kconfig` 放对层级、`*.yml` 命名规范——Zephyr 全靠约定自动发现。
3. **每个数字都要有出处**：内存地址、IRQ 数、频率、容量… 全部去 bk_idk 对应文件查，并在注释里标 `(来源: bk_idk/xxx)`。
4. **每次只改一处再编译**：移植仓半成品的错误会"俄罗斯套娃"式展开，一次堆太多改动会找不到根因。
5. **错误关键字索引**：把第 12 节那张表收藏起来，下次再踩坑直接对照。

---

## 15. (可选) 方案 2 完整操作：把 bk_idk 注册为 Zephyr Module

> 这一节是 §1.4 方案 2 的**完整操作手册**。如果你只跑 hello_world，跳过本节即可。
> 如果你要长期开发 BK7258（特别是 06 章以后大量用寄存器位定义），强烈建议跟着做一遍。

### 15.1 目标对比

| 维度 | 方案 1（前面 §3–§13 做的） | 方案 2（本节） |
|---|---|---|
| bk_idk 位置 | 本地路径硬编码 | `modules/hal/beken/`（west 管理） |
| 寄存器地址 | 在 DTS / Kconfig 里抄一遍 | 直接 `#include <soc/bk7258/reg_base.h>` |
| 升级 bk_idk | 手动重新抄数字 | 改 `revision:` 一行 + `west update` |
| CI 友好 | 否（要预 install bk_idk） | 是（west 自动 clone） |
| 上游可接受 | 否 | 是 |

### 15.2 准备工作

```bash
# 1. 在 GitHub fork bk_idk（假设原仓库是 zwandai/bk_idk 或类似）
# 假设你的 fork 是 your-org/bk_idk

# 2. 本地拿一个干净 clone
git clone https://github.com/your-org/bk_idk.git
cd bk_idk

# 3. 记录当前 commit hash（后面 west.yml 要用）
git rev-parse HEAD
# 输出示例: a1b2c3d4e5f6... (40 字符)
```

### 15.3 Step A：给 bk_idk 加 Zephyr Module 入口

在 bk_idk fork 仓库根目录新增 **3 个文件**。

#### `zephyr/module.yml` —— 模块入口清单

```yaml
# bk_idk/zephyr/module.yml
build:
  cmake: .
  kconfig: Kconfig
```

告诉 Zephyr：进入这个模块时执行根目录 `CMakeLists.txt`，Kconfig 入口是 `Kconfig`。

#### `CMakeLists.txt` —— 守卫式双入口（**关键**）

bk_idk 仓库**根目录原本就有一个 `CMakeLists.txt`**，是它自己 ARMINO 构建系统的入口，全文依赖 `armino_build_set_property`、`__component_*` 这些 bk_idk 自创的 CMake 函数（定义在 `tools/cmake/` 下）。

Zephyr 不认识这些函数。如果 `module.yml` 的 `cmake: .` 直接指向这个文件，Zephyr 的 configure 阶段会立刻报 `Unknown CMake command "armino_build_set_property"` 崩掉。

**所以不能在原文件末尾追加 Zephyr 代码，也不能简单删掉原文件**（会让 bk_idk 自己的 SDK 用户无法构建）。正确做法是**守卫式双入口**——在文件**最前面**加一个 `if` 切换路径，原 ARMINO 逻辑一行不动地保留在后面：

```cmake
# bk_idk/CMakeLists.txt（在原文件最前面追加这段守卫，原内容不动）

# SPDX-License-Identifier: Apache-2.0
#
# 双入口 CMakeLists.txt：
#   - 被 Zephyr Module 机制调用（ZEPHYR_BASE 已定义）→ 走 Zephyr 分支，末尾 return()
#   - 被 bk_idk 自己的 ARMINO 构建系统调用            → 走原 ARMINO 逻辑（原样保留）

if(DEFINED ZEPHYR_BASE)
    # ───────── Zephyr Module 入口 ─────────
    # 把 bk_idk 的 include/ 暴露给 Zephyr 全局 include path，
    # 之后 Zephyr 代码里就能 #include <soc/bk7258/reg_base.h>。
    #
    # 注意：只暴露 include/ 整个目录。bk_idk 的 include/soc/bk7258/soc.h
    # 依赖 sdkconfig.h（bk_idk 自家生成），暂时不要在 Zephyr 代码里 include 它，
    # 否则会报 fatal error: sdkconfig.h。需要时按 §15.6 单独处理。
    zephyr_include_directories(${CMAKE_CURRENT_LIST_DIR}/include)
    return()        # ★ 关键：立即返回，跳过下面的 ARMINO 逻辑
endif()

# ───────── 以下是 bk_idk 原 ARMINO 构建入口（原样保留，不要改）─────────
cmake_minimum_required(VERSION 3.5)
project(beken-armino C CXX ASM)
# ... 原文件的所有内容保持不变 ...
```

**几个关键点**：

1. **守卫用 `DEFINED ZEPHYR_BASE`**：Zephyr 调用模块 CMakeLists 时一定会预定义 `ZEPHYR_BASE` 这个变量；而 bk_idk 自己的 ARMINO 构建不会定义它。这是区分两个调用方的最可靠开关。
2. **`return()` 不能省**：没有它的话，Zephyr 会继续往下走，撞到 `armino_build_*` 函数调用就崩。
3. **用 `${CMAKE_CURRENT_LIST_DIR}` 而不是硬编码路径**：模块被 west clone 到 `modules/hal/beken/`，绝对路径在每台机器上不同，`CMAKE_CURRENT_LIST_DIR` 总是指向"当前 CMakeLists 所在目录"，跨机器可移植。
4. **只暴露 `include/`**：bk_idk 的 `src/`、`middleware/`、`components/` 都依赖 sdkconfig.h 和 armino 框架，**不要**往 Zephyr 这边塞。我们只要纯寄存器定义头。

> ⚠️ **为什么不新建独立文件？** Zephyr Module 约定 `module.yml` 的 `cmake: .` 字段指向的就是模块根 `CMakeLists.txt`，无法改名为别的。所以只能"改造原文件 + 守卫"，不能"另起炉灶"。
>
> 💡 **可替代做法**：如果你不想动原 CMakeLists（怕影响 bk_idk 自己的构建），可以把原 CMakeLists 改名为 `CMakeLists.armino.txt`，然后新建一个根 CMakeLists 同时 include 两者。但这样多一层间接，新手不推荐——守卫式更简单直观。

> 💡 **验证守卫生效**：完成 §15.5 的 `west update` 后，可以在 Zephyr 工程里跑一次 `west build`，看日志里有没有 `Found module: hal_beken`，且**没有** `Unknown CMake command "armino_build_*"` 类错误，就说明守卫工作正常。

#### `Kconfig` —— 模块 Kconfig 入口

```kconfig
# bk_idk/Kconfig（Zephyr 模块入口，最简版本）
# SPDX-License-Identifier: Apache-2.0

# bk_idk 本身不导出 Kconfig 选项给 Zephyr。
# 这里只是给 module.yml 一个存在的入口文件。
# 实际的 BK7258 SoC Kconfig 还是在 zephyr/soc/beken/bk7258/Kconfig 里。
```

> 💡 想更优雅的话，可以把 bk_idk 内部的 CONFIG_FLASH_SIZE_4M / CONFIG_XTAL_FREQ 等"事实"通过这个 Kconfig 文件导出给 Zephyr，让数字只在一个地方定义。这是 §15.6 的进阶话题。

提交这三个文件到你的 fork：

```bash
git add zephyr/module.yml CMakeLists.txt Kconfig
git commit -m "Add Zephyr Module entry points"
git push origin main
git rev-parse HEAD     # 记下这个 hash，下一步用
```

### 15.4 Step B：把 bk_idk 注册到 `zephyr/west.yml`

打开 `/home/lijian/project/zephyr/mcu-zephyr-project/zephyr/west.yml`，在 `projects:` 列表里按字母序插入：

```yaml
manifest:
  remotes:
    # ... 已有内容 ...
    - name: your-org                            # ← 新增（如果没有的话）
      url-base: https://github.com/your-org

  projects:
    # ... 在 hal_atmel 之后、hal_bouffalolab 之前（按字母序）插入 ...
    - name: hal_beken                           # ← 新增
      remote: your-org
      repo-path: bk_idk
      revision: <你刚才 push 后的 commit hash>
      path: modules/hal/beken
      groups:
        - hal
    - name: hal_bouffalolab
      # ... 已有 ...
```

**关键字段含义**：

| 字段 | 作用 |
|---|---|
| `name: hal_beken` | 模块名（Zephyr 会以这个名字识别模块） |
| `remote: your-org` | 指向 `remotes:` 里你定义的 GitHub 域 |
| `repo-path: bk_idk` | 实际的 GitHub 仓库名 |
| `revision: <hash>` | 锁定的 commit hash（40 字符 SHA-1） |
| `path: modules/hal/beken` | clone 到本地的路径（约定为 `modules/hal/<vendor>`） |
| `groups: [hal]` | 归到 hal 分组，可以用 `west update --run-group=hal` 批量更新 |

### 15.5 Step C：拉取并验证

```bash
cd /workspace/zephyr-workspace   # 或你的 Zephyr workspace 根
west update                      # 自动 clone bk_idk 到 modules/hal/beken/

# 验证
ls modules/hal/beken/zephyr/module.yml    # 应该存在
ls modules/hal/beken/include/soc/bk7258/reg_base.h    # 应该存在

# 在 Zephyr 工程里编译一个 sample，看模块是否被识别
cd zephyr/samples/hello_world
west build -b bk7258_evb -p always .
# 应该看到编译日志里出现 "Found module: hal_beken"
```

如果编译日志里有：
```
-- Found module: hal_beken (/workspace/zephyr-workspace/modules/hal/beken)
```

就说明 Zephyr 识别到了。

### 15.6 Step D：在 SoC 移植代码里用上 bk_idk 头文件

完成 §15.3–15.5 后，你的 `soc/beken/bk7258/soc.h` 可以简化成这样：

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#ifndef _BK7258_SOC_H_
#define _BK7258_SOC_H_

#ifndef _ASMLANGUAGE

/* CMSIS 桥接（不变） */
#include <cmsis_core_m_defaults.h>
#include <zephyr/sys/util.h>

/* ★ 直接 include bk_idk 的头（方案 2 带来的好处） */
#include <soc/bk7258/reg_base.h>    /* 提供 SOC_FLASH_DATA_BASE 等 */
/* 注意：soc/bk7258/soc.h 暂时不能直接 include，因为它依赖 sdkconfig.h，
 * 见 §1.4 方案 2 的"bk_idk 头文件依赖问题"说明。
 * 等以后用 §15.7 的进阶方案彻底解决后再放开。 */

#endif /* !_ASMLANGUAGE */

/* BK7258 寄存器访问宏（沿用 bk_idk 风格，仍然在本地定义） */
#ifndef _ASMLANGUAGE

#define REG_WRITE(_r, _v) ({ (*(volatile uint32_t *)(_r)) = (_v); })
#define REG_READ(_r)      ({ (*(volatile uint32_t *)(_r)); })
/* ... 其他 REG_* 不变 ... */

#endif /* !_ASMLANGUAGE */

#endif /* _BK7258_SOC_H_ */
```

DTS 里也可以"间接"使用 bk_idk 数字（C 头文件不能直接进 DTS，但可以写注释标 bk_idk 来源，避免双重维护时漂移）：

```dts
flash0: flash@02000000 {
    compatible = "soc-nv-flash";
    /* reg_base.h: SOC_FLASH_DATA_BASE = 0x02000000, CONFIG_FLASH_SIZE_4M = 4 MB */
    reg = <SOC_FLASH_DATA_BASE 0x00400000>;
};
```

> ⚠️ **DTS 里不能直接 `#include <soc/bk7258/reg_base.h>`**，因为 DTS 解析器（dtc）不读 C 头文件。这里只能：
> - 在 DTS 里写死数字 + 写注释标 bk_idk 出处（推荐）
> - 或者用 Zephyr 的 dtc 宏机制（复杂，新手别碰）

### 15.7 进阶（可选）：让 bk_idk 的 Kconfig 直接喂给 Zephyr

如果你想让 bk_idk 的 `CONFIG_FLASH_SIZE_4M` / `CONFIG_XTAL_FREQ` 这些数字自动流入 Zephyr 的 `.config`（而不是在 Zephyr 这边重复定义），可以在 bk_idk fork 的 `Kconfig` 文件里这样写：

```kconfig
# bk_idk/Kconfig
# SPDX-License-Identifier: Apache-2.0

config BK_IDK_FLASH_SIZE_4M
	bool
	default y
	help
	  bk_idk 原始 Kconfig 的镜像，给 Zephyr 用。

config BK_IDK_XTAL_FREQ
	int
	default 26000000

config BK_IDK_DCO_FREQ
	int
	default 120000000
```

然后在 `soc/beken/bk7258/Kconfig` 里 reference：

```kconfig
config SYS_CLOCK_HW_CYCLES_PER_SEC
	int
	default BK_IDK_DCO_FREQ    # ← 引用 bk_idk 提供的值，不再硬编码
```

这样**数字只在 bk_idk 里维护一份**，升级 bk_idk 时 Zephyr 这边自动同步。

> ⚠️ 这是进阶用法，新手第一次跑通时**不要做**。先用方案 1 的硬编码 + 注释方式跑通，理解了再回来优化。

### 15.8 方案 2 的常见坑

| 症状 | 原因 | 修复 |
|---|---|---|
| `west update` 报 `unrecognized project: hal_beken` | west.yml 缩进错 / 缺 remote | 检查 YAML 缩进，确认 remote 已声明 |
| 编译日志没出现 `Found module: hal_beken` | `zephyr/module.yml` 路径不对 | 必须在 `<模块根>/zephyr/module.yml`，不是根目录 |
| `Unknown CMake command "armino_build_*"` 进入bk_idk 构建阶段 | CMakeLists 缺守卫 / 守卫里漏 `return()` | 按 §15.3 在原 CMakeLists 顶部加 `if(DEFINED ZEPHYR_BASE) ... return() endif()` |
| `fatal error: soc/bk7258/reg_base.h: No such file` | CMakeLists 没暴露 include 目录 | 检查 `zephyr_include_directories(${CMAKE_CURRENT_LIST_DIR}/include)` |
| `fatal error: sdkconfig.h: No such file` | include 了 bk_idk 不该 include 的头（如 `soc.h`） | 暂时不要 include bk_idk 的 `soc.h`，只 include `reg_base.h` 等无依赖头 |
| `#error` 关于 `CONFIG_CPU_HAS_FPU` 等 | bk_idk 的头覆盖了 Zephyr 的 Kconfig 宏 | 给 bk_idk 的 `#include "sdkconfig.h"` 加 `#ifdef` 守卫，或按 §15.7 单独导出 |

### 15.9 何时从方案 1 切换到方案 2

不要一上来就上方案 2。建议路线：

1. **第 04 章（基础移植）**：用方案 1，专注理解 Zephyr 的 SoC 抽象
2. **第 05 章（Board）**：继续方案 1，pinmux 数字不多
3. **第 06 章（外设驱动）开始时**：切方案 2，因为要大量用 `UART_CTRL_REG`、`GPIO_INT_STATUS` 这种寄存器位定义，复制粘贴 100 个宏定义受不了一定要切
4. **第 08 章（upstreaming）**：必须方案 2

切换路径详见 [08 章](08-upstreaming.md)。

---

## 下一步

SoC 层通了之后：
- [05 章 Board 移植](05-board-port.md) 完善 LED/按键/UART pinmux（大量用 bk_idk 的 `*_cap.h`）
- [06 章 外设驱动](06-peripheral-drivers.md) 把 bk_idk 的 UART/GPIO/clk.c 真正实现（大量用 bk_idk 的 `hal/`）
- [07 章 测试](07-testing.md) 上板跑通 hello_world 并打开 console
- [08 章 Upstreaming](08-upstreaming.md) 把 bk_idk 注册成 Zephyr Module（方案 2）
