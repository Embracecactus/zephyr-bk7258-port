# SoC 移植

## 目录结构创建

在Zephyr仓库中创建BK7258 SoC支持：

```
zephyr/soc/arm/arm/becon_bk7258/
├── CMakeLists.txt
├── Kconfig
├── soc.h
├── linkers/
│   └── linker.ld
└── src/
    ├── soc.c
    ├── soc_config.h
    └── startup.c
```

## 1. Kconfig配置

创建 `Kconfig`：

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config SOC_ARM_ARM_BEKEN_BK7258
    bool
    select ARM
    select CPU_CORTEX_M33
    select CPU_CORTEX_M_HAS_SYSTICK
    select CPU_HAS_FPU
    select ARMV8_M_DSP
    select ARMV8_M_SAUL
    select SOC_FAMILY_ARM_BEKEN

config SOC
    string
    default "beken_bk7258"

config SOC_SERIES
    string
    default "beken-bk7258"

config SYS_CLOCK_HW_CYCLES_PER_SEC
    int
    default 120000000

config KERNEL_LOAD_PIN
    int
    default 0

config NUM_IRQS
    int
    default 64  # 根据实际中断数量调整
```

## 2. 链接脚本

创建 `linkers/linker.ld`：

```ld
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/arch/arm/cortex_m/scripts/linker.ld>
#include <zephyr/linker/linker-tool.h>

/* 内存区域定义 - 基于BK7258硬件手册 */
MEMORY
{
    /* Flash: 4MB (起始地址需根据硬件手册确认) */
    FLASH (rx) : ORIGIN = 0x0, LENGTH = 4M

    /* SRAM: 256KB @ 0x22000000 */
    SRAM (rwx) : ORIGIN = 0x22000000, LENGTH = 256K

    /* PSRAM (可选) */
    PSRAM (rwx) : ORIGIN = 0x60000000, LENGTH = 8M
}

SECTION_PROLOGUE(.stext,,)
{
    __text_start = .;
    KEEP(*(.stext*))
} GROUP_FLASH_LINKER INTO FLASH

SECTIONS
{
    /* BK7258特定section */
    .beken ALIGN(4) : {
        KEEP(*(.beken*))
    } > SRAM
}

#include <zephyr/linker/ram-sections.ld>
#include <zephyr/linker/common-rom.ld>
```

## 3. SoC初始化代码

创建 `src/soc.c`：

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <soc.h>

/**
 * @brief SoC早期初始化
 *
 * 在内核启动前执行必要的硬件初始化
 */
static int beken_bk7258_init(void)
{
    /* TODO: 添加硬件初始化代码 */
    /* 1. 时钟初始化 */
    /* 2. 外设时钟使能 */
    /* 3. 中断控制器配置 */

    return 0;
}

SYS_INIT(beken_bk7258_init, PRE_KERNEL_1, 0);
```

## 4. 中断处理

创建 `src/irq.c`：

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/irq.h>
#include <zephyr/arch/cpu.h>

/* 中断向量表 - 需要根据BK7258手册填充 */
ISR_DECLARE(irq_handler);

void z_arm_interrupt_init(void)
{
    /* NVIC配置 */
    /* TODO: 实现具体的中断初始化 */
}
```

## 5. 时钟驱动

BK7258使用26MHz外部晶振，需要配置系统时钟：

```c
/* src/clock.c */
#include <zephyr/drivers/clock_control.h>

#define BK7258_XTAL_FREQ    26000000  /* 26MHz */
#define BK7258_DCO_FREQ     120000000 /* 120MHz */

static int beken_clock_init(void)
{
    /* TODO: 实现时钟初始化 */
    return 0;
}

SYS_INIT(beken_clock_init, PRE_KERNEL_1, 0);
```

## 6. 构建系统配置

创建 `CMakeLists.txt`：

```cmake
# SPDX-License-Identifier: Apache-2.0

zephyr_library()
zephyr_library_sources(soc.c startup.c irq.c clock.c)

zephyr_library_include_directories(.)
```

## 移植步骤

1. **创建目录结构**
   ```bash
   mkdir -p zephyr/soc/arm/arm/becon_bk7258/{linkers,src}
   ```

2. **添加配置文件**
   - 复制上述模板文件
   - 根据BK7258手册调整参数

3. **添加到构建系统**
   - 在 `zephyr/soc/arm/arm/Kconfig` 中添加 `source "soc/arm/arm/becon_bk7258/Kconfig"`

4. **测试编译**
   ```bash
   west build -b bk7258_evb -p samples/hello_world
   ```

## 参考实现

可以作为参考的SoC移植：
- Nordic nRF5340 (同样使用Cortex-M33)
- STM32H7系列

## 下一步

完成SoC移植后，进入 [开发板移植](05-board-port.md) 配置具体的开发板支持。
