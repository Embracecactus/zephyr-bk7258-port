# 外设驱动

## 驱动开发优先级

按Zephyr移植的MVP(最小可用产品)原则，外设驱动分阶段实现：

### 第一阶段：基础外设 (必需)
- [x] UART (串口输出)
- [x] GPIO (基础IO控制)
- [ ] 中断控制器(NVIC)
- [ ] 定时器(SysTick)
- [ ] 看门狗

### 第二阶段：通信外设
- [ ] I2C
- [ ] SPI
- [ ] DMA

### 第三阶段：高级外设
- [ ] PWM
- [ ] ADC
- [ ] I2S (音频)
- [ ] SDIO
- [ ] USB

### 第四阶段：网络外设
- [ ] Wi-Fi驱动
- [ ] BLE驱动

## UART驱动

### 参考ARMINO SDK

**文件位置**: `bk_idk/middleware/driver/bk7258/uart/`

关键文件：
- `uart_driver.c` - UART驱动实现
- `reg_uart.h` - 寄存器定义

### Zephyr驱动结构

```
zephyr/drivers/serial/
├── uart_beken_bk7258.c
└── Kconfig
```

### 基础实现框架

```c
/*
 * Copyright (c) 2026 BK7258 Zephyr Port Contributors
 * SPDX-License-Identifier: Apache-2.0
 */

#include <zephyr/kernel.h>
#include <zephyr/drivers/uart.h>
#include <soc.h>

#define DT_DRV_COMPAT beken_bk7258_uart

struct uart_bk7258_config {
    uint32_t reg;
    uint32_t clock_freq;
    void (*irq_config_func)(const struct device *dev);
};

struct uart_bk7258_data {
    uart_irq_callback_user_data_t callback;
    void *user_data;
};

static int uart_bk7258_init(const struct device *dev)
{
    const struct uart_bk7258_config *config = dev->config;

    /* TODO: 时钟使能 */
    /* TODO: 引脚复用配置 */
    /* TODO: 波特率配置 */

    return 0;
}

static void uart_bk7258_poll_out(const struct device *dev, unsigned char c)
{
    /* TODO: 实现轮询发送 */
}

static int uart_bk7258_poll_in(const struct device *dev, unsigned char *c)
{
    /* TODO: 实现轮询接收 */
    return 0;
}

static const struct uart_driver_api uart_bk7258_driver_api = {
    .poll_out = uart_bk7258_poll_out,
    .poll_in = uart_bk7258_poll_in,
    /* TODO: 添加更多API */
};

#define UART_BK7258_INIT(inst)                                    \
    static struct uart_bk7258_data uart_bk7258_data_##inst;      \
                                                                    \
    static const struct uart_bk7258_config uart_bk7258_config_##inst = { \
        .reg = DT_INST_REG_ADDR(inst),                           \
        .clock_freq = DT_INST_PROP(inst, clock_frequency),        \
    };                                                            \
                                                                   \
    DEVICE_DT_INST_DEFINE(inst,                                   \
        uart_bk7258_init,                                        \
        NULL,                                                    \
        &uart_bk7258_data_##inst,                                \
        &uart_bk7258_config_##inst,                              \
        PRE_KERNEL_1,                                            \
        CONFIG_SERIAL_INIT_PRIORITY,                             \
        &uart_bk7258_driver_api                                  \
    );

DT_INST_FOREACH_STATUS_OKAY(UART_BK7258_INIT)
```

### 寄存器映射

从ARMINO SDK的 `reg_uart.h` 获取寄存器定义：

```c
/* UART寄存器基地址 - 需要根据手册确认 */
#define BK7258_UART1_BASE   0x...
#define BK7258_UART2_BASE   0x...

/* 关键寄存器 */
#define UART_DATA_REG   0x00
#define UART_STATE_REG  0x04
#define UART_CTRL_REG   0x08
```

## GPIO驱动

### 参考ARMINO SDK

**文件位置**: `bk_idk/middleware/driver/bk7258/gpio/`

### Zephyr驱动结构

```
zephyr/drivers/gpio/
├── gpio_beken_bk7258.c
└── Kconfig
```

### 基础实现

```c
#define DT_DRV_COMPAT beken_bk7258_gpio

struct gpio_bk7258_config {
    uint32_t reg;
    uint32_t port_num;
};

static int gpio_bk7258_init(const struct device *dev)
{
    /* GPIO初始化 */
    return 0;
}

static int gpio_bk7258_port_get_raw(const struct device *dev,
                                     uint32_t *value)
{
    /* 读取GPIO状态 */
    return 0;
}

static int gpio_bk7258_port_set_raw(const struct device *dev,
                                     uint32_t value)
{
    /* 设置GPIO状态 */
    return 0;
}

static const struct gpio_driver_api gpio_bk7258_driver_api = {
    .port_get_raw = gpio_bk7258_port_get_raw,
    .port_set_raw = gpio_bk7258_port_set_raw,
    /* TODO: 添加更多API */
};
```

## 中断控制器

### ARM Cortex-M33 NVIC

BK7258使用ARM标准的NVIC，Zephyr已有支持，只需配置中断数量：

```c
/* 在soc.c中 */
#define BK7258_IRQ_COUNT  64  /* 根据实际调整 */

void z_arm_interrupt_init(void)
{
    /* NVIC初始化 */
    NVIC_SetPriorityGrouping(NVIC_PRIORITYGROUP_4);
}
```

## 定时器

### SysTick

使用Cortex-M33内置SysTick：

```c
/* 在soc.c中 */
void z_clock_init(void)
{
    /* SysTick已由ARM核心代码处理 */
}
```

### 通用定时器

后续实现，参考 `bk_idk/middleware/driver/bk7258/timer/`

## I2C驱动

### 寄存器定义

从ARMINO SDK的 `reg_i2c.h` 获取。

### 基础框架

```c
#define DT_DRV_COMPAT beken_bk7258_i2c

struct i2c_bk7258_config {
    uint32_t reg;
    uint32_t clock_freq;
};

static int i2c_bk7258_init(const struct device *dev)
{
    /* I2C初始化 */
    return 0;
}

static int i2c_bk7258_configure(const struct device *dev,
                                uint32_t dev_config)
{
    /* I2C配置 */
    return 0;
}

static int i2c_bk7258_transfer(const struct device *dev,
                               struct i2c_msg *msgs,
                               uint8_t num_msgs,
                               uint16_t addr)
{
    /* I2C传输 */
    return 0;
}

static const struct i2c_driver_api i2c_bk7258_driver_api = {
    .configure = i2c_bk7258_configure,
    .transfer = i2c_bk7258_transfer,
};
```

## SPI驱动

### 参考SDK

**文件位置**: `bk_idk/middleware/driver/bk7258/spi/`

## DMA驱动

### 参考SDK

**文件位置**: `bk_idk/middleware/driver/bk7258/dma/`

### Zephyr DMA

```c
#define DT_DRV_COMPAT beken_bk7258_dma

/* DMA通道映射 */
#define BK7258_DMA_CHANNEL_COUNT  16
```

## 网络外设（后期）

### Wi-Fi驱动

这是最复杂的部分，涉及：

1. **硬件接口**
   - Wi-Fi芯片寄存器访问
   - 中断处理
   - DMA传输

2. **固件接口**
   - Wi-Fi固件加载
   - 命令/响应协议
   - 事件处理

3. **网络协议栈**
   - 与Zephyr网络栈对接
   - LwIP集成

### BLE驱动

参考 `bk_idk/middleware/driver/bk7258/bt/` 目录。

## 开发建议

### 1. 从ARMINO SDK迁移

可以参考以下策略：
- **寄存器定义**: 直接复用 `include/soc/bk7258/reg_*.h`
- **底层操作**: 参考SDK驱动但适配Zephyr API
- **时钟控制**: 使用Zephyr时钟框架

### 2. 测试驱动

每个驱动开发完成后：

```c
/* tests/drivers/uart/uart_bk7258 */
void test_uart_poll_out(void)
{
    const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(uart1));
    z_assert_true(device_is_ready(uart));

    uart_poll_out(uart, 'A');
}

void test_uart_poll_in(void)
{
    /* 测试接收 */
}
```

### 3. 性能优化

- 使用DMA减少CPU占用
- 中断驱动提高响应速度
- 低功耗模式支持

## 参考资源

- [Zephyr外设驱动指南](https://docs.zephyrproject.org/latest/drivers/index.html)
- [Zephyr UART驱动](https://docs.zephyrproject.org/latest/drivers/uart.html)
- 类似芯片驱动（参考nordic、stm32实现）

## 下一步

驱动开发完成后，进入 [测试验证](07-testing.md) 确保功能正常。
