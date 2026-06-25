# 测试验证

## 测试策略

### 测试层级

```
┌─────────────────────────────────────┐
│  应用层测试 (Application Tests)      │
│  - samples/ 中的示例程序             │
└─────────────────────────────────────┘
           ↓
┌─────────────────────────────────────┐
│  驱动层测试 (Driver Tests)           │
│  - tests/drivers/ 中的单元测试       │
└─────────────────────────────────────┘
           ↓
┌─────────────────────────────────────┐
│  SoC层测试 (SoC Tests)              │
│  - 中断、内存、时钟测试              │
└─────────────────────────────────────┘
           ↓
┌─────────────────────────────────────┐
│  硬件层测试 (Hardware Tests)         │
│  - 硬件连接、电源、时钟验证          │
└─────────────────────────────────────┘
```

## 硬件准备

### 必需硬件

- BK7258开发板或T5-E1-IPEX模组
- USB转串口模块（调试输出）
- J-Link或OpenOCD调试器（可选）

### 连接方式

```
BK7258开发板
    │
    ├─ UART1 ──────→ USB转串口 ──→ PC (调试输出)
    ├─ SWD接口 ─────→ J-Link ────→ PC (调试/烧录)
    └─ 电源 ─────────→ 5V/3.3V
```

## 第一阶段：基础功能测试

### 1. 编译测试

确保所有示例程序能成功编译：

```bash
# Hello World
west build -b tuya_t5_e1_ipex samples/hello_world
west flash

# Blinky (LED)
west build -b tuya_t5_e1_ipex samples/basic/blinky
west flash

# UART回显
west build -b tuya_t5_e1_ipex samples/uart/echo
west flash
```

### 2. 启动测试

验证系统正常启动：

```c
/* tests/kernel/startup/startup.c */
void test_main(void)
{
    /* 验证内核启动 */
    zassert_true(k_is_running(), "Kernel not running");

    /* 验证中断工作 */
    zassert_true(z_interrupt_is_enabled(), "Interrupts disabled");

    /* 验证堆初始化 */
    zassert_not_equal(k_heap_system_heap(), NULL, "Heap not initialized");
}
```

### 3. 内存测试

验证内存配置正确：

```c
/* tests/kernel/mmemory/mheap.c */
void test_heap_bounds(void)
{
    /* 测试堆边界检测 */
    char *buf = k_malloc(100);
    zassert_not_null(buf, "Heap allocation failed");
    k_free(buf);
}

void test_memory_regions(void)
{
    /* 验证SRAM和PSRAM访问 */
    volatile uint32_t *sram = (uint32_t *)0x22000000;
    volatile uint32_t *psram = (uint32_t *)0x60000000;

    *sram = 0x12345678;
    zassert_equal(*sram, 0x12345678, "SRAM access failed");

    *psram = 0xABCDEF00;
    zassert_equal(*psram, 0xABCDEF00, "PSRAM access failed");
}
```

## 第二阶段：外设驱动测试

### UART测试

```c
/* tests/drivers/uart/uart_bk7258.c */
void test_uart_poll_out(void)
{
    const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(uart1));
    char test_str[] = "UART Test\r\n";

    zassert_true(device_is_ready(uart), "UART not ready");

    for (int i = 0; i < sizeof(test_str); i++) {
        uart_poll_out(uart, test_str[i]);
    }
}

void test_uart_poll_in(void)
{
    const struct device *uart = DEVICE_DT_GET(DT_NODELABEL(uart1));
    unsigned char c;

    /* 需要外部输入 */
    int ret = uart_poll_in(uart, &c);
    zassert_true(ret >= 0, "UART poll in failed");

    /* 回显 */
    uart_poll_out(uart, c);
}
```

### GPIO测试

```c
/* tests/drivers/gpio/gpio_bk7258.c */
void test_gpio_output(void)
{
    const struct device *gpio = DEVICE_DT_GET(DT_NODELABEL(gpioa));
    const uint32_t pin = DT_GPIO_PIN(DT_NODELABEL(led0), gpios);

    zassert_true(device_is_ready(gpio), "GPIO not ready");

    /* 配置为输出 */
    zassert_ok(gpio_pin_configure(gpio, pin, GPIO_OUTPUT));

    /* 设置高电平 */
    zassert_ok(gpio_pin_set_raw(gpio, pin, 1));

    /* 设置低电平 */
    zassert_ok(gpio_pin_set_raw(gpio, pin, 0));
}
```

### 中断测试

```c
/* tests/kernel/interrupt/interrupt_bk7258.c */

static volatile bool irq_triggered = false;
static void test_irq_handler(const void *data)
{
    irq_triggered = true;
}

void test_external_interrupt(void)
{
    const struct device *gpio = DEVICE_DT_GET(DT_NODELABEL(gpioa));
    const uint32_t pin = DT_GPIO_PIN(DT_NODELABEL(button0), gpios);

    zassert_ok(gpio_pin_configure(gpio, pin, GPIO_INPUT));
    zassert_ok(gpio_pin_interrupt_configure(gpio, pin,
                                          GPIO_INT_EDGE_TO_ACTIVE));

    gpio_init_callback(&gpio_cb, test_irq_handler, BIT(pin));
    zassert_ok(gpio_add_callback(gpio, pin, &gpio_cb));

    /* 触发中断，验证处理 */
    k_sleep(K_SECONDS(1));
    zassert_true(irq_triggered, "IRQ not triggered");
}
```

## 第三阶段：高级功能测试

### 时钟测试

```c
/* tests/kernel/clock/clock_bk7258.c */
void test_system_clock(void)
{
    uint32_t freq = sys_clock_hw_cycles_per_sec();
    zassert_equal(freq, 120000000, "System clock incorrect");
}

void test_timer(void)
{
    k_timeout_t timeout = Z_TIMEOUT_MS(100);
    int64_t start = k_uptime_get();
    k_sleep(timeout);
    int64_t end = k_uptime_get();

    zassert_true((end - start) >= 100, "Timer too fast");
    zassert_true((end - start) < 150, "Timer too slow");
}
```

### DMA测试

```c
/* tests/drivers/dma/dma_bk7258.c */
void test_dma_transfer(void)
{
    const struct device *dma = DEVICE_DT_GET(DT_NODELABEL(dma0));

    uint8_t src_buf[64] = {0};
    uint8_t dst_buf[64] = {0};

    /* 填充测试数据 */
    for (int i = 0; i < 64; i++) {
        src_buf[i] = i;
    }

    /* 配置DMA传输 */
    struct dma_config config = {
        .source_data_size = 1,
        .dest_data_size = 1,
        .source_burst_length = 1,
        .dest_burst_length = 1,
        /* ... */
    };

    zassert_ok(dma_config(dma, 0, &config));
    zassert_ok(dma_reload(dma, 0, src_buf, dst_buf, 64));

    /* 等待完成 */
    zassert_ok(dma_start(dma, 0));
    k_sleep(K_MSEC(100));

    /* 验证数据 */
    zassert_mem_equal(src_buf, dst_buf, 64, "DMA data mismatch");
}
```

## 第四阶段：集成测试

### 网络功能测试（后期）

```c
/* tests/net/wifi/wifi_bk7258.c */
void test_wifi_scan(void)
{
    /* WiFi扫描测试 */
}

void test_wifi_connect(void)
{
    /* WiFi连接测试 */
}
```

### BLE功能测试（后期）

```c
/* tests/bluetooth/bt_bk7258.c */
void test_bt_init(void)
{
    /* BLE初始化测试 */
}

void test_bt_adv(void)
{
    /* BLE广播测试 */
}
```

## 测试运行

### 单个测试

```bash
# 运行特定测试
west build -b tuya_t5_e1_ipex tests/drivers/uart/uart_bk7258
west flash
west attach
```

### 批量测试

```bash
# 使用twister运行所有测试
west twister -b tuya_t5_e1_ipex -v
```

### 持续集成

创建GitHub Actions工作流：

```yaml
name: BK7258 Tests
on: [push, pull_request]
jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Install dependencies
        run: |
          wget https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v0.16.7.1/zephyr-sdk-0.16.7.1_linux-x86_64.tar.xz
          tar xvf zephyr-sdk-0.16.7.1_linux-x86_64.tar.xz
      - name: Run tests
        run: |
          west twister -b tuya_t5_e1_ipex -v
```

## 调试技巧

### 1. 使用QEMU（不可用）

BK7258不支持QEMU，必须使用真实硬件。

### 2. 使用OpenOCD

```bash
openocd -f interface/jlink.cfg -f target/bk7258.cfg
```

### 3. 使用GDB

```bash
arm-zephyr-eabi-gdb build/zephyr/zephyr.elf
(gdb) target remote :3333
(gdb) load
(gdb) continue
```

### 4. 日志调试

```c
#include <zephyr/logging/log.h>
LOG_MODULE_REGISTER(test, LOG_LEVEL_DBG);

void test_function(void)
{
    LOG_INF("Testing function");
    LOG_DBG("Debug info: %d", some_value);
}
```

## 测试检查清单

### 基础测试

- [ ] 系统能正常启动
- [ ] 中断系统工作正常
- [ ] 内存(SRAM/PSRAM)访问正常
- [ ] 时钟配置正确

### 外设测试

- [ ] UART发送/接收正常
- [ ] GPIO输入/输出正常
- [ ] I2C通信正常
- [ ] SPI通信正常
- [ ] 定时器工作正常
- [ ] 看门狗工作正常

### 高级测试

- [ ] DMA传输正常
- [ ] PWM输出正常
- [ ] ADC采样正常
- [ ] WiFi连接正常（后期）
- [ ] BLE工作正常（后期）

## 性能测试

### 中断延迟

```c
void test_interrupt_latency(void)
{
    /* GPIO触发→中断处理的时间 */
}
```

### 吞吐量测试

```c
void test_uart_throughput(void)
{
    /* UART最大传输速率测试 */
}
```

### 功耗测试

使用功耗分析仪测量：
- 运行模式电流
- 深度睡眠电流
- 唤醒时间

## 稳定性测试

### 长时间运行

```bash
# 72小时稳定性测试
while true; do
    west flash
    west attach
    # 等待运行
    sleep 3600
done
```

### 压力测试

```c
/* 高频中断测试 */
/* 大量内存分配/释放测试 */
/* 网络流量压力测试 */
```

## 文档记录

记录测试结果：

```
测试日期: YYYY-MM-DD
测试者: XXX
测试硬件: BK7258 EVB

测试项                结果    备注
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
系统启动              PASS    启动时间200ms
UART输出              PASS    波特率460800
GPIO控制              PASS    LED闪烁正常
I2C通信               FAIL    需要检查时序
...
```

## 下一步

测试通过后，进入 [上游贡献](08-upstreaming.md) 提交到Zephyr官方。
