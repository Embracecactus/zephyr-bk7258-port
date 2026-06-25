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

### 参考ARMINO SDK中断配置

```bash
# 查看ARMINO SDK中断配置
cat /workspace/bk_idk/middleware/soc/bk7258/interrupts.c | head -50

# 查看中断数量
cat /workspace/bk_idk/middleware/soc/bk7258/bk7258.defconfig | grep NUM_IRQS
```

### 创建 `src/irq.c`

```bash
cd /workspace/zephyr-workspace/zephyr/soc/arm/arm/becon_bk7258/src

cat > irq.c << 'EOF'
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/irq.h>
#include <zephyr/arch/cpu.h>
#include <soc.h>
#include <zephyr/swirq.h>
#include <zephyr/arch/arm/nvic.h>

/* 中断数量定义 - 根据ARMINO SDK调整 */
#define BK7258_IRQ_COUNT 64

/**
 * @brief ARM中断初始化
 *
 * 配置NVIC（Nested Vectored Interrupt Controller）
 * 这是Cortex-M33的标准中断控制器
 */
void z_arm_interrupt_init(void)
{
    /* 设置中断优先级分组 */
    NVIC_SetPriorityGrouping(NVIC_PRIORITYGROUP_4);

    /* 使能不可屏蔽中断 */
    NVIC_EnableIRQ(NonMaskableInt_IRQn);

    /* 配置系统中断优先级 */
    NVIC_SetPriority(PendSV_IRQn, 0xFF);
    NVIC_SetPriority(SVCall_IRQn, 0xFF);
    NVIC_SetPriority(SysTick_IRQn, 0xFF);

    /* TODO: 添加BK7258特定的中断配置 */
    /* 参考 ARMINO SDK: middleware/soc/bk7258/interrupts.c */
}

/**
 * @brief 使能中断
 */
void z_arm_irq_enable(unsigned int irq)
{
    if (irq < BK7258_IRQ_COUNT) {
        NVIC_EnableIRQ(irq);
    }
}

/**
 * @brief 禁用中断
 */
void z_arm_irq_disable(unsigned int irq)
{
    if (irq < BK7258_IRQ_COUNT) {
        NVIC_DisableIRQ(irq);
    }
}

/**
 * @brief 设置中断优先级
 */
void z_arm_irq_priority_set(unsigned int irq, unsigned int prio)
{
    if (irq < BK7258_IRQ_COUNT) {
        NVIC_SetPriority(irq, prio);
    }
}

/**
 * @brief 检查中断是否使能
 */
int z_arm_irq_is_enabled(unsigned int irq)
{
    if (irq >= BK7258_IRQ_COUNT) {
        return 0;
    }

    return NVIC_GetEnableIRQ(irq);
}

/**
 * @brief 进入中断锁定状态
 */
unsigned int z_arm_irq_lock(void)
{
    return __get_PRIMASK();
}

/**
 * @brief 解除中断锁定状态
 */
void z_arm_irq_unlock(unsigned int key)
{
    __set_PRIMASK(key);
}
EOF
```

### 关键点说明

1. **NVIC配置**: Cortex-M33使用标准的NVIC中断控制器
2. **中断数量**: 根据ARMINO SDK设置为64
3. **优先级分组**: 使用4位优先级，无子优先级
4. **系统中断**: 配置PendSV、SVCall、SysTick优先级
5. **TODO标记**: 需要参考ARMINO SDK添加BK7258特定配置

## 5. 时钟驱动

### 参考ARMINO SDK时钟配置

```bash
# 查看ARMINO SDK时钟配置
cat /workspace/bk_idk/middleware/soc/bk7258/bk7258.defconfig | grep -E "(XTAL|DCO|CLOCK|FREQ)"

# 输出示例：
# CONFIG_XTAL_FREQ_26M=y
# CONFIG_DCO_FREQ=120000000
# CONFIG_CPU_DEFAULT_FREQ_60M=y
```

### BK7258时钟系统概述

- **外部晶振**: 26MHz (XTAL)
- **系统时钟**: 120MHz (DCO - 数字控制振荡器)
- **CPU频率**: 可配置60MHz或120MHz
- **架构**: ARM Cortex-M33 @ 120MHz

### 创建 `src/clock.c`

```bash
cd /workspace/zephyr-workspace/zephyr/soc/arm/arm/becon_bk7258/src

cat > clock.c << 'EOF'
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <zephyr/drivers/clock_control.h>
#include <soc.h>
#include <zephyr/sys/math_extras.h>

/* BK7258时钟定义 */
#define BK7258_XTAL_FREQ        26000000  /* 26MHz外部晶振 */
#define BK7258_DCO_FREQ         120000000 /* 120MHz DCO时钟 */
#define BK7258_CPU_DEFAULT_FREQ 120000000 /* CPU默认120MHz */

/* 寄存器定义 - 需要根据实际寄存器地址调整 */
#define BK7258_CLOCK_REG_BASE    0x...  /* TODO: 添加实际时钟寄存器基地址 */
#define BK7258_SYS_CTRL_REG      (BK7258_CLOCK_REG_BASE + 0x00)
#define BK7258_CLK_SEL_REG       (BK7258_CLOCK_REG_BASE + 0x04)
#define BK7258_CLK_DIV_REG       (BK7258_CLOCK_REG_BASE + 0x08)

/**
 * @brief BK7258时钟初始化
 *
 * 配置系统时钟到120MHz，使用26MHz外部晶振作为参考
 */
static int beken_bk7258_clock_init(void)
{
    /* TODO: 实现具体的时钟初始化 */
    /* 参考 ARMINO SDK: middleware/soc/bk7258/ 中的时钟配置 */

    /* 步骤1: 使能26MHz外部晶振 */
    /* REG_WRITE(BK7258_SYS_CTRL_REG, ...); */

    /* 步骤2: 配置DCO到120MHz */
    /* REG_WRITE(BK7258_CLK_SEL_REG, ...); */

    /* 步骤3: 设置CPU分频器 */
    /* REG_WRITE(BK7258_CLK_DIV_REG, ...); */

    /* 步骤4: 更新系统时钟频率 */
    /* SystemCoreClock = BK7258_CPU_DEFAULT_FREQ; */

    /* 步骤5: 配置外设时钟使能 */
    /* TODO: 根据需要使能各外设时钟 */

    return 0;
}

/**
 * @brief 获取系统时钟频率
 */
uint32_t z_sys_clock_get_freq(void)
{
    return BK7258_CPU_DEFAULT_FREQ;
}

SYS_INIT(beken_bk7258_clock_init, PRE_KERNEL_1, 0);
EOF
```

### 时钟配置关键点

1. **时钟源**: 使用26MHz外部晶振作为基准
2. **PLL/DCO**: 配置到120MHz系统时钟
3. **分频器**: 根据需要配置CPU和外设分频
4. **外设时钟**: 需要单独使能各外设时钟
5. **TODO标记**: 需要参考ARMINO SDK和硬件手册填充具体寄存器操作

### 参考ARMINO SDK关键文件

```bash
# 时钟相关寄存器定义
cat /workspace/bk_idk/include/soc/bk7258/reg_*.h | grep -i clock

# 时钟初始化代码
cat /workspace/bk_idk/middleware/soc/bk7258/clk.c

# 系统控制寄存器
cat /workspace/bk_idk/middleware/soc/bk7258/sys_ctrl.c
```

## 6. 构建系统配置

### 创建 CMakeLists.txt

```bash
cd /workspace/zephyr-workspace/zephyr/soc/arm/arm/becon_bk7258

cat > CMakeLists.txt << 'EOF'
# SPDX-License-Identifier: Apache-2.0

zephyr_library()
zephyr_library_sources(soc.c startup.c irq.c clock.c)

zephyr_library_include_directories(.)
EOF
```

### 集成到Zephyr构建系统

```bash
# 添加SoC到Kconfig树
cd /workspace/zephyr-workspace/zephyr/soc/arm/arm

# 编辑Kconfig文件，添加BK7258
cat >> Kconfig << 'EOF'

source "soc/arm/arm/becon_bk7258/Kconfig"
EOF
```

## 7. 创建测试开发板

为了测试SoC支持，需要创建一个临时开发板定义：

```bash
cd /workspace/zephyr-workspace/zephyr/boards/arm

# 创建临时开发板目录
mkdir -p bk7258_evb/{dts,doc,src}

# 创建开发板Kconfig.board
cat > bk7258_evb/Kconfig.board << 'EOF'
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config BOARD_BK7258_EVB
    bool "BK7258 EVB"
    depends on SOC_ARM_ARM_BEKEN_BK7258
EOF

# 创建开发板Kconfig.defconfig
cat > bk7258_evb/Kconfig.defconfig << 'EOF'
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if BOARD_BK7258_EVB

config ZEPHYR_SIZE_OPTIMIZATIONS
    default "S"

if UART_CONSOLE

config UART_1
    select UART_INTERRUPT_DRIVEN

endif # UART_CONSOLE

endif # BOARD_BK7258_EVB
EOF

# 创建开发板defconfig
cat > bk7258_evb/bk7258_evb_defconfig << 'EOF'
# BK7258 EVB 配置

# ARM选项
CONFIG_ARM=y
CONFIG_CPU_CORTEX_M33=y
CONFIG_SOC_SERIES="beken-bk7258"

# 系统选项
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000

# 内存配置
CONFIG_MAIN_STACK_SIZE=4096
CONFIG_IDLE_STACK_SIZE=1024
CONFIG_ISR_STACK_SIZE=2048

# 串口控制台（暂时禁用，驱动完成后再启用）
# CONFIG_UART_CONSOLE=y
# CONFIG_UART_1=y
EOF

# 创建开发板描述文件
cat > bk7258_evb/board.yaml << 'EOF'
identifier: bk7258_evb
name: BK7258 EVB
type: mcu
arch: arm
toolchain:
  - zephyr
  - gnuarmemb
  - xtools
ram: 256
supported:
  - gpio
  - uart
EOF

# 创建开发板CMakeLists.txt
cat > bk7258_evb/CMakeLists.txt << 'EOF'
# SPDX-License-Identifier: Apache-2.0

board_set_uf2_family(bk7258_evb)
board_set_flashinfo(bk7258_evb
    FLASH_ID "BK7258"
    FLASH_SIZE 4096
    FLASH_PAGE_SIZE 4096
    FLASH_ERASE_SIZE 4096
    FLASH_WRITE_SIZE 4
)
EOF

# 创建开发板代码
cat > bk7258_evb/board.c << 'EOF'
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>

static int bk7258_evb_init(void)
{
    /* 开发板特定的初始化 */
    return 0;
}

SYS_INIT(bk7258_evb_init, POST_KERNEL, CONFIG_KERNEL_INIT_PRIORITY_DEFAULT);
EOF

# 创建设备树文件
cat > bk7258_evb/dts/bk7258_evb.dts << 'EOF'
/dts-v1/;
#include <arm/armv8-m.dtsi>

/ {
    model = "BK7258 EVB";
    compatible = "beken,bk7258-evb";

    chosen {
        zephyr,console = &uart1;
        zephyr,shell-uart = &uart1;
        zephyr,uart-mcumgr = &uart1;
    };

    cpus {
        #address-cells = <1>;
        #size-cells = <0>;

        cpu@0 {
            compatible = "arm,cortex-m33";
            reg = <0>;
            clock-frequency = <120000000>;
        };
    };

    /* 时钟树 */
    sysclk: clock-system {
        compatible = "fixed-clock";
        clock-frequency = <120000000>;
    };
};

/* UART节点 - 基础定义，驱动完成后再完善 */
&uart1 {
    status = "okay";
};
EOF

# 创建设备树覆盖文件
cat > bk7258_evb/dts/bk7258_evb-pinctrl.dtsi << 'EOF'
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

/ {
    /* 引脚控制定义 - 驱动完善后添加具体配置 */
};

/* UART节点定义 - 占位符 */
&uart1 {
    /* TODO: 添加具体UART配置 */
};
EOF
```

## 8. 添加开发板到构建系统

```bash
cd /workspace/zephyr-workspace/zephyr/boards/arm

# 编辑boards/arm/Kconfig，添加开发板
cat >> Kconfig << 'EOF'

source "boards/arm/bk7258_evb/Kconfig.board"
EOF
```

## 9. 测试编译

### 基础编译测试

```bash
cd /workspace/zephyr-workspace/zephyr

# 尝试编译hello_world（可能会失败，但能看到缺少什么）
cd samples/hello_world
west build -b bk7258_evb -p always
```

### 预期编译错误及解决

#### 错误1: "undefined reference to `z_arm_interrupt_init'"

**原因**: 中断函数未正确链接
**解决**: 检查irq.c是否正确编译

#### 错误2: "missing device tree binding"

**原因**: 设备树文件缺少绑定文件
**解决**: 需要创建设备树绑定文件（下一步处理）

#### 错误3: "memory region overflow"

**原因**: 内存区域配置不当
**解决**: 调整linker.ld中的内存区域大小

## 移植步骤总结

1. ✅ **创建目录结构** - 完成
2. ✅ **添加配置文件** - 完成
3. ✅ **添加到构建系统** - 完成
4. ✅ **创建测试开发板** - 完成
5. 🔄 **测试编译** - 下一步
6. 🔄 **创建设备树绑定** - 待完成
7. 🔄 **完善中断和时钟实现** - 待完成

## 参考实现

可以作为参考的SoC移植：
- Nordic nRF5340 (同样使用Cortex-M33)
- STM32H7系列
- 其他ARM Cortex-M33芯片

## 下一步

完成SoC基础移植后：
1. 测试编译hello_world示例
2. 解决编译错误
3. 进入 [开发板移植](05-board-port.md) 配置具体的开发板支持

## 常用调试命令

```bash
# 查看编译日志
west build -b bk7258_evb --verbose

# 清理构建
west build -b bk7258_evb -p always

# 查看链接脚本
cat build/zephyr/zephyr.map | grep -E "(MEMORY|REGION)"

# 查看设备树
cat build/zephyr/zephyr.dts
```
