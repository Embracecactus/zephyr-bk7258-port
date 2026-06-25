# SoC基础移植后续步骤

## 当前状态

已完成SoC基础移植的骨架文件：
- ✅ Kconfig配置
- ✅ CMakeLists.txt
- ✅ soc.h头文件
- ✅ 链接脚本
- ✅ soc.c初始化代码
- ✅ startup.c启动代码

## 下一步工作

### 1. 完善中断处理 (irq.c)

#### 创建基础irq.c

```bash
cd /workspace/zephyr-workspace/zephyr/soc/beken/bk7258/src

cat > irq.c << 'EOF'
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/irq.h>
#include <zephyr/arch/cpu.h>

/* 中断数量定义 - 需要根据BK7258实际中断数量调整 */
#define BK7258_IRQ_COUNT 64

void z_arm_interrupt_init(void)
{
    /* NVIC配置 */
    NVIC_SetPriorityGrouping(NVIC_PRIORITYGROUP_4);
    NVIC_EnableIRQ(NonMaskableInt_IRQn);
}

void z_arm_irq_enable(unsigned int irq)
{
    NVIC_EnableIRQ(irq);
}

void z_arm_irq_disable(unsigned int irq)
{
    NVIC_DisableIRQ(irq);
}
EOF
```

### 2. 完善时钟配置 (clock.c)

#### 参考ARMINO SDK时钟配置

```bash
# 查看ARMINO SDK时钟配置
cat /workspace/bk_idk/middleware/soc/bk7258/bk7258.defconfig | grep -E "(XTAL|DCO|CLOCK)"

# 查看时钟相关文件
ls /workspace/bk_idk/middleware/soc/bk7258/hal/
```

#### 创建clock.c

```bash
cd /workspace/zephyr-workspace/zephyr/soc/beken/bk7258/src

cat > clock.c << 'EOF'
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/drivers/clock_control.h>

/* BK7258时钟定义 */
#define BK7258_XTAL_FREQ    26000000  /* 26MHz外部晶振 */
#define BK7258_DCO_FREQ     120000000 /* 120MHz系统时钟 */

static int beken_clock_init(void)
{
    /* TODO: 实现具体的时钟初始化 */
    /* 参考 ARMINO SDK 的时钟配置 */
    return 0;
}

SYS_INIT(beken_clock_init, PRE_KERNEL_1, 0);
EOF
```

### 3. 集成到Zephyr构建系统

#### 添加SoC到Kconfig树

```bash
# 在soc/Kconfig中添加beken厂商
cd /workspace/zephyr-workspace/zephyr/soc
cat >> Kconfig << 'EOF'

source "soc/beken/Kconfig"
EOF

# 创建beken厂商Kconfig
mkdir -p beken
cat > beken/Kconfig << 'EOF'
# SPDX-License-Identifier: Apache-2.0

source "soc/beken/bk7258/Kconfig"
EOF
```

### 4. 创建临时开发板定义（用于测试）

> **重要**：Zephyr 开发板按**厂商**组织，不是按架构组织。

为了测试SoC支持，需要创建一个临时开发板：

```bash
cd /workspace/zephyr-workspace/zephyr/boards

# 创建厂商目录（如果不存在）
mkdir -p beken/bk7258_evb/{dts,doc}

# 创建开发板Kconfig.bk7258_evb（注意命名！）
cat > beken/bk7258_evb/Kconfig.bk7258_evb << 'EOF'
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config BOARD_BK7258_EVB
    bool "BK7258 EVB"
    depends on SOC_SERIES_BEKEN_BK7258
EOF

# 创建开发板defconfig
cat > beken/bk7258_evb/bk7258_evb_defconfig << 'EOF'
# BK7258 EVB 配置

CONFIG_ARM=y
CONFIG_CPU_CORTEX_M33=y
CONFIG_SOC_SERIES="beken-bk7258"

# 基础配置
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000
CONFIG_MAIN_STACK_SIZE=4096
CONFIG_IDLE_STACK_SIZE=1024
CONFIG_ISR_STACK_SIZE=2048

# 串口（暂时禁用，驱动完成后再启用）
# CONFIG_UART_CONSOLE=y
EOF

# 创建设备树文件
cat > beken/bk7258_evb/dts/bk7258_evb.dts << 'EOF'
/dts-v1/;
#include <arm/armv8-m.dtsi>

/ {
    model = "BK7258 EVB";
    compatible = "beken,bk7258-evb";

    chosen {
        zephyr,console = &uart1;
    };

    cpus {
        #address-cells = <1>;
        #size-cells = <0>;

        cpu@0 {
            compatible = "arm,cortex-m33";
            reg = <0>;
        };
    };
};
EOF
```

### 5. 测试编译

```bash
cd /workspace/zephyr-workspace/zephyr

# 尝试编译hello_world（可能会失败，但能看到缺少什么）
cd samples/hello_world
west build -b bk7258_evb
```

## 参考ARMINO SDK的关键文件

在完善移植时，参考以下ARMINO SDK文件：

### 时钟配置
```bash
/workspace/bk_idk/middleware/soc/bk7258/bk7258.defconfig
/workspace/bk_idk/middleware/soc/bk7258/hal/
```

### 中断配置
```bash
/workspace/bk_idk/middleware/soc/bk7258/interrupts.c
/workspace/bk_idk/middleware/soc/bk7258/interrupts.h
```

### 内存配置
```bash
/workspace/bk_idk/middleware/soc/bk7258/bk7258_bsp.ld
```

### 寄存器定义
```bash
/workspace/bk_idk/include/soc/bk7258/soc.h
/workspace/bk_idk/include/soc/bk7258/reg_base.h
```

## 常见编译错误及解决

### 错误1: "undefined reference to `z_arm_interrupt_init'"

**原因**: 中断函数未正确实现
**解决**: 检查irq.c是否正确实现并编译

### 错误2: "memory region overflow"

**原因**: 内存区域配置不当
**解决**: 调整linker.ld中的内存区域大小

### 错误3: "missing device tree binding"

**原因**: 设备树文件不完整
**解决**: 添加必要的设备树绑定文件

## 下一步

完成SoC基础移植后，进入：

1. **开发板移植** - 创建完整的T5-E1-IPEX开发板支持
2. **UART驱动** - 实现串口输出（调试必需）
3. **GPIO驱动** - 基础IO控制

## 提交进度

完成这些步骤后：

```bash
cd /workspace/zephyr-workspace/zephyr
git add soc/beken/bk7258/
git add boards/beken/bk7258_evb/
git commit -s -m "soc: arm: add BK7258 SoC basic support"
```
