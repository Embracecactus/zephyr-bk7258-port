# 阶段 9.2：`z_prep_c / C runtime / z_cstart / tick 来源` 学习记录

> 本文记录 BK7258/T5AI Zephyr 适配在已经看到 `RP -> hello_world ALIVE -> tick` 之后，对 Zephyr C 启动阶段的源码、map、Kconfig 解释。
>
> 本阶段只学习和文档化，不修改实践代码。

---

## 1. 当前已验证现场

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
```

J-Link halt 实测：

```text
PC      = 0x0201016E  # 位于 main 内
LR      = 0x020119DB  # 位于 bk_uart0_puts 返回点附近
MSP     = 0x280009D8
PSP/SP  = 0x28001D88
CONTROL = 0x02        # Thread mode 使用 PSP
IPSR    = 000         # NoException
PRIMASK = 00
BASEPRI = 00
VTOR    = 0x02010000
```

这说明当前真实链路已经走到：

```text
BootROM
  -> custom bootloader @ 0x02000000
      -> Zephyr app @ 0x02010000
          -> reset.S / z_arm_reset
              -> soc_reset_hook() 打印 R/P 后 return
              -> z_prep_c()
                  -> C runtime 初始化
                  -> z_cstart()
                      -> Zephyr kernel init
                      -> main thread
                          -> sample main()
                              -> 临时 UART helper 打印 hello_world / tick
```

---

## 2. 本阶段 map / config / source 证据

### 2.1 `zephyr.map` 关键地址

来自当前构建产物：

```text
_vector_start          = 0x02010000
_irq_vector_table      = 0x02010040
_vector_end            = 0x02010140

main                   = 0x02010158
bk_uart0_putc          = 0x02010140
bk_uart0_puts          = 0x020119BE

arch_bss_zero          = 0x020101F8
arch_data_copy         = 0x02010210
z_arm_reset / __start  = 0x020106F8
relocate_vector_table  = 0x020107D4
z_prep_c               = 0x020107F0
z_arm_interrupt_init   = 0x020108A4
soc_reset_hook         = 0x02010904
sys_clock_driver_init  = 0x02010988
sys_clock_isr          = 0x020109C0
bg_thread_main         = 0x02010BB8
z_cstart               = 0x02010CE0
```

注意：`main` 的地址 `0x02010158`，所以 J-Link halt 时 `PC = 0x0201016E` 确实落在 `main()` 函数内部。

### 2.2 `.config` 关键配置

```text
CONFIG_SOC_RESET_HOOK=y
# CONFIG_SOC_PREP_HOOK is not set
CONFIG_CPU_CORTEX_M_HAS_VTOR=y
# CONFIG_SRAM_VECTOR_TABLE is not set
CONFIG_XIP=y

# CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER 未出现 / 未启用
CONFIG_NUM_IRQS=64
CONFIG_GEN_IRQ_VECTOR_TABLE=y
CONFIG_GEN_ISR_TABLES=y

CONFIG_CORTEX_M_SYSTICK=y
CONFIG_CORTEX_M_SYSTICK_INSTALL_ISR=y
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000
CONFIG_SYS_CLOCK_TICKS_PER_SEC=10000
CONFIG_TICKLESS_KERNEL=y

# CONFIG_SERIAL is not set
# CONFIG_CONSOLE is not set
# CONFIG_CONSOLE_SUBSYS is not set
CONFIG_PRINTK=y
```

结论：

1. 当前启用了 `soc_reset_hook()`，所以能看到 `R/P`。
2. 当前没有启用 `soc_prep_hook()`。
3. 当前没有使用 SRAM vector table，向量表仍在 flash/XIP 视图的 `0x02010000`。
4. 当前走 ARM Cortex-M 通用 `z_arm_interrupt_init()`，不是 SoC 自定义 `z_soc_irq_init()`。
5. SysTick system timer 已经编进镜像并注册为 `PRE_KERNEL_2` init。
6. 但当前 `tick` 字符串不是 Zephyr timer 驱动打印出来的，而是 `main.c` 里的 busy loop 打印。
7. 当前 UART 输出不是 Zephyr console/UART driver，而是 sample 内临时寄存器 helper。

---

## 3. 专业词小白五问

### 3.1 `z_prep_c`

1. **这个词是什么意思？**

   `z_prep_c` 可以理解成“进入真正 C 世界前的准备函数”。

   `reset.S` 是汇编阶段，主要做 CPU 栈、中断屏蔽、早期 SoC hook 等最低层动作。`z_prep_c()` 是汇编阶段之后的 C 函数，负责把 C 程序需要的内存环境整理好，然后交给 Zephyr kernel 入口 `z_cstart()`。

2. **为什么现在要看它？**

   因为我们已经让 `soc_reset_hook()` return，并且串口看到 `hello_world ALIVE`。这说明 CPU 不只到了 `reset.S`，还继续穿过了 `z_prep_c()`，最终进了 `main()`。现在要看清楚中间发生了什么。

3. **正常应该是什么样？**

   正常流程是：

   ```text
   reset.S
     -> z_prep_c()
         -> soc_prep_hook()
         -> relocate_vector_table()
         -> arch_bss_zero()
         -> arch_data_copy()
         -> z_arm_interrupt_init() 或 z_soc_irq_init()
         -> z_cstart()
   ```

4. **如果不正常说明什么？**

   如果卡在 `z_prep_c` 内，通常说明：

   - 向量表地址不对，异常进错地方。
   - BSS/data 段地址不对，清零或复制破坏了内存。
   - 中断控制器初始化不对。
   - `z_cstart()` 前的 C runtime 环境还不完整。

5. **下一步怎么验证？**

   - map/source：看 `prep_c.c` 里 `z_prep_c()` 的调用顺序。
   - J-Link：halt 后看 `PC` 是否落在 `0x020107F0` 附近，或者已经越过它进入 `z_cstart/main`。
   - 串口：能看到 `RP` 后继续看到 `hello_world ALIVE`，说明已经越过 `z_prep_c()`。

---

### 3.2 C runtime

1. **这个词是什么意思？**

   C runtime 是“让 C 程序能按 C 语言规则运行的基础环境”。

   人话理解：C 语言里全局变量有默认值，未初始化的全局变量应该自动是 0，已初始化的全局变量应该拿到编译时写好的初值。这些不是魔法，需要启动代码在 `main()` 前手工准备。

2. **为什么现在要看它？**

   因为 `z_prep_c()` 做的核心事情就是 C runtime 准备：清 BSS、复制 data、准备向量表和中断基础状态。

3. **正常应该是什么样？**

   - `.bss` 段被清零。
   - `.data` 段从 ROM/flash 复制到 RAM。
   - CPU 使用正确 vector table。
   - 后续 `z_cstart()` 可以安全访问全局变量和内核对象。

4. **如果不正常说明什么？**

   - 未初始化全局变量不是 0，说明 BSS 没清好。
   - 已初始化全局变量值乱，说明 data 没复制好。
   - kernel 数据结构异常，可能直接 HardFault 或卡死。

5. **下一步怎么验证？**

   - map：看 `__bss_start/__bss_end`、`__data_region_start/__data_region_end`。
   - J-Link：在 `arch_bss_zero` / `arch_data_copy` 前后断点观察 RAM 内容。
   - 串口：当前已经能进 `main()`，说明至少基础 C runtime 没有明显失败。

---

### 3.3 `soc_prep_hook()`

1. **这个词是什么意思？**

   `soc_prep_hook()` 是 Zephyr 留给 SoC 的“准备阶段钩子”。

   hook 就像“插队执行的一小段芯片专属代码”。Zephyr 通用启动代码会在固定位置问：“这个 SoC 有没有额外事情要先做？”如果有，就调用 hook。

2. **为什么现在要看它？**

   因为 `z_prep_c()` 第一行就是：

   ```c
   soc_prep_hook();
   ```

   如果 BK7258 在这里有自定义实现，可能会影响后续 BSS/data/中断初始化。

3. **正常应该是什么样？**

   当前 `.config` 显示：

   ```text
   # CONFIG_SOC_PREP_HOOK is not set
   ```

   `hooks.h` 中在未启用时会把它变成空操作：

   ```c
   #define soc_prep_hook() do { } while (0)
   ```

   所以当前 BK7258 没有执行自定义 `soc_prep_hook()`。

4. **如果不正常说明什么？**

   如果启用了 `CONFIG_SOC_PREP_HOOK`，但没有提供函数实现，可能链接失败。若实现内容错误，可能在 very early C 阶段破坏寄存器、RAM 或时钟状态。

5. **下一步怎么验证？**

   - Kconfig：看 `.config` 是否有 `CONFIG_SOC_PREP_HOOK=y`。
   - source：搜索 BK7258 SoC 目录是否实现 `soc_prep_hook`。
   - map：搜索 `soc_prep_hook` 是否有真实符号。

当前结论：**BK7258 当前没有自定义 `soc_prep_hook()`，这里是 no-op。**

---

### 3.4 `relocate_vector_table()` / `VTOR`

1. **这个词是什么意思？**

   - `vector table`：中断/异常入口表。CPU 发生 reset、HardFault、SysTick、IRQ 时，会从这张表里找处理函数地址。
   - `VTOR`：Vector Table Offset Register，告诉 Cortex-M 当前 vector table 从哪里开始。
   - `relocate_vector_table()`：Zephyr 用来设置 VTOR 的函数。有些平台会把向量表复制到 SRAM，再把 VTOR 指过去。

2. **为什么现在要看它？**

   因为 custom bootloader 跳 app 前已经设置了：

   ```text
   VTOR = 0x02010000
   ```

   现在要确认 Zephyr 自己有没有改掉它。

3. **正常应该是什么样？**

   当前配置：

   ```text
   CONFIG_CPU_CORTEX_M_HAS_VTOR=y
   # CONFIG_SRAM_VECTOR_TABLE is not set
   ```

   `prep_c.c` 中：

   ```c
   #ifdef CONFIG_SRAM_VECTOR_TABLE
   #define VECTOR_ADDRESS ((uintptr_t)_sram_vector_start)
   #else
   #define VECTOR_ADDRESS ((uintptr_t)_vector_start)
   #endif

   SCB->VTOR = VECTOR_ADDRESS & VTOR_MASK;
   ```

   map 显示：

   ```text
   _vector_start = 0x02010000
   ```

   所以 Zephyr 会再次把 VTOR 写成 `0x02010000`。这和 custom bootloader 已经设置的值一致，因此 J-Link 看到 VTOR 仍是 `0x02010000` 是正常的。

4. **如果不正常说明什么？**

   - VTOR 不是 `0x02010000`：异常/中断可能跳到 bootloader 或错误地址。
   - `_vector_start` 不在 app base：链接脚本或镜像布局可能错。
   - 启用 SRAM vector table 但 SRAM 地址/复制失败：异常可能进 HardFault。

5. **下一步怎么验证？**

   - J-Link：

     ```text
     mem32 0xE000ED08,1   # SCB->VTOR
     ```

     正常应为：

     ```text
     0x02010000
     ```

   - map：确认 `_vector_start = 0x02010000`。
   - source：确认 `CONFIG_SRAM_VECTOR_TABLE` 未启用。

---

### 3.5 `arch_bss_zero()` / BSS

1. **这个词是什么意思？**

   BSS 是 C 程序里“未显式初始化的全局/static 变量区域”。

   例如：

   ```c
   static int counter;
   ```

   C 语言规定它启动时必须等于 0。但 flash 里不会真的存一大片 0，所以启动时要手工把这段 RAM 清零。

2. **为什么现在要看它？**

   Zephyr kernel 有很多全局结构，例如 `_kernel`、timer 状态、线程状态等。如果 BSS 不清零，kernel 可能以为里面有随机旧数据，启动会非常不稳定。

3. **正常应该是什么样？**

   `arch/common/init.c`：

   ```c
   arch_early_memset(__bss_start, 0, __bss_end - __bss_start);
   ```

   当前 map：

   ```text
   __bss_start = 0x28000010
   __bss_end   = 0x280001D8
   ```

   即 `0x28000010..0x280001D8` 这段 RAM 会在进入 kernel 前被清零。

4. **如果不正常说明什么？**

   - `__bss_start/__bss_end` 地址不在 SRAM：链接脚本错。
   - 清 BSS 时 HardFault：RAM 地址不可写或 MPU/安全属性不对。
   - 进 kernel 后各种随机异常：可能 BSS 没清干净。

5. **下一步怎么验证？**

   - map：确认 BSS 范围在 `0x28000000` SRAM 内。
   - J-Link：在 `arch_bss_zero = 0x020101F8` 附近设断点，执行前后查看 `0x28000010` 开始的内存。
   - 串口：当前能进入 `main()`，说明 BSS 清零至少没有导致早期失败。

---

### 3.6 `arch_data_copy()` / data 段

1. **这个词是什么意思？**

   data 段是“有初始值的全局/static 变量区域”。

   例如：

   ```c
   static int baudrate = 115200;
   ```

   初值 `115200` 存在 flash 里，但程序运行时变量要放在 RAM 里，所以启动时要从 flash 复制到 RAM。

2. **为什么现在要看它？**

   当前 `CONFIG_XIP=y`，代码从 flash/XIP 地址执行，但可写变量必须在 SRAM。`arch_data_copy()` 就是把 data 初值从 flash 复制到 SRAM。

3. **正常应该是什么样？**

   `arch/common/xip.c`：

   ```c
   arch_early_memcpy(&__data_region_start, &__data_region_load_start,
                     __data_region_end - __data_region_start);
   ```

   当前 map：

   ```text
   __data_region_start      = 0x28000000
   __data_region_end        = 0x28000010
   __data_region_load_start = 0x02012474
   ```

   即从 flash/XIP `0x02012474` 复制 16 字节到 SRAM `0x28000000..0x28000010`。

4. **如果不正常说明什么？**

   - 初始化变量值错：data copy 没执行或 copy 源/目的地址错。
   - HardFault：RAM 不可写，或 flash/XIP 源地址不可读。
   - kernel 初始化状态错乱：部分全局状态未正确初始化。

5. **下一步怎么验证？**

   - map：确认 data load/source 在 `0x020xxxxx`，run/destination 在 `0x280xxxxx`。
   - J-Link：在 `arch_data_copy = 0x02010210` 前后比较 `0x02012474` 和 `0x28000000`。
   - 串口：当前能进入 `main()`，说明 data copy 没有明显破坏启动。

---

### 3.7 `z_arm_interrupt_init()` / `z_soc_irq_init()`

1. **这个词是什么意思？**

   - `z_arm_interrupt_init()`：ARM Cortex-M 通用中断初始化。
   - `z_soc_irq_init()`：SoC 自定义中断控制器初始化。

   人话理解：Zephyr 要先把中断优先级/控制器状态整理成自己能管理的样子。

2. **为什么现在要看它？**

   `z_prep_c()` 中有分支：

   ```c
   #if defined(CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER)
       z_soc_irq_init();
   #else
       z_arm_interrupt_init();
   #endif
   ```

   这决定当前 BK7258 是“先按 Cortex-M 标准 NVIC 跑”，还是“已经接入芯片自定义 interrupt controller”。

3. **正常应该是什么样？**

   当前 `.config` 没有启用 `CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER`。

   map 中有：

   ```text
   z_arm_interrupt_init = 0x020108A4
   ```

   map 中搜索 `z_soc_irq_init` 无匹配。

   所以当前走的是：

   ```text
   z_arm_interrupt_init()
   ```

   它会遍历 `CONFIG_NUM_IRQS=64`，对每个 IRQ 调用：

   ```c
   NVIC_SetPriority((IRQn_Type)irq, _IRQ_PRIO_OFFSET);
   ```

4. **如果不正常说明什么？**

   - 如果 BK7258 实际还需要额外中断控制器，但当前没实现，普通外设 IRQ 可能不工作。
   - 如果 IRQ 数量不对，后续 UART/timer/外设中断可能越界或缺失。
   - 如果优先级不对，`BASEPRI` 屏蔽策略可能失效。

5. **下一步怎么验证？**

   - Kconfig：看是否启用 `CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER`。
   - map：看 `z_arm_interrupt_init` 或 `z_soc_irq_init` 哪个出现。
   - source：看 `arch/arm/core/cortex_m/irq_init.c`。
   - J-Link：后续验证外设中断时看 NVIC enable/pending/priority 寄存器。

当前结论：**当前是 ARM 通用 NVIC 初始化，不是 BK7258 自定义 interrupt controller 初始化。**

---

### 3.8 `z_cstart()`

1. **这个词是什么意思？**

   `z_cstart()` 是 Zephyr kernel 的 C 启动入口。

   人话理解：`z_prep_c()` 把“C 语言运行环境”准备好后，`z_cstart()` 开始真正搭 Zephyr 内核：初始化内核对象、设备、线程、调度器，最后让应用 `main()` 跑起来。

2. **为什么现在要看它？**

   因为串口看到 `hello_world ALIVE`，说明已经不只是 C runtime 成功，而是 Zephyr kernel 已经启动到能调用应用 `main()` 的程度。

3. **正常应该是什么样？**

   `kernel/init.c` 中 `z_cstart()` 关键顺序：

   ```text
   z_sys_init_run_level(INIT_LEVEL_EARLY)
   arch_kernel_init()
   z_device_state_init()
   soc_early_init_hook()
   board_early_init_hook()
   z_sys_init_run_level(INIT_LEVEL_PRE_KERNEL_1)
   z_sys_init_run_level(INIT_LEVEL_PRE_KERNEL_2)
   prepare_multithreading()
   switch_to_main_thread()
   bg_thread_main()
   main()
   ```

   当前 `CONFIG_MULTITHREADING=y`，所以 `prepare_multithreading()` 会创建 Zephyr main thread，入口是 `bg_thread_main()`。`bg_thread_main()` 完成 POST_KERNEL / APPLICATION init 后调用应用：

   ```c
   extern int main(void);
   (void)main();
   ```

4. **如果不正常说明什么？**

   - 卡在 `z_cstart()`：kernel 早期初始化失败。
   - 卡在 init level：某个 `SYS_INIT` 设备或 SoC init 失败。
   - 没进 `main()`：main thread 创建/切换失败，或调度/中断状态不对。

5. **下一步怎么验证？**

   - map：确认 `z_cstart = 0x02010CE0`、`bg_thread_main = 0x02010BB8`、`main = 0x02010158`。
   - J-Link：halt 后 PC 在 `main`，说明已经通过 `z_cstart()`。
   - 串口：看到应用内字符串，说明 `main()` 已被调用。

---

### 3.9 `tick` / system timer / busy loop

1. **这个词是什么意思？**

   这里有两个容易混淆的 “tick”：

   - Zephyr system tick：内核时间片/超时/k_sleep 等机制依赖的系统时钟节拍。
   - 当前串口里的 `tick` 字符串：`main.c` 里手写打印的一行文本。

2. **为什么现在要看它？**

   因为看到 `tick` 很容易误以为 Zephyr system timer 已经完全验证成功。但当前 `main.c` 并没有调用 `k_sleep()`，而是 busy loop。

3. **正常应该是什么样？**

   当前 `main.c`：

   ```c
   while (1) {
       bk_uart0_puts("tick\n");
       for (volatile int i = 0; i < 3000000; i++) {
           /* 忙略延时 */
       }
   }
   ```

   这说明串口里的 `tick` 是 CPU 一直空转计数后打印，不是 `k_sleep()` 被 system timer 唤醒后打印。

   但同时，当前 system timer 确实已经编进镜像：

   ```text
   CONFIG_CORTEX_M_SYSTICK=y
   CONFIG_CORTEX_M_SYSTICK_INSTALL_ISR=y
   CONFIG_TICKLESS_KERNEL=y
   sys_clock_driver_init = 0x02010988
   sys_clock_isr         = 0x020109C0
   ```

   `cortex_m_systick.c` 中 `SYS_INIT(sys_clock_driver_init, PRE_KERNEL_2, ...)` 会设置：

   ```c
   SysTick->LOAD = last_load - 1;
   SysTick->VAL = 0;
   SysTick->CTRL |= ENABLE | TICKINT | CLKSOURCE;
   ```

4. **如果不正常说明什么？**

   - 如果只看当前 `tick`，不能证明 system timer 正常。
   - 如果后续改成 `k_sleep()` 后不再打印，才说明 system timer / SysTick interrupt / interrupt exit / scheduler 可能有问题。
   - 如果 SysTick pending 但不进 ISR，可能是 VTOR、exception vector、interrupt mask、priority 或 handler 安装问题。

5. **下一步怎么验证？**

   当前不改代码时：

   - map/source：确认当前 `tick` 文本来自 `main.c` busy loop。
   - J-Link：可查看 SysTick 寄存器：

     ```text
     mem32 0xE000E010,1  # SysTick CTRL
     mem32 0xE000E014,1  # SysTick LOAD
     mem32 0xE000E018,1  # SysTick VAL
     ```

   后续允许改代码时，最小实践是把 busy loop 改成：

   ```c
   k_sleep(K_MSEC(1000));
   ```

   如果还能稳定每秒打印，才说明 Zephyr system timer + scheduler 睡眠唤醒链路成立。

当前结论：**当前串口 `tick` 是 busy loop / 临时轮询打印，不是 system timer 驱动出来的证据。**

---

### 3.10 UART console / 临时 UART helper

1. **这个词是什么意思？**

   - Zephyr UART driver：正式的 Zephyr 设备驱动，通常由 devicetree 描述 base address、IRQ、clock、pin 等。
   - Zephyr console：`printk()` / shell / log 等输出后端，通常挂到 UART driver。
   - 临时 UART helper：应用代码直接写 UART 寄存器，不经过 Zephyr driver 模型。

2. **为什么现在要看它？**

   因为当前串口能打印，但这不等于 Zephyr UART driver 已经适配完成。

3. **正常应该是什么样？**

   当前 `.config`：

   ```text
   # CONFIG_SERIAL is not set
   # CONFIG_CONSOLE is not set
   # CONFIG_CONSOLE_SUBSYS is not set
   CONFIG_PRINTK=y
   ```

   当前 `main.c` 直接写：

   ```c
   #define BK_UART1_FIFO_PORT (0x45830000 + 0x07 * 4)
   *fifo_port = TX_FIFO_DATA_IN(c);
   ```

   这说明当前输出路径是：

   ```text
   main()
     -> bk_uart0_puts()
        -> bk_uart0_putc()
           -> 写 BK_UART1_FIFO_PORT 寄存器
   ```

4. **如果不正常说明什么？**

   - 如果临时 helper 能打印，但 Zephyr console 不能打印：说明正式 UART driver / DTS / chosen / pinctrl / clock 还没打通。
   - 如果 helper 也不能打印：优先查 UART clock、GPIO0/1 golden state、FIFO 状态。

5. **下一步怎么验证？**

   当前不改代码时：

   - source：看 `main.c` 是否直接写 `0x4583001C`。
   - config：看 `CONFIG_SERIAL` / `CONFIG_CONSOLE` 是否关闭。
   - map：看 `main`、`bk_uart0_puts`、`bk_uart0_putc` 在 app 内。

   后续允许实践时：

   - 先写最小 Zephyr UART driver 或 polling console。
   - 打开 `CONFIG_SERIAL`、`CONFIG_CONSOLE`、`CONFIG_UART_CONSOLE`。
   - 用 `printk()` 替代临时 helper。

当前结论：**当前 UART 输出是临时 putc/helper，不是正式 Zephyr console/UART driver。**

---

## 4. 逐问题回答

### 4.1 `z_prep_c` 是什么，为什么 reset.S 最后跳到它？

`z_prep_c()` 是 Zephyr 从汇编启动阶段进入 C 启动阶段的桥。

`reset.S` 负责 CPU 最早期动作：设置 MSP/PSP、CONTROL、BASEPRI，调用 `soc_reset_hook()`。这些动作做完后，系统已经有可用栈，可以跑 C 函数了，但 C runtime 还没准备好，所以不能直接进 `main()`。

因此 `reset.S` 最后执行：

```asm
bl z_prep_c
```

意思是跳到 `z_prep_c()`，让它清 BSS、复制 data、设置 vector table、中断基础状态，然后进入 `z_cstart()`。

---

### 4.2 `soc_prep_hook()` 做什么，当前 BK7258 是否有自定义实现？

`soc_prep_hook()` 是 `z_prep_c()` 刚开始调用的 SoC 准备钩子。

当前 BK7258 没有启用它：

```text
# CONFIG_SOC_PREP_HOOK is not set
```

所以它在 `hooks.h` 中被宏替换为空操作：

```c
#define soc_prep_hook() do { } while (0)
```

当前真正有自定义实现的是 `soc_reset_hook()`，位于 BK7258 `startup.c`，用于早期打开 SWD、UART clock，并打印 `R/P`。

---

### 4.3 `relocate_vector_table()` 做什么，为什么当前 VTOR 仍是 `0x02010000`？

它负责设置 Cortex-M 的 `SCB->VTOR`。

当前没有启用 SRAM vector table：

```text
# CONFIG_SRAM_VECTOR_TABLE is not set
```

所以 `VECTOR_ADDRESS = _vector_start`。

map 显示：

```text
_vector_start = 0x02010000
```

因此 Zephyr 会写：

```text
SCB->VTOR = 0x02010000
```

custom bootloader 跳 app 前已经设置过同样的值，Zephyr 只是再次确认。因此 J-Link halt 看到 VTOR 仍为 `0x02010000` 是正常现象。

---

### 4.4 `arch_bss_zero()` 是什么，为什么 C 程序启动前要清 BSS？

`arch_bss_zero()` 把未初始化全局变量区域清成 0。

C 语言规定未初始化的全局/static 变量启动时必须是 0。Zephyr kernel 的很多状态也依赖这个规则。

当前 map：

```text
__bss_start = 0x28000010
__bss_end   = 0x280001D8
```

所以启动时会清零这段 SRAM。

如果不清，kernel 可能把随机 RAM 垃圾当成有效状态，导致调度器、timer、线程对象异常。

---

### 4.5 `arch_data_copy()` 是什么，为什么要复制 data 段？

`arch_data_copy()` 把有初始值的全局变量从 flash/XIP 复制到 SRAM。

当前 `CONFIG_XIP=y`，代码和只读数据在 `0x020xxxxx`，但可写变量运行时要在 `0x280xxxxx` SRAM。

当前 map：

```text
__data_region_load_start = 0x02012474
__data_region_start      = 0x28000000
__data_region_end        = 0x28000010
```

所以它会复制 16 字节初值到 SRAM。

---

### 4.6 当前走的是 `z_arm_interrupt_init()` 还是 `z_soc_irq_init()`？

当前走的是：

```text
z_arm_interrupt_init()
```

证据：

1. `.config` 未启用 `CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER`。
2. map 有 `z_arm_interrupt_init = 0x020108A4`。
3. map 搜索 `z_soc_irq_init` 无匹配。
4. `prep_c.c` 的条件编译决定：未启用 custom interrupt controller 时走 `z_arm_interrupt_init()`。

这表示当前只完成 ARM Cortex-M NVIC 通用初始化，还没有正式接 BK7258 自定义 interrupt controller。

---

### 4.7 `z_cstart()` 是什么，它如何进入 kernel/app/main？

`z_cstart()` 是 Zephyr kernel C 入口。

当前流程：

```text
z_cstart()
  -> EARLY init
  -> arch_kernel_init()
  -> device state init
  -> PRE_KERNEL_1 init
  -> PRE_KERNEL_2 init
  -> prepare_multithreading()
      -> 创建 main thread，入口 bg_thread_main()
  -> switch_to_main_thread()
  -> bg_thread_main()
      -> POST_KERNEL init
      -> APPLICATION init
      -> 调用 app main()
```

当前 `CONFIG_MULTITHREADING=y`，所以 `main()` 是作为 Zephyr main thread 执行的。J-Link `CONTROL=0x02` 说明 Thread mode 使用 PSP，这也符合 Zephyr 线程运行态。

---

### 4.8 当前 `hello_world ALIVE` 和 `tick` 是怎么打印出来的？

它们来自 `samples/hello_world/src/main.c`。

打印路径：

```text
main()
  -> bk_uart0_puts()
      -> bk_uart0_putc()
          -> 等 UART1 TX FIFO 非满
          -> 写 UART1 FIFO port 0x4583001C
```

字符串：

```c
bk_uart0_puts("\n>>> BK7258 Zephyr hello_world ALIVE <<<\n");
...
bk_uart0_puts("tick\n");
```

所以当前看到字符串，证明 `main()` 已经运行，但不证明 Zephyr console 已经适配。

---

### 4.9 `tick` 是 Zephyr system timer / `k_sleep` 驱动的吗？

不是。

当前 `tick` 是：

```text
busy loop / 临时轮询打印
```

原因是 `main.c` 中没有 `k_sleep()`，而是：

```c
for (volatile int i = 0; i < 3000000; i++) {
    /* 忙略延时 */
}
```

但是 system timer 驱动已编进镜像并会初始化：

```text
CONFIG_CORTEX_M_SYSTICK=y
sys_clock_driver_init = 0x02010988
sys_clock_isr         = 0x020109C0
```

当前结论要分开写：

```text
SysTick driver 已链接并注册初始化。
当前 tick 文本不依赖 SysTick / k_sleep，不能作为 system timer 正常工作的证明。
```

---

### 4.10 当前 UART 输出是正式 Zephyr console/UART driver 吗？

不是。

证据：

```text
# CONFIG_SERIAL is not set
# CONFIG_CONSOLE is not set
# CONFIG_CONSOLE_SUBSYS is not set
```

当前输出是 `main.c` 直接写 UART1 FIFO 寄存器。它是 bring-up 期临时 helper。

正式化目标应该是：

```text
DTS 描述 UART1
  -> Zephyr UART driver probe/init
      -> console chosen stdout-path
          -> printk/log 走 UART driver
```

---

### 4.11 这些结论如何影响下一阶段？

当前阶段说明：

1. Zephyr 已经能跑到 `main()`。
2. C runtime 基础成功。
3. main thread / PSP / kernel init 基础成功。
4. 但 UART、timer、interrupt、DTS/Kconfig 仍处于“能跑起来”和“正式 Zephyr 化”之间。

下一阶段不能直接说“系统全好了”，而应该逐项正式化：

```text
1. UART driver / console 正式化
2. system timer / k_sleep 验证
3. interrupt controller / NVIC + SoC IRQ 路径验证
4. Kconfig/devicetree 正式化
5. 移除临时 main.c 寄存器 helper
```

---

## 5. 验证方法

### 5.1 串口怎么看

当前成功基线：

```text
BL
APP?
OK
JMP
RP
>>> BK7258 Zephyr hello_world ALIVE <<<
tick
```

解释：

| 输出 | 来源 | 说明 |
|---|---|---|
| `BL` | custom bootloader | BootROM 已启动 custom bootloader |
| `APP?` | custom bootloader | bootloader 正在检查 app header |
| `OK` | custom bootloader | app MSP / Reset / magic 检查通过 |
| `JMP` | custom bootloader | 准备设置 VTOR/MSP 并跳 app |
| `R` | `soc_reset_hook()` | 已进入 Zephyr reset.S 后的 SoC hook |
| `P` | `soc_reset_hook()` | hook 继续执行到 return 前 |
| `hello_world ALIVE` | app `main()` | 已进入 Zephyr main thread/app main |
| `tick` | app busy loop | CPU 在 main 内循环打印 |

失败时：

| 现象 | 优先判断 |
|---|---|
| 只有 `BL` | app header 或 bootloader 读 app 失败 |
| 到 `OK` 没有 `JMP` | bootloader 跳转前卡住 |
| 到 `JMP` 没有 `R` | 没进 Zephyr reset.S / app Reset_Handler |
| 只有 `R` 没有 `P` | `soc_reset_hook()` 没走到 return 前 |
| 有 `RP` 没有 `hello_world` | 卡在 reset.S 后半段 / z_prep_c / z_cstart |
| 有 `hello_world` 没有持续 `tick` | main 运行后卡死，查 UART FIFO / busy loop / fault |

### 5.2 J-Link 怎么看

建议记录：

```text
reg
mem32 0x02010000,2      # app MSP / Reset
mem8  0x02010100,8      # app magic
mem32 0xE000ED08,1      # VTOR
mem32 0xE000E010,1      # SysTick CTRL
mem32 0xE000E014,1      # SysTick LOAD
mem32 0xE000E018,1      # SysTick VAL
```

关键判断：

| 项 | 正常值 / 范围 | 含义 |
|---|---|---|
| `PC` | `0x02010158..0x02010188` 附近 | 位于 `main()` |
| `VTOR` | `0x02010000` | 使用 app vector table |
| `IPSR` | `000` | 当前没有在异常/中断里 |
| `CONTROL` | `0x02` | Thread mode 使用 PSP |
| `PRIMASK` | `00` | 没有全局关中断 |
| `BASEPRI` | `00` | 没有用优先级门槛屏蔽普通 IRQ |
| `MSP` | `0x280xxxxx` | 主要作为异常/中断栈 |
| `PSP/SP` | `0x280xxxxx` | 当前线程栈 |

### 5.3 map/source 怎么看

#### 看启动链路

```text
z_arm_reset / __start  = 0x020106F8
z_prep_c               = 0x020107F0
z_cstart               = 0x02010CE0
main                   = 0x02010158
```

如果 PC 在这些地址附近，就能判断当前启动阶段。

#### 看 BSS/data

```text
__data_region_start      = 0x28000000
__data_region_end        = 0x28000010
__data_region_load_start = 0x02012474
__bss_start              = 0x28000010
__bss_end                = 0x280001D8
```

这些都应该落在合理区域：

- `0x020xxxxx`：flash/XIP 逻辑视图
- `0x280xxxxx`：SRAM

#### 看中断初始化路径

```text
z_arm_interrupt_init = 0x020108A4
z_soc_irq_init       = 无匹配
```

说明当前使用 ARM Cortex-M 通用 NVIC 初始化。

#### 看 UART 输出路径

```text
main          = 0x02010158
bk_uart0_putc = 0x02010140
bk_uart0_puts = 0x020119BE
```

说明输出来自 app 里的临时 helper。

---

## 6. 下一阶段最小实践方案

> 仍然坚持一次只验证一个变量。

### 6.1 第一优先级：证明 `k_sleep()` 是否工作

当前 `tick` 是 busy loop，不证明 system timer。

最小实践目标：

```text
只把 main.c 的 busy loop 延时替换为 k_sleep(K_MSEC(1000))。
不同时改 UART driver。
不同时改 DTS。
不同时改 interrupt controller。
```

成功标准：

```text
串口仍能每秒左右打印 tick。
没有 HardFault。
如果 J-Link halt 在 main thread 普通代码中，PRIMASK/BASEPRI 应通常为 00。
如果 J-Link halt 在 arch_cpu_idle()/WFI 附近，PRIMASK=01 可以是正常 idle 现场。
```

失败时优先查：

1. SysTick CTRL/LOAD/VAL。
2. SysTick ISR 是否触发。
3. VTOR 是否仍是 `0x02010000`。
4. `CONFIG_CORTEX_M_SYSTICK_INSTALL_ISR`。
5. `BASEPRI/PRIMASK` 是否屏蔽中断。

### 6.2 第二优先级：UART driver / console 正式化

在 `k_sleep()` 证明后，再做 UART 正式化。

最小实践目标：

```text
保留当前 UART1 golden state 认知。
新增/启用最小 UART polling driver。
让 printk() 走 Zephyr console。
```

成功标准：

```text
main.c 不直接写 0x4583001C。
printk("hello") 可以从 UART1 输出。
```

失败时优先查：

1. `CONFIG_SERIAL` / `CONFIG_CONSOLE` / `CONFIG_UART_CONSOLE`。
2. devicetree `chosen` stdout-path。
3. UART1 base address。
4. UART clock gate。
5. GPIO0/1 pinmux/pad golden state。

### 6.3 第三优先级：interrupt controller 正式化

当前只走通用 NVIC 初始化。后续如果 BK7258 有额外中断聚合/映射/安全门控，需要单独验证。

最小实践目标：

```text
先验证 SysTick exception。
再验证一个外设 IRQ，例如 UART RX IRQ。
最后再判断是否需要 CONFIG_ARM_CUSTOM_INTERRUPT_CONTROLLER / z_soc_irq_init。
```

### 6.4 第四优先级：Kconfig / devicetree 正式化

把当前硬编码知识沉淀到 Zephyr 标准配置：

```text
memory/SRAM/flash XIP 地址
UART1 base/irq/clock/pin
system timer 频率
interrupt 数量
board chosen console
```

成功标准：

```text
main.c 恢复接近 Zephyr 原生 hello_world。
硬编码寄存器 helper 从 sample 里移除。
启动仍稳定。
```

---

## 7. 实验记录：`k_sleep(K_MSEC(1000))` 后 halt 在 idle

### 7.1 实验改动

`main.c` 已从 busy loop 延时改为：

```c
while (1) {
    bk_uart0_puts("tick\n");
    k_sleep(K_MSEC(1000));
}
```

本次仍保留临时 UART helper，不改 UART driver / console / DTS / interrupt controller。

### 7.2 串口现场

```text
BL
APP?
OK
JMP
RP
>>> BK7258 Zephyr hello_world ALIVE <<<
tick
tick
```

这说明：

```text
main()
  -> 打印 tick
  -> k_sleep(K_MSEC(1000))
  -> main thread 睡眠
  -> 后续又被唤醒并再次打印 tick
```

如果 `k_sleep()` 完全不能唤醒 main thread，通常只会看到一次 `tick`，然后停住。

### 7.3 J-Link 现场

```text
PC      = 0x02011F62
LR      = 0x02011F9D
SP/PSP  = 0x28000DB8
MSP     = 0x280009D8
CONTROL = 0x02
IPSR    = 000 NoException
BASEPRI = 00
PRIMASK = 01
```

当前 map 对应：

```text
arch_cpu_idle = 0x02011F50 .. 0x02011F6A
idle          = 0x02011F88 .. 0x02011F9E
z_impl_k_sleep = 0x02012022 .. 0x02012060
```

所以：

```text
PC = 0x02011F62 位于 arch_cpu_idle() 内。
LR = 0x02011F9D 位于 idle() 返回/循环附近。
```

这不是卡在 `main()`，而是 main thread 已经睡眠，调度器切到了 idle thread。

### 7.4 为什么 `PRIMASK=01` 这次不是失败

`PRIMASK` 是 Cortex-M 的“全局普通中断开关”。

- `PRIMASK=00`：普通中断允许。
- `PRIMASK=01`：普通中断暂时屏蔽。

之前在 main thread 普通运行态看到 `PRIMASK=01` 会很可疑。但这次 PC 位于 `arch_cpu_idle()`，源码中 idle 入口明确执行：

```c
__disable_irq();
__set_BASEPRI(0);
__ISB();
SLEEP_IF_ALLOWED(__WFI);
...
__enable_irq();
```

也就是说，idle 路径会先关 PRIMASK，准备进入 WFI；被中断唤醒后再重新开中断。

因此本次现场：

```text
PC      = arch_cpu_idle() 内
PRIMASK = 01
BASEPRI = 00
IPSR    = 000
```

符合 Zephyr idle/WFI 前后的正常状态，不能按失败判断。

### 7.5 本次实验结论

本次已经初步证明：

```text
k_sleep(K_MSEC(1000))
  -> main thread 能睡眠
  -> kernel 能切到 idle thread
  -> system timer / scheduler 至少能让 tick 再次出现
```

这比上一阶段 busy loop `tick` 更进一步：现在的 `tick` 已经不再靠空转延时，而是走 Zephyr sleep/timeout/scheduler 路径。

仍需注意：

```text
这证明 system timer 基础链路可用；
但 UART 输出仍是临时 helper，不是 Zephyr console；
外设 IRQ / UART driver / DTS 仍未正式化。
```

### 7.6 SysTick 寄存器实测

J-Link 实测：

```text
mem32 0xE000E010,1  # SysTick CTRL
E000E010 = 00000007

mem32 0xE000E014,1  # SysTick LOAD
E000E014 = 00FFCC5F

mem32 0xE000E018,1  # SysTick VAL
E000E018 = 0055B59C

mem32 0xE000ED08,1  # VTOR
E000ED08 = 02010000
```

解释：

| 寄存器 | 实测值 | 说明 |
|---|---:|---|
| `SysTick CTRL` | `0x00000007` | bit0 `ENABLE`=1，bit1 `TICKINT`=1，bit2 `CLKSOURCE`=1 |
| `SysTick LOAD` | `0x00FFCC5F` | SysTick reload 值非 0，timer 已被 Zephyr 配置 |
| `SysTick VAL` | `0x0055B59C` | 当前计数值，说明 SysTick 处于有效计数状态 |
| `VTOR` | `0x02010000` | 异常/中断向量表仍指向 Zephyr app vector table |

`CTRL=0x7` 是本阶段最关键证据：

```text
ENABLE   = 1  # SysTick 开启
TICKINT  = 1  # 计数到期会产生 SysTick exception
CLKSOURCE= 1  # 使用处理器时钟
```

`LOAD=0x00FFCC5F` 接近 24-bit SysTick 的上限，这是 tickless/kernel sleep 场景下的正常现象。`k_sleep(K_MSEC(1000))` 不一定要求 SysTick 一次装载 1 秒，因为 Cortex-M SysTick 是 24-bit 计数器；Zephyr 可以分段或按 tickless 策略重新装载。

本次补充结论：

```text
k_sleep() 基础链路已经成立：
main thread sleep
  -> SysTick 已启用并允许中断
  -> VTOR 指向 Zephyr app
  -> scheduler 可以切到 idle
  -> 后续 tick 能再次打印
```

### 7.7 下一步验证建议

1. 多观察几轮串口 `tick`，确认不是只出现两次，而是持续每秒左右输出。
2. 如果持续稳定，本阶段可以判定通过。
3. 下一阶段再进入 UART driver / console 最小化，不要继续在 timer 上同时引入新变量。

---

## 8. 本阶段结论

当前 BK7258/T5AI Zephyr 适配已经越过：

```text
reset.S -> soc_reset_hook return -> z_prep_c -> z_cstart -> main
```

这证明：

1. app header / VTOR / MSP / Reset_Handler 链路成立。
2. `z_prep_c()` 基础 C runtime 初始化没有阻塞。
3. BSS/data 地址当前可用。
4. Zephyr kernel 能创建并切换到 main thread。
5. 当前 `main()` 在 Thread mode + PSP 下运行。

但必须明确：

```text
当前 tick 是 busy loop，不是 k_sleep/system timer 证明。
当前 UART 是临时寄存器 helper，不是正式 Zephyr UART console driver。
当前中断初始化是 ARM 通用 NVIC 路径，不是 BK7258 自定义 interrupt controller 路径。
```

下一阶段建议先只验证 `k_sleep()`，再进入 UART driver / console 正式化。
