# 开发板移植

## 开发板信息

我们将为涂鸦 T5-E1-IPEX 模组创建开发板定义：

| 项目 | 信息 |
|------|------|
| 开发板名称 | tuya_t5_e1_ipex |
| 芯片 | BK7258 |
| 串口 | UART1 @ 460800 baud |
| Flash | 4MB |
| RAM | 256KB SRAM + PSRAM |

## 目录结构

> **重要**：开发板必须按**厂商**组织，使用芯片厂商 `beken`

```
zephyr/boards/beken/tuya_t5_e1_ipex/
├── board.c
├── board.yaml
├── board.cmake
├── Kconfig.tuya_t5_e1_ipex
├── Kconfig.defconfig
├── doc/
│   └── tuya_t5_e1_ipex.rst
├── dts/
│   ├── tuya_t5_e1_ipex.dts
│   └── tuya_t5_e1_ipex-pinctrl.dtsi
└── support/
    └── setup.sh
```

## 1. 开发板配置

### `Kconfig.tuya_t5_e1_ipex`（注意命名！）

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

config BOARD_TUYA_T5_E1_IPEX
    bool "Tuya T5-E1-IPEX Module"
    depends on SOC_SERIES_BEKEN_BK7258
    select SOC_PART_NUMBER_BK7258
```

### `Kconfig.defconfig`

```kconfig
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

if BOARD_TUYA_T5_E1_IPEX

config BOARD
    default "tuya_t5_e1_ipex"

if UART_CONSOLE

config UART_1
    select UART_INTERRUPT_DRIVEN

config UART_1_NRF_PARITY_BIT
    default 0

endif # UART_CONSOLE

config BT
    default y

config BT_HCI
    default y

config WIFI
    default y

endif # BOARD_TUYA_T5_E1_IPEX
```

## 2. 设备树

### `dts/tuya_t5_e1_ipex.dts`

```dts
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

/dts-v1/;
#include <arm/armv8-m.dtsi>
#include <tuya_t5_e1_ipex-pinctrl.dtsi>

/ {
    model = "Tuya T5-E1-IPEX Module";
    compatible = "tuya,t5-e1-ipex";

    chosen {
        zephyr,console = &uart1;
        zephyr,shell-uart = &uart1;
        zephyr,uart-mcumgr = &uart1;
        zephyr,bt-mon-uart = &uart1;
        zephyr,bt-c2h-uart = &uart1;
    };

    cpus {
        #address-cells = <1>;
        #size-cells = <0>;

        cpu@0 {
            compatible = "arm,cortex-m33";
            reg = <0>;
        };

        /* 从核暂时不支持 */
    };

    /* 时钟树 */
    clk_26m: clock-26m {
        compatible = "fixed-clock";
        clock-frequency = <26000000>;
    };

    sysclk: clock-system {
        compatible = "fixed-clock";
        clock-frequency = <120000000>;
    };

    /* Flash分区 */
    soc {
        flash0: flash@0 {
            compatible = "soc-nv-flash";
            reg = <0x0 0x400000>;
            erase-block-size = <4096>;
            write-block-size = <4>;

            partitions {
                compatible = "fixed-partitions";
                #address-cells = <1>;
                #size-cells = <1>;

                partition_0: partition@0 {
                    label = "bootloader";
                    reg = <0x00000000 0x20000>;
                    read-only;
                };

                partition_1: partition@20000 {
                    label = "mcuboot";
                    reg = <0x00020000 0x20000>;
                };

                partition_2: partition@40000 {
                    label = "firmware";
                    reg = <0x00040000 0x3c0000>;
                };
            };
        };
    };
};

&uart1 {
    status = "okay";
    current-speed = <460800>;
    pinctrl-0 = &uart1_default;
    pinctrl-names = "default";
};

/* 外设节点待添加 */
```

### `dts/tuya_t5_e1_ipex-pinctrl.dtsi`

```dts
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/dt-bindings/gpio/gpio.h>

/ {
    soc {
        uart1: serial@... {
            compatible = "beken,bk7258-uart";
            reg = <0x... 0x1000>;
            interrupts = <...>;
            status = "disabled";
        };
    };

    pinctrl: pinctrl {
        compatible = "beken,bk7258-pinctrl";

            uart1_default: uart1_default {
                group1 {
                    psels = <...>;
                    drive-strength = "medium";
                };
            };
    };
};
```

## 3. 开发板代码

### `board.c`

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/init.h>
#include <zephyr/sys/printk.h>

static int tuya_t5_e1_ipex_init(void)
{
    printk("Tuya T5-E1-IPEX Board Init\n");

    /* 开发板特定的初始化 */

    return 0;
}

SYS_INIT(tuya_t5_e1_ipex_init, POST_KERNEL, CONFIG_KERNEL_INIT_PRIORITY_DEFAULT);
```

## 4. 默认配置

创建 `boards/beken/tuya_t5_e1_ipex/tuya_t5_e1_ipex_defconfig`：

```conf
# Tuya T5-E1-IPEX 配置

# ARM选项
CONFIG_ARM=y
CONFIG_CPU_CORTEX_M33=y

# 系统选项
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000

# 串口控制台
CONFIG_UART_CONSOLE=y
CONFIG_UART_1=y
CONFIG_UART_INTERRUPT_DRIVEN=y

# 内存
CONFIG_MAIN_STACK_SIZE=4096
CONFIG_IDLE_STACK_SIZE=1024
CONFIG_ISR_STACK_SIZE=2048

# 外设
CONFIG_GPIO=y
CONFIG_I2C=y
CONFIG_SPI=y

# 网络（初始禁用，驱动完成后启用）
# CONFIG_WIFI=n
# CONFIG_BT=n
```

## 5. 构建支持

### `board.cmake`

```cmake
# SPDX-License-Identifier: Apache-2.0

board_set_flashinfo(tuya_t5_e1_ipex
    FLASH_ID "BK7258"
    FLASH_SIZE 4096
    FLASH_PAGE_SIZE 4096
    FLASH_ERASE_SIZE 4096
    FLASH_WRITE_SIZE 4
)
```

### `board.yaml`

```yaml
identifier: tuya_t5_e1_ipex
name: Tuya T5-E1-IPEX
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
  - i2c
  - spi
  - pwm
  - watchdog
```

## 测试

```bash
# 编译hello_world
west build -b tuya_t5_e1_ipex samples/hello_world

# 编译blink
west build -b tuya_t5_e1_ipex samples/basic/blinky

# 运行测试
west build -b tuya_t5_e1_ipex samples/subsys/testsuite/ztest
```

## 下一步

完成开发板移植后，进入 [外设驱动](06-peripheral-drivers.md) 开发设备驱动。
