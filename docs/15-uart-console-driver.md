# 阶段 9.4：UART driver / Zephyr console 最小化学习

> 本文记录 BK7258/T5AI 在已经验证 `k_sleep()` / SysTick / scheduler 基础链路后，进入 UART driver / Zephyr console 正式化前的学习结论。
>
> 本阶段先学习和制定最小实践方案，不直接修改实践代码。

---

## 1. 当前状态

当前串口输出已经稳定：

```text
BL
APP?
OK
JMP
RP
>>> BK7258 Zephyr hello_world ALIVE <<<
tick
tick
tick ...
```

当前 `main.c` 已经使用：

```c
while (1) {
    bk_uart0_puts("tick\n");
    k_sleep(K_MSEC(1000));
}
```

说明：

```text
main thread -> k_sleep -> SysTick -> scheduler -> idle/wakeup
```

基础链路已经通过。

但是当前 UART 输出仍然不是 Zephyr UART driver / console，而是应用里直接写 BK7258 UART1 FIFO 寄存器：

```c
#define BK_UART1_BASE       0x45830000U
#define BK_UART1_FIFO_PORT  (BK_UART1_BASE + 0x07U * 4U)
#define BK_UART1_FIFO_STATUS (BK_UART1_BASE + 0x06U * 4U)
#define BK_UART1_TX_FULL_BIT (1U << 16)

while (((*fifo_sts) & BK_UART1_TX_FULL_BIT) && timeout--) {
}
*fifo_port = (uint32_t)c & 0xff;
```

当前 `.config` 也明确显示：

```text
# CONFIG_SERIAL is not set
# CONFIG_CONSOLE is not set
# CONFIG_CONSOLE_SUBSYS is not set
CONFIG_PRINTK=y
CONFIG_EARLY_CONSOLE=y
```

当前 `board.dts` 中也只是预留注释：

```dts
chosen {
    zephyr,flash = &flash0;
    zephyr,sram  = &sram0;
    /* zephyr,console = &uart1;  -- 等 UART 驱动完成后再启用 */
};
```

也就是说：

```text
现在能打印，是因为 main.c 临时 helper 可用；
不是因为 Zephyr console 已经打通。
```

---

## 2. 目标链路

下一阶段最终要从当前链路：

```text
main()
  -> bk_uart0_puts()
      -> bk_uart0_putc()
          -> 直接写 0x4583001C
```

逐步变成 Zephyr 标准链路：

```text
main()
  -> printk()
      -> Zephyr printk hook
          -> uart_console.c
              -> uart_poll_out(console_dev, c)
                  -> BK7258 UART driver .poll_out
                      -> 写 UART1 FIFO 0x4583001C
```

第一版只需要打通 TX polling 输出，不急着做 RX、中断、DMA、shell。

---

## 3. 专业词小白五问

### 3.1 UART

1. **这个词是什么意思？**

   UART 是一种最常见的串口通信硬件。它把 CPU 写进去的字节，按固定波特率从 TX 引脚一位一位发出去。

2. **为什么现在要看它？**

   当前所有启动成功证据都靠 UART1 打印。如果要让 Zephyr 正式化，不能永远在 `main.c` 里手写寄存器。

3. **正常应该是什么样？**

   正常 Zephyr 里，UART 应该是一个 `struct device`，由 devicetree 描述硬件地址，再由 driver 提供 `uart_poll_out()` 等 API。

4. **如果不正常说明什么？**

   - FIFO 写不出去：clock、pinmux、FIFO status 可能错。
   - driver 没被创建设备：DTS compatible、Kconfig、CMake 可能没接上。
   - console 没输出：`chosen zephyr,console` 或 `CONFIG_UART_CONSOLE` 可能没配好。

5. **下一步怎么验证？**

   先让 `printk("hello")` 能走 Zephyr console 从 UART1 输出。

---

### 3.2 Zephyr driver

1. **这个词是什么意思？**

   driver 是 Zephyr 用来管理硬件的一层代码。应用不直接写寄存器，而是调用统一 API；driver 负责把 API 翻译成具体芯片寄存器操作。

2. **为什么现在要看它？**

   当前 `main.c` 直接写寄存器，只适合 bring-up。正式移植需要让 Zephyr 知道 BK7258 有一个 UART1 设备。

3. **正常应该是什么样？**

   一个最小 UART driver 通常包含：

   ```text
   poll_out()
   poll_in()
   err_check()
   DEVICE_API(uart, ...)
   DEVICE_DT_INST_DEFINE(...)
   ```

4. **如果不正常说明什么？**

   - 编译不过：Kconfig/CMake/binding 没接好。
   - `device_is_ready()` false：driver init 失败。
   - `printk()` 无输出：console 可能没拿到正确 device。

5. **下一步怎么验证？**

   map 里应该能看到 `uart_bk7258_*` 符号；`.config` 应该有 `CONFIG_SERIAL=y`、`CONFIG_UART_BK7258=y`、`CONFIG_UART_CONSOLE=y`。

---

### 3.3 Zephyr console

1. **这个词是什么意思？**

   console 是 Zephyr 的“系统输出入口”。`printk()`、shell、日志系统可以通过 console 输出到 UART、RTT、RAM buffer 等后端。

2. **为什么现在要看它？**

   当前 `printk()` 没有接 UART。要恢复 Zephyr 原生 hello_world，就要让 `printk()` 输出到 UART1。

3. **正常应该是什么样？**

   `drivers/console/uart_console.c` 中：

   ```c
   static const struct device *const uart_console_dev =
       DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
   ...
   uart_poll_out(uart_console_dev, c);
   ...
   __printk_hook_install(console_out);
   ```

   也就是：console 从 devicetree 的 `chosen zephyr,console` 找 UART device，然后安装 printk hook。

4. **如果不正常说明什么？**

   - 没有 `zephyr,console`：构建期可能找不到 console device。
   - console device 不 ready：driver 没初始化成功。
   - `uart_poll_out` 未实现：UART driver API 不完整。

5. **下一步怎么验证？**

   DTS 里启用：

   ```dts
   chosen {
       zephyr,console = &uart1;
   };
   ```

   然后用 `printk()` 打印。

---

### 3.4 `printk()`

1. **这个词是什么意思？**

   `printk()` 是 Zephyr 内核/应用常用的轻量打印函数，类似裸机阶段的 `puts()`，但它可以接到 Zephyr console 后端。

2. **为什么现在要看它？**

   当前 `hello_world` 应该逐步从 `bk_uart0_puts()` 回到 Zephyr 原生：

   ```c
   printk("Hello World!\n");
   ```

3. **正常应该是什么样？**

   `printk()` 调用后，`uart_console.c` 的 `console_out()` 被调用，再调用 `uart_poll_out()`。

4. **如果不正常说明什么？**

   - `CONFIG_PRINTK` 没开。
   - console hook 没安装。
   - UART console 没启用。
   - UART driver 没 ready。

5. **下一步怎么验证？**

   保留临时 helper，同时加一行 `printk()` 做 A/B 对照。第一阶段不要直接删 helper。

---

### 3.5 devicetree / `chosen`

1. **这个词是什么意思？**

   devicetree 是 Zephyr 描述硬件的文件。`chosen` 是 devicetree 里“系统默认设备选择区”，比如默认 console、默认 flash、默认 sram。

2. **为什么现在要看它？**

   `uart_console.c` 不是手写用哪个 UART，而是通过：

   ```c
   DT_CHOSEN(zephyr_console)
   ```

   找到 console UART。

3. **正常应该是什么样？**

   需要有类似：

   ```dts
   uart1: serial@45830000 {
       compatible = "beken,bk7258-uart";
       reg = <0x45830000 0x100>;
       current-speed = <115200>;
       status = "okay";
   };

   chosen {
       zephyr,console = &uart1;
   };
   ```

4. **如果不正常说明什么？**

   - DTS 没有 UART 节点：driver 不会实例化。
   - compatible 不匹配 binding：Kconfig 的 `DT_HAS_...` 不会出现。
   - `chosen` 没指向 UART：console 找不到设备。

5. **下一步怎么验证？**

   构建后看：

   ```text
   build/zephyr/zephyr.dts
   build/zephyr/include/generated/zephyr/devicetree_generated.h
   .config
   ```

---

### 3.6 polling UART driver

1. **这个词是什么意思？**

   polling 是“轮询”。发送一个字节前，CPU 一直读状态寄存器，等 TX FIFO 不满，再写字节。

2. **为什么现在要看它？**

   当前临时 helper 已经是 polling 模式。最小 Zephyr driver 可以先复用这个思路，不引入中断。

3. **正常应该是什么样？**

   最小 `poll_out`：

   ```c
   while (TX FIFO full) {
   }
   write FIFO byte;
   ```

4. **如果不正常说明什么？**

   - 卡死在 while：TX full bit 判断可能反了，或 UART clock/pin/FIFO 状态不对。
   - 写了无输出：pinmux/pad/clock 可能没保持住。

5. **下一步怎么验证？**

   不先做 RX，不先做 IRQ，只验证 `uart_poll_out()` 能打印。

---

## 4. 当前源码/config 证据

### 4.1 当前 `main.c` 是临时 helper

文件：

```text
zephyr/samples/hello_world/src/main.c
```

当前输出路径直接写：

```text
UART1 base       = 0x45830000
FIFO port        = 0x4583001C
FIFO status      = 0x45830018
TX full bit      = bit16
```

### 4.2 当前 board DTS 还没有 UART 节点

文件：

```text
zephyr/boards/beken/bk7258_evb/bk7258_evb.dts
```

当前只有：

```dts
chosen {
    zephyr,flash = &flash0;
    zephyr,sram  = &sram0;
    /* zephyr,console = &uart1;  -- 等 UART 驱动完成后再启用 */
};
```

构建产物 `zephyr.dts` 也只显示 flash/sram chosen，没有 console。

### 4.3 当前 Kconfig 没开 serial/console

```text
# CONFIG_SERIAL is not set
# CONFIG_CONSOLE is not set
# CONFIG_CONSOLE_SUBSYS is not set
CONFIG_PRINTK=y
CONFIG_EARLY_CONSOLE=y
```

### 4.4 Zephyr console 如何接 printk

文件：

```text
zephyr/drivers/console/uart_console.c
```

关键逻辑：

```c
DEVICE_DT_GET(DT_CHOSEN(zephyr_console));
...
uart_poll_out(uart_console_dev, c);
...
__printk_hook_install(console_out);
```

所以 console 成功的前提是：

```text
1. DTS 有 zephyr,console = &uart1
2. &uart1 是 status = "okay"
3. compatible 对应的 UART driver 被编译
4. driver init 成功，device_is_ready() 为 true
5. driver API 实现 poll_out
```

### 4.5 Zephyr UART driver 最小形态

参考：`drivers/serial/uart_apbuart.c`

最小结构：

```text
poll_out()
poll_in()
err_check()
DEVICE_API(uart, ...)
DEVICE_DT_INST_DEFINE(...)
DT_INST_FOREACH_STATUS_OKAY(...)
```

`poll_out()` 的核心就是：

```c
while (TX FIFO full) {
}
write data register;
```

这和当前 `main.c` helper 逻辑一致。

---

## 5. 第一版最小实践方案

> 目标：只把 TX 输出从临时 helper 迁移到 Zephyr UART console。不要同时做 RX、中断、DMA、shell。

### 5.1 第 0 步：保留 fallback

第一轮不要删除 `bk_uart0_puts()`。建议保留它打印：

```text
HELPER
```

再用 `printk()` 打印：

```text
PRINTK
```

这样失败时能区分：

| 现象 | 判断 |
|---|---|
| `HELPER` 有，`PRINTK` 无 | UART 硬件没坏，是 console/driver 链路问题 |
| 两者都无 | UART clock/pin/FIFO 或启动链路出问题 |
| `PRINTK` 有 | console 链路打通 |

### 5.2 第 1 步：添加 devicetree binding

新增 binding 目标：

```text
dts/bindings/serial/beken,bk7258-uart.yaml
```

最小内容：

```yaml
compatible: "beken,bk7258-uart"
include: uart-controller.yaml

properties:
  reg:
    required: true
  current-speed:
    required: true
```

第一版可以不要求 `interrupts`，因为先只做 TX polling。

### 5.3 第 2 步：在 board DTS 加 UART1 节点和 chosen console

目标形态：

```dts
uart1: serial@45830000 {
    compatible = "beken,bk7258-uart";
    reg = <0x45830000 0x100>;
    current-speed = <115200>;
    status = "okay";
};

chosen {
    zephyr,flash = &flash0;
    zephyr,sram  = &sram0;
    zephyr,console = &uart1;
};
```

注意：

```text
GPIO0/1 pinmux 和 UART clock 当前仍由 soc_reset_hook 提前保持。
第一版先不要同时改 pinctrl/clock_control。
```

### 5.4 第 3 步：添加 Kconfig

目标：

```text
CONFIG_SERIAL=y
CONFIG_UART_BK7258=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y
CONFIG_PRINTK=y
```

最小 driver Kconfig 形态：

```kconfig
config UART_BK7258
    bool "BK7258 UART driver"
    default y
    depends on DT_HAS_BEKEN_BK7258_UART_ENABLED
    select SERIAL_HAS_DRIVER
```

第一版不要 `select SERIAL_SUPPORT_INTERRUPT`，因为暂时不做 RX IRQ。

### 5.5 第 4 步：添加 CMake 入口

`drivers/serial/CMakeLists.txt` 增加：

```cmake
zephyr_library_sources_ifdef(CONFIG_UART_BK7258 uart_bk7258.c)
```

### 5.6 第 5 步：添加最小 `uart_bk7258.c`

第一版只实现：

```text
poll_out
poll_in 返回 -1
err_check 返回 0
DEVICE_API(uart, ...)
DEVICE_DT_INST_DEFINE
```

核心寄存器继续使用已经验证过的：

```text
base        = 0x45830000
FIFO_STATUS = base + 0x18
FIFO_PORT   = base + 0x1C
TX_FULL_BIT = bit16
```

第一版 `poll_out()` 逻辑应等价于当前 helper：

```text
等待 TX FIFO 非满 -> 写 FIFO byte
```

### 5.7 第 6 步：最小 app 验证

第一轮 main 建议：

```c
bk_uart0_puts("HELPER\n");
printk("PRINTK\n");
while (1) {
    printk("tick\n");
    k_sleep(K_MSEC(1000));
}
```

不要直接改回原生 `printk("Hello World")`，先做 A/B 对照。

---

## 6. 验证方法

### 6.1 构建产物验证

构建后看 `.config`：

```text
CONFIG_SERIAL=y
CONFIG_UART_BK7258=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y
CONFIG_PRINTK=y
```

看 `zephyr.dts`：

```dts
uart1: serial@45830000 { ... status = "okay"; };
chosen { zephyr,console = &uart1; };
```

看 map：

```text
uart_bk7258_poll_out
uart_bk7258_init
uart_console_init
console_out
```

### 6.2 串口验证

成功最小输出：

```text
RP
HELPER
PRINTK
tick
tick
```

判断：

| 输出 | 说明 |
|---|---|
| `HELPER` | 旧临时 helper 仍可用 |
| `PRINTK` | Zephyr console -> UART driver 已通 |
| `tick` 持续 | console + k_sleep 同时可用 |

### 6.3 J-Link 验证

保留之前基础项：

```text
VTOR = 0x02010000
IPSR = 000 或偶尔在异常中
CONTROL = 0x02
SysTick CTRL = 0x7
```

新增可看：

```text
mem32 0x45830018,1  # UART1 FIFO_STATUS
mem32 0x44010030,1  # clock enable register
```

如果 `printk` 无输出，优先 halt 看 PC：

| PC 位置 | 说明 |
|---|---|
| `uart_bk7258_poll_out` | 已进 driver，查 FIFO status / TX full 判断 |
| `uart_console_init` | console 初始化阶段，查 device_is_ready |
| 不进 driver | Kconfig/DTS/chosen 可能没接上 |

---

## 7. 失败排查表

| 现象 | 优先判断 | 下一步 |
|---|---|---|
| 编译报找不到 `DT_CHOSEN(zephyr_console)` | DTS chosen 没配 | 检查 `zephyr,console = &uart1` |
| `CONFIG_UART_BK7258` 不出现 | binding compatible/Kconfig 没匹配 | 查 `DT_HAS_BEKEN_BK7258_UART_ENABLED` |
| map 没有 `uart_bk7258` | CMake/Kconfig 没接入 | 查 `drivers/serial/CMakeLists.txt` |
| `HELPER` 有，`PRINTK` 无 | console/driver 链路问题 | 查 `uart_console_init` 和 driver API |
| 卡在 `poll_out` | TX full 判断或 FIFO status 错 | J-Link 看 `0x45830018` |
| 两者都无 | 硬件早期状态丢失 | 查 `soc_reset_hook` clock/pin/SWD/UART |

---

## 8. 本阶段结论

当前 BK7258 UART 已经有可用的寄存器级 TX 事实：

```text
UART1 base       = 0x45830000
FIFO status      = 0x45830018
FIFO port        = 0x4583001C
TX full bit      = bit16
UART1 clock gate = 0x44010030 bit10
TX/RX pin        = GPIO0/GPIO1
```

下一步最小实践不应该一次性做完整 UART 子系统，而是：

```text
第一阶段：polling-only TX driver + UART console + printk 输出
第二阶段：去掉 main.c 临时 helper
第三阶段：补 RX polling
第四阶段：补 UART IRQ / console input / shell
第五阶段：正式化 clock_control / pinctrl / DTS
```

推荐下一次实践只做第一阶段。成功后再删 helper。

---

## 9. 实验记录：阶段 9.5 UART polling console 实践通过

### 9.1 本次目标

本阶段目标是把 UART 输出从 `main.c` 临时 helper，最小迁移到 Zephyr 标准 console 链路：

```text
printk()
  -> Zephyr printk hook
      -> drivers/console/uart_console.c
          -> uart_poll_out(console_dev, c)
              -> drivers/serial/uart_bk7258.c
                  -> 写 UART1 FIFO 0x4583001C
```

本阶段仍然严格限制为 TX polling console：

```text
不做 RX
不做 UART IRQ
不做 DMA
不做 shell
不改 interrupt controller
不做 pinctrl/clock_control 正式化
不删除 soc_reset_hook 里的 UART clock 早期 enable
不删除 main.c helper，先保留用于 A/B 对照
不改 bootloader / 镜像格式 / app base / flash offset
```

### 9.2 本次最小改动范围

本次实践新增/修改了以下 Zephyr 侧文件：

```text
dts/bindings/serial/beken,bk7258-uart.yaml
boards/beken/bk7258_evb/bk7258_evb.dts
drivers/serial/Kconfig.beken
drivers/serial/Kconfig
drivers/serial/CMakeLists.txt
drivers/serial/uart_bk7258.c
boards/beken/bk7258_evb/bk7258_evb_defconfig
samples/hello_world/src/main.c
```

关键设计仍是最小化：

- `uart1` DTS 节点描述 `0x45830000`。
- `chosen` 中设置 `zephyr,console = &uart1`。
- `CONFIG_SERIAL=y`、`CONFIG_CONSOLE=y`、`CONFIG_UART_CONSOLE=y`。
- `CONFIG_UART_BK7258` 由 `DT_HAS_BEKEN_BK7258_UART_ENABLED` 控制。
- `uart_bk7258.c` 只实现 `poll_out()` / `poll_in()` / `err_check()`。
- `main.c` 保留 helper 打印 `HELPER`，再用 `printk()` 打印 `PRINTK` 和循环 `tick`。

### 9.3 实践中遇到的构建问题

#### 问题 1：binding 缺少 `description`

报错：

```text
devicetree error: missing 'description' in dts/bindings/serial/beken,bk7258-uart.yaml
```

原因：Zephyr binding YAML 顶层必须有 `description` 字段。

修复：在 binding 顶层补充：

```yaml
description: Beken BK7258 UART controller
```

#### 问题 2：`SERIAL_HAS_DRIVER` 被选中但 `SERIAL=n`

报错：

```text
SERIAL_HAS_DRIVER has direct dependencies SERIAL with value n,
but is currently being y-selected by UART_BK7258
```

原因：`UART_BK7258` 选中了 `SERIAL_HAS_DRIVER`，但 `CONFIG_SERIAL` 还没打开。

修复：在 board defconfig 中启用：

```text
CONFIG_SERIAL=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y
```

同时把 `UART_BK7258` 从 board Kconfig 迁移到：

```text
drivers/serial/Kconfig.beken
```

并在 `drivers/serial/Kconfig` 中 `rsource` 它。

#### 问题 3：`__device_dts_ord_6` 未定义

报错：

```text
undefined reference to `__device_dts_ord_6'
```

原因：`uart_console.c` 已经通过 `chosen zephyr,console = &uart1` 找到 UART 节点，但 `uart_bk7258.c` 为空，还没有用 `DEVICE_DT_INST_DEFINE()` 创建对应 device。

修复：实现最小 `uart_bk7258.c`，用 `DT_INST_FOREACH_STATUS_OKAY()` 为 status okay 的 UART 节点创建设备。

#### 问题 4：`sys_read32/sys_write32` 链接失败

报错：

```text
implicit declaration of function 'sys_read32'
undefined reference to `sys_read32'
undefined reference to `sys_write32'
```

原因：当前 Zephyr 版本中 `<zephyr/sys/sys_io.h>` 没有直接带入 ARM/common 的内联实现。

修复：改为包含：

```c
#include <zephyr/arch/common/sys_io.h>
```

或直接使用 `volatile uint32_t *` 写寄存器。当前实践采用了能通过构建的最小 MMIO 访问方式。

### 9.4 串口实测结果

烧录后串口输出：

```text
RP*** Booting Zephyr OS build v4.3.0-2555-gc3229f04b57d ***
HELPER
PRINTK
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
tick
```

### 9.5 如何解读这次输出

| 输出 | 来源 | 说明 |
|---|---|---|
| `R` | `soc_reset_hook()` | 已进入 Zephyr reset hook |
| `P` | `soc_reset_hook()` | reset hook 已执行到 return 前 |
| `*** Booting Zephyr OS ... ***` | Zephyr `printk` / boot banner | printk hook 已经能通过 UART console 输出 |
| `HELPER` | `main.c` 临时 helper | 旧的直接写 UART1 FIFO 路径仍可用 |
| `PRINTK` | `main.c` 中 `printk()` | Zephyr console -> BK7258 UART driver 链路已打通 |
| `tick` 持续 | `printk()` + `k_sleep()` | console 输出和 scheduler/timer sleep-wakeup 同时可用 |

这次最关键的成功证据不是 `HELPER`，而是：

```text
*** Booting Zephyr OS ... ***
PRINTK
tick 持续输出
```

因为这些输出都依赖 Zephyr console/printk 链路。

### 9.6 本阶段结论

阶段 9.5 已经通过：

```text
printk()
  -> uart_console.c
      -> uart_poll_out()
          -> uart_bk7258_poll_out()
              -> UART1 FIFO 0x4583001C
```

当前已经证明：

1. `beken,bk7258-uart` binding 可以被 devicetree 识别。
2. `uart1` DTS 节点和 `chosen zephyr,console` 生效。
3. `CONFIG_SERIAL` / `CONFIG_CONSOLE` / `CONFIG_UART_CONSOLE` / `CONFIG_UART_BK7258` 链路成立。
4. `DEVICE_DT_INST_DEFINE()` 已经创建 UART device。
5. `uart_console_init()` 能拿到 ready 的 console device。
6. `printk()` 已经通过 BK7258 UART polling driver 输出。
7. `k_sleep()` + SysTick + scheduler 基础链路在启用 console 后仍然稳定。

仍需注意：

```text
当前只完成 TX polling console。
RX / IRQ / DMA / shell / pinctrl / clock_control / interrupt controller 都还没做。
main.c helper 仍然保留，只作为 A/B 对照。
```

### 9.7 下一阶段建议

下一阶段不要立刻大改。建议按顺序推进：

```text
阶段 9.6：继续保留 helper，先做文件级/J-Link 复核
阶段 9.7：移除 main.c helper，验证纯 printk hello_world
阶段 9.8：补 RX polling 或准备 UART IRQ 前学习
阶段 9.9：再进入 UART IRQ / console input / shell
阶段 9.10：正式化 pinctrl / clock_control
```

最小下一步建议：先查看构建产物，确认：

```text
.config:
CONFIG_SERIAL=y
CONFIG_UART_BK7258=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y

zephyr.dts:
serial@45830000 status = "okay"
chosen zephyr,console = &uart1

zephyr.map:
uart_bk7258_poll_out
uart_console_init
console_out
```

---

## 10. 阶段 9.5 文件级复核与代码小白讲解

### 10.1 复核结论

本次复核确认 UART polling console 已经从“能打印”进一步落实到构建产物证据。

`.config` 关键项：

```text
CONFIG_DT_HAS_BEKEN_BK7258_UART_ENABLED=y
CONFIG_SERIAL=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y
CONFIG_SERIAL_HAS_DRIVER=y
CONFIG_UART_BK7258=y
CONFIG_PRINTK=y
# CONFIG_SHELL is not set
```

这说明：

```text
DTS 识别到 BK7258 UART
  -> SERIAL 子系统打开
      -> UART_BK7258 driver 打开
          -> UART_CONSOLE 打开
              -> PRINTK 可以走 UART console
```

`zephyr.dts` 关键项：

```dts
chosen {
    zephyr,console = &uart1;
};

uart1: serial@45830000 {
    compatible = "beken,bk7258-uart";
    reg = <0x45830000 0x100>;
    current-speed = <115200>;
    status = "okay";
};
```

这说明 Zephyr 的最终 devicetree 里确实有 UART1，并且系统 console 指向 UART1。

`zephyr.map` 关键符号：

```text
uart_console_init
console_out
uart_bk7258_poll_out
uart_bk7258_poll_in
uart_bk7258_err_check
uart_bk7258_init
__device_dts_ord_6
uart_bk7258_driver_api
```

这说明：

```text
1. uart_console.c 已经编译进镜像。
2. uart_bk7258.c 已经编译进镜像。
3. DEVICE_DT_INST_DEFINE 已经生成了 uart1 对应的 Zephyr device。
4. console_out 会调用 uart_poll_out，最终落到 uart_bk7258_poll_out。
```

### 10.2 这次具体操作按顺序发生了什么

#### 第 1 步：写 binding

文件：

```text
dts/bindings/serial/beken,bk7258-uart.yaml
```

作用：告诉 Zephyr：如果 DTS 里看到：

```dts
compatible = "beken,bk7258-uart";
```

就把它当作一个 UART 控制器节点，并允许它有 `reg` / `current-speed` 等属性。

小白理解：binding 就像“表格模板”。DTS 填表，binding 规定这张表必须有哪些格子。

#### 第 2 步：在 board DTS 里添加 UART1

文件：

```text
boards/beken/bk7258_evb/bk7258_evb.dts
```

新增节点：

```dts
uart1: serial@45830000 {
    compatible = "beken,bk7258-uart";
    reg = <0x45830000 0x100>;
    current-speed = <115200>;
    status = "okay";
};
```

逐项解释：

| 字段 | 人话解释 | 当前值说明 |
|---|---|---|
| `uart1:` | 给这个节点起名字 | 后面 `&uart1` 可以引用它 |
| `serial@45830000` | 设备类型和地址 | UART 控制器基地址是 `0x45830000` |
| `compatible` | 找哪个 driver/binding | 对应 `beken,bk7258-uart` |
| `reg` | 硬件寄存器地址范围 | base `0x45830000`，长度 `0x100` |
| `current-speed` | 当前波特率 | `115200` |
| `status` | 是否启用 | `okay` 表示启用 |

#### 第 3 步：在 chosen 里选择 console

同一个 DTS 文件里：

```dts
chosen {
    zephyr,console = &uart1;
};
```

小白理解：这是告诉 Zephyr：

```text
系统默认打印口 = uart1
```

如果没有这句，`uart_console.c` 不知道 `printk()` 应该从哪个 UART 出去。

#### 第 4 步：打开 Kconfig

文件：

```text
drivers/serial/Kconfig.beken
```

内容核心：

```kconfig
config UART_BK7258
    bool "BK7258 UART driver"
    default y
    depends on DT_HAS_BEKEN_BK7258_UART_ENABLED
    select SERIAL_HAS_DRIVER
```

逐项解释：

| 行 | 人话解释 |
|---|---|
| `config UART_BK7258` | 定义一个新配置开关 |
| `bool` | 这是一个 yes/no 开关 |
| `default y` | 条件满足时默认打开 |
| `depends on DT_HAS_BEKEN_BK7258_UART_ENABLED` | 只有 DTS 里有 enabled 的 BK7258 UART 时才允许打开 |
| `select SERIAL_HAS_DRIVER` | 告诉 Zephyr：现在确实有一个 serial driver |

同时 board defconfig 打开：

```text
CONFIG_SERIAL=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y
```

小白理解：

```text
CONFIG_SERIAL=y        打开串口驱动总开关
CONFIG_CONSOLE=y       打开控制台总开关
CONFIG_UART_CONSOLE=y  选择 UART 作为控制台后端
CONFIG_UART_BK7258=y   编译 BK7258 UART 驱动
```

#### 第 5 步：CMake 把 driver 编进镜像

文件：

```text
drivers/serial/CMakeLists.txt
```

新增：

```cmake
zephyr_library_sources_ifdef(CONFIG_UART_BK7258 uart_bk7258.c)
```

小白理解：

```text
如果 CONFIG_UART_BK7258=y，就把 uart_bk7258.c 加进编译。
```

如果没有这句，即使 Kconfig 打开了，`.c` 文件也不会进最终固件。

### 10.3 `uart_bk7258.c` 逐段解释

文件：

```text
drivers/serial/uart_bk7258.c
```

#### 10.3.1 `DT_DRV_COMPAT`

```c
#define DT_DRV_COMPAT beken_bk7258_uart
```

人话解释：

DTS 里写的是：

```dts
compatible = "beken,bk7258-uart";
```

Zephyr C 宏里不能直接写逗号和短横线，所以会转换成：

```text
beken_bk7258_uart
```

这行的作用是告诉 Zephyr：

```text
这个 C driver 负责处理 compatible = "beken,bk7258-uart" 的设备。
```

如果这里写错，`DT_INST_FOREACH_STATUS_OKAY()` 就找不到实例，driver 不会创建设备。

#### 10.3.2 头文件

```c
#include <zephyr/device.h>
#include <zephyr/drivers/uart.h>
#include <zephyr/arch/common/sys_io.h>
#include <zephyr/sys/util.h>
```

逐项解释：

| 头文件 | 为什么需要 |
|---|---|
| `device.h` | 使用 `struct device` / `DEVICE_DT_INST_DEFINE` |
| `uart.h` | 使用 Zephyr UART API 结构，比如 `DEVICE_API(uart, ...)` |
| `arch/common/sys_io.h` | 使用 `sys_read32()` / `sys_write32()` 读写 MMIO 寄存器 |
| `util.h` | 使用 `BIT(16)` / `ARG_UNUSED()` 等工具宏 |

#### 10.3.3 寄存器 offset

```c
#define BK7258_UART_FIFO_STATUS_OFFSET 0x18U
#define BK7258_UART_FIFO_PORT_OFFSET   0x1cU
#define BK7258_UART_TX_FULL_BIT        BIT(16)
```

人话解释：

UART1 base 来自 DTS：

```text
0x45830000
```

当前已验证的寄存器是：

```text
FIFO_STATUS = base + 0x18 = 0x45830018
FIFO_PORT   = base + 0x1C = 0x4583001C
TX_FULL_BIT = bit16
```

`TX_FULL_BIT` 表示 TX FIFO 满了。满的时候不能继续写，要等它不满。

#### 10.3.4 config 结构体

```c
struct uart_bk7258_config {
    uintptr_t base;
};
```

人话解释：

这个结构体保存这个 UART 设备的固定硬件信息。当前只有一个字段：

```text
base = UART 寄存器基地址
```

未来如果正式化，可以继续加 clock、pinctrl、irq 等信息。但第一版只要 base。

#### 10.3.5 `poll_out()`

```c
static void uart_bk7258_poll_out(const struct device *dev, unsigned char c)
{
    const struct uart_bk7258_config *cfg = dev->config;

    while (sys_read32(cfg->base + BK7258_UART_FIFO_STATUS_OFFSET) &
           BK7258_UART_TX_FULL_BIT) {
    }

    sys_write32((uint32_t)c & 0xffU, cfg->base + BK7258_UART_FIFO_PORT_OFFSET);
}
```

这是本阶段最核心的函数。

逐句解释：

```c
const struct uart_bk7258_config *cfg = dev->config;
```

从 Zephyr device 里取出硬件配置，也就是 UART base 地址。

```c
while (sys_read32(cfg->base + 0x18) & BIT(16)) {
}
```

不断读取 FIFO_STATUS：

```text
0x45830018
```

如果 bit16 是 1，说明 TX FIFO 满了，继续等。

```c
sys_write32((uint32_t)c & 0xffU, cfg->base + 0x1c);
```

把低 8 bit 写到 FIFO_PORT：

```text
0x4583001C
```

UART 硬件会把这个字节从 TX 引脚发出去。

这和原来 `main.c` helper 的本质一样：

```text
等 FIFO 不满 -> 写 FIFO
```

只是现在它被包进了 Zephyr UART driver API。

#### 10.3.6 `poll_in()`

```c
static int uart_bk7258_poll_in(const struct device *dev, unsigned char *c)
{
    ARG_UNUSED(dev);
    ARG_UNUSED(c);

    return -1;
}
```

人话解释：

`poll_in()` 是读取一个输入字符。第一版不做 RX，所以永远返回：

```text
-1 = 当前没有读到字符
```

这不是失败，是本阶段有意限制范围。

#### 10.3.7 `err_check()`

```c
static int uart_bk7258_err_check(const struct device *dev)
{
    ARG_UNUSED(dev);

    return 0;
}
```

人话解释：

这是 UART 错误检查接口。第一版不检查 framing/parity/overrun 等错误，所以返回：

```text
0 = 没报告错误
```

#### 10.3.8 `init()`

```c
static int uart_bk7258_init(const struct device *dev)
{
    ARG_UNUSED(dev);

    return 0;
}
```

人话解释：

这是 Zephyr 创建设备时调用的初始化函数。

第一版为什么什么都不做？因为当前 UART1 能工作依赖的是早期已经验证过的状态：

```text
soc_reset_hook 里保留 UART1 clock enable
GPIO0/1 golden state 已经可用
UART FIFO/config 状态仍可用
```

所以第一版先不引入 clock_control / pinctrl / baudrate 配置，避免同时改变太多变量。

#### 10.3.9 UART API 表

```c
static DEVICE_API(uart, uart_bk7258_driver_api) = {
    .poll_in = uart_bk7258_poll_in,
    .poll_out = uart_bk7258_poll_out,
    .err_check = uart_bk7258_err_check,
};
```

人话解释：

这是把 BK7258 的具体函数交给 Zephyr UART 框架。

等价于告诉 Zephyr：

```text
如果有人调用 uart_poll_out(dev, c)，请实际执行 uart_bk7258_poll_out(dev, c)。
```

这就是 `printk()` 最终能走到 BK7258 寄存器的关键桥梁。

#### 10.3.10 设备实例宏

```c
#define UART_BK7258_INIT(inst)                                      \
    static const struct uart_bk7258_config uart_bk7258_config_##inst = { \
        .base = DT_INST_REG_ADDR(inst),                             \
    };                                                              \
                                                                    \
    DEVICE_DT_INST_DEFINE(inst,                                     \
                          uart_bk7258_init,                         \
                          NULL,                                     \
                          NULL,                                     \
                          &uart_bk7258_config_##inst,               \
                          PRE_KERNEL_1,                             \
                          CONFIG_SERIAL_INIT_PRIORITY,              \
                          &uart_bk7258_driver_api);

DT_INST_FOREACH_STATUS_OKAY(UART_BK7258_INIT)
```

人话解释：

`DT_INST_FOREACH_STATUS_OKAY()` 会找所有：

```dts
compatible = "beken,bk7258-uart";
status = "okay";
```

的节点。当前只有 `uart1`。

对每个节点调用 `UART_BK7258_INIT(inst)`。

里面做两件事：

1. 从 DTS 取 base 地址：

   ```c
   .base = DT_INST_REG_ADDR(inst)
   ```

   当前展开后就是：

   ```text
   base = 0x45830000
   ```

2. 用 `DEVICE_DT_INST_DEFINE()` 创建 Zephyr device。

这一步会生成类似：

```text
__device_dts_ord_6
```

的符号。之前链接报 `__device_dts_ord_6` 找不到，就是因为还没创建这个 device。

现在 map 里已经看到 `__device_dts_ord_6`，说明这一步成功了。

### 10.4 `main.c` 的 A/B 对照

当前 `main.c`：

```c
bk_uart0_puts("HELPER\n");
printk("PRINTK\n");

while (1) {
    printk("tick\n");
    k_sleep(K_MSEC(1000));
}
```

解释：

| 代码 | 走哪条路径 | 目的 |
|---|---|---|
| `bk_uart0_puts("HELPER\n")` | 旧 helper，直接写 `0x4583001C` | 证明 UART 硬件老路径没坏 |
| `printk("PRINTK\n")` | Zephyr console -> UART driver | 证明新路径打通 |
| `printk("tick\n")` | Zephyr console -> UART driver | 证明循环输出走新路径 |
| `k_sleep(K_MSEC(1000))` | scheduler / SysTick | 证明睡眠唤醒仍正常 |

如果只看到 `HELPER`，说明 UART 硬件没坏，但 console 链路有问题。

现在已经看到：

```text
HELPER
PRINTK
tick...
```

所以新旧路径都成立。

### 10.5 当前完整打印链路

现在 `PRINTK` 和 `tick` 的真实链路是：

```text
main.c
  -> printk("PRINTK\n")
      -> Zephyr printk core
          -> __printk_hook_install(console_out) 安装的 hook
              -> drivers/console/uart_console.c: console_out()
                  -> uart_poll_out(uart_console_dev, c)
                      -> drivers/serial/uart_bk7258.c: uart_bk7258_poll_out()
                          -> read  0x45830018 FIFO_STATUS
                          -> wait TX_FULL bit16 == 0
                          -> write 0x4583001C FIFO_PORT
                              -> UART1 TX 引脚输出字符
```

### 10.6 当前仍然是实验性最小 driver

当前 driver 能证明 TX polling console 通了，但还不是最终正式驱动。

还没有做：

```text
RX polling
UART IRQ
console input
shell
DMA
runtime uart_configure
clock_control
pinctrl
正式 baudrate 初始化
错误状态清理
```

所以后续不要直接把它当成完整 UART driver。它当前的价值是证明：

```text
Zephyr device model + DTS + Kconfig + CMake + uart_console + poll_out
```

这条主链已经成立。

### 10.7 复核中发现的非阻塞风格问题

当前已经构建和实测通过，但有几个后续整理时可以修的风格点：

1. `drivers/serial/Kconfig` 中 `rsource "Kconfig.beken"` 前面多了一个空格；不影响构建，但后续可统一格式。
2. `drivers/serial/CMakeLists.txt` 中 `CONFIG_UART_BK7258` 放在 sorted block 末尾；不影响构建，但上游化前建议按字母排序。
3. `beken,bk7258-uart.yaml` 中 `current-speed` 的 `required` 缩进比 `reg` 多；当前能解析，但建议后续统一缩进。
4. `uart_bk7258.c` 和 `main.c` 当前缩进有移植期痕迹；不影响运行，但后续进入上游化前应格式化。

这些都不是本阶段失败点。阶段 9.5 的功能验证已经通过。

### 10.8 命名/缩进清理后的复测

后续对 `main.c` 做了命名清理：

```text
bk_uart0_putc -> bk_uart1_putc
bk_uart0_puts -> bk_uart1_puts
```

这样更符合当前事实：本项目当前使用的是 UART1：

```text
UART1 base        = 0x45830000
UART1 FIFO_STATUS = 0x45830018
UART1 FIFO_PORT   = 0x4583001C
```

清理后重新构建/烧录，串口输出不变：

```text
RP
*** Booting Zephyr OS build ... ***
HELPER
PRINTK
tick
tick
```

这说明本次清理只改变了源码可读性，没有改变功能链路。

当前判断：

```text
旧 helper A/B 对照仍可用；
printk -> uart_console -> uart_bk7258_poll_out 仍可用；
k_sleep tick 仍持续输出。
```

仍可后续继续做纯格式整理，例如统一注释星号缩进、函数体缩进和宏续行缩进，但这些不是功能问题。

---

## 11. 阶段 9.7：移除 main.c helper，验证纯 printk hello_world

### 11.1 本阶段目标

阶段 9.5 已经证明 `printk -> uart_console -> uart_bk7258_poll_out` 可以输出，但当时 `main.c` 仍保留：

```text
bk_uart1_puts("HELPER\n")
```

这个 helper 会直接写 UART1 FIFO，属于 bring-up 期 A/B 对照路径。

阶段 9.7 的目标是移除这个临时路径，只保留 Zephyr 原生 hello_world 输出，验证串口输出不再依赖 `main.c` 直接写寄存器。

### 11.2 最小改动范围

本阶段只允许改：

```text
samples/hello_world/src/main.c
```

目标形态是回到 Zephyr 原生 hello_world：

```c
#include <stdio.h>

int main(void)
{
    printf("Hello World! %s\n", CONFIG_BOARD_TARGET);

    return 0;
}
```

本阶段明确不改：

```text
不改 UART driver
不改 DTS
不改 Kconfig
不改 CMake
不改 soc_reset_hook
不改 bootloader
不改镜像 patch / CRC-expanded 格式
不做 RX / IRQ / DMA / shell / pinctrl / clock_control
```

### 11.3 串口实测结果

烧录后串口输出：

```text
BL
APP?
OK
JMP
RP*** Booting Zephyr OS build v4.3.0-2556-gadcd32d8e4c1 ***
Hello World! bk7258_evb/bk7258
```

### 11.4 如何解读这次输出

| 输出 | 来源 | 说明 |
|---|---|---|
| `BL` | custom bootloader | BootROM 已启动 custom bootloader |
| `APP?` | custom bootloader | bootloader 正在检查 app header |
| `OK` | custom bootloader | app MSP / Reset / magic 检查通过 |
| `JMP` | custom bootloader | bootloader 设置 VTOR/MSP 并跳转 app |
| `R` / `P` | `soc_reset_hook()` | 已进入 Zephyr reset.S，并且 hook 已 return |
| Zephyr boot banner | Zephyr boot banner / console | `printk` hook 已通过 UART console 输出 |
| `Hello World! bk7258_evb/bk7258` | 原生 hello_world | `printf/stdout -> uart_console -> uart_bk7258_poll_out` 链路成立 |

最关键的是：

```text
没有 HELPER
```

这说明 `main.c` 临时 helper 已经不再参与输出。当前 hello_world 串口输出依赖的是 Zephyr console 路径。

### 11.5 本阶段证明了什么

本阶段通过后，当前链路从阶段 9.5 的 A/B 对照：

```text
HELPER: main.c -> bk_uart1_puts -> 直接写 UART1 FIFO
PRINTK: main.c -> printk -> uart_console -> uart_bk7258_poll_out
```

推进到阶段 9.7 的纯 Zephyr 输出：

```text
hello_world main()
  -> printf("Hello World! ...")
      -> stdout console hook
          -> drivers/console/uart_console.c
              -> uart_poll_out(uart_console_dev, c)
                  -> drivers/serial/uart_bk7258.c
                      -> uart_bk7258_poll_out()
                          -> UART1 FIFO 0x4583001C
```

这说明：

```text
1. BK7258 UART polling driver 已能承载 Zephyr 原生 hello_world 输出。
2. `chosen zephyr,console = &uart1` 生效。
3. `uart_console_init()` 能拿到 ready 的 UART device。
4. `printf/stdout` 和 boot banner 都能通过 UART console 输出。
5. `main.c` 不再需要直接写 BK7258 UART 寄存器。
```

### 11.6 构建产物复核重点

本阶段构建后应继续确认：

`.config`：

```text
CONFIG_DT_HAS_BEKEN_BK7258_UART_ENABLED=y
CONFIG_SERIAL=y
CONFIG_CONSOLE=y
CONFIG_UART_CONSOLE=y
CONFIG_SERIAL_HAS_DRIVER=y
CONFIG_UART_BK7258=y
CONFIG_PRINTK=y
```

`zephyr.dts`：

```dts
chosen {
    zephyr,console = &uart1;
};

uart1: serial@45830000 {
    compatible = "beken,bk7258-uart";
    reg = <0x45830000 0x100>;
    current-speed = <115200>;
    status = "okay";
};
```

`zephyr.map`：

```text
uart_console_init
console_out
uart_bk7258_poll_out
uart_bk7258_poll_in
uart_bk7258_err_check
uart_bk7258_init
__device_dts_ord_6
uart_bk7258_driver_api
```

并重点确认旧 helper 符号消失：

```text
bk_uart1_putc  不应再出现
bk_uart1_puts  不应再出现
HELPER         不应再出现
```

### 11.7 本阶段失败排查表

| 现象 | 优先判断 | 下一步 |
|---|---|---|
| 仍看到 `HELPER` | 烧的不是新 app，或 helper 没删干净 | 查 `main.c`、`zephyr.map`、烧录文件时间 |
| 有 `RP`，无 boot banner | console hook / UART device 初始化问题 | 查 `.config`、`zephyr.dts`、`uart_console_init` |
| 有 boot banner，无 hello_world | app main 未执行或 sample 内容异常 | J-Link halt 看 PC 和 `main` 符号 |
| 卡在 `uart_bk7258_poll_out` | TX FIFO full 判断或 UART clock 状态问题 | 看 `0x45830018` bit16 和 `0x44010030` bit10 |
| `BL/APP?/BAD` | app header 或 CRC-expanded 烧录问题 | 查 `0x02010000` vector 和 `0x02010100` magic |

### 11.8 本阶段结论

阶段 9.7 已通过：

```text
BootROM
  -> custom bootloader
      -> Zephyr reset.S
          -> soc_reset_hook R/P return
              -> z_cstart
                  -> uart_console_init
                      -> hello_world printf/stdout
                          -> uart_bk7258_poll_out
```

当前 BK7258/T5AI 已经可以运行 Zephyr 原生 hello_world，并通过 UART1 console 打印：

```text
Hello World! bk7258_evb/bk7258
```

下一阶段可以进入：

```text
阶段 9.8：RX polling / UART IRQ 前置学习
```

但在进入 RX/IRQ 前，建议先复核 `main.c` helper 已彻底消失，并保留本阶段成功串口日志。
