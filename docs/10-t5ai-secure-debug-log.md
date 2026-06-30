# T5AI 安全调试实战记录

> 本文档记录在涂鸦 T5AI 开发板上**逆向分析 SWD 调试锁定**的完整过程。
> 从"烧录无反应"开始，一步步揭示 BK7236/T5AI 的安全机制。
> 这是真实 IoT 设备逆向的典型案例——黑盒分析、源码对照、协议推理。

---

## 0. 背景与起点

### 已有条件

- 涂鸦 T5AI 开发板（基于 Beken BK7258 IP）
- Windows + BKFIL 烧录工具
- J-Link V9 调试器
- bk_idk 源码（Beken 官方 SDK）
- TuyaOpen 源码（涂鸦 SDK，含 T5AI 平台）
- 编译好的 Zephyr hello_world.bin（~9KB）

### 遇到的问题

Zephyr 镜像通过 BKFIL 烧录到 0x0 后，串口**无任何输出**。
即使加 `soc_reset_hook` 在最早时机戳 UART 寄存器，仍然无输出。
本文档记录找出**为什么没输出**的完整调查过程。

---

## 1. 硬件身份核实

### 1.1 三个层面的身份

芯片身份有**三个不同层面**，容易混淆：

| 层面 | 值 | 来源 | 可靠度 |
|---|---|---|---|
| **Marketing 名** | 涂鸦 T5AI / Beken BK7258 | 产品包装/丝印 | 营销名称，可能跟芯片 ID 不同 |
| **芯片 ID** | **BK7236** | BKFIL 通过 boot ROM 协议读取 | 硬件事实 |
| **CPU 核心** | **ARM China STAR-MC1 r1p0** | J-Link 通过 SWD 读 CPUID | 硬件事实 |

### 1.2 初始误判

Zephyr 移植最初按 **Cortex-M33 + 120MHz** 配置（基于"BK7258"的 marketing 资料）。
烧录后无反应——因为实际 CPU 核心和频率都不同。

### 1.3 BKFIL 芯片 ID 确认

BKFIL 烧录 log 第一行就是关键证据：

```
Current Chip is : BK7236
```

BKFIL 通过 UART 握手从 boot ROM 读出芯片 ID —— **BK7236**（不是 BK7258）。
BK7236 和 BK7258 是同系列，寄存器地址相同（FLASH=0x02000000, SRAM=0x28000000, UART0=0x44820000）。

### 1.4 J-Link CPUID 确认

用 J-Link connect 读 CPUID（详见第 4 节），得到：

```
CPUID = 0x631F1320
Implementer = 0x63 (ARM China)   ← 不是标准 ARM UK！
Found STAR r1p0, Little endian
```

**CPU 核心 = ARM China STAR-MC1**（不是标准 Cortex-M33）：

| 对比项 | Cortex-M33（假设） | STAR-MC1（实际） |
|---|---|---|
| Implementer | 0x41 (ARM UK) | **0x63 (ARM China)** |
| 核心名 | Cortex-M33 | **STAR-MC1 r1p0** |
| 频率 | 假设 120MHz | **480 MHz** |
| 性能 | ~1.5 CoreMark/MHz | **3.84 CoreMark/MHz** |
| FPU | 可选 | 双精度 |
| ITCM/DTCM | 可配置 | 16KB + 16KB |
| TrustZone | 可选 | 内置 |
| 指令集 | ARMv8-M Thumb-2 | ARMv8-M Thumb-2（兼容） |

规格书也确认：*"Armv8-M **STAR-MC1** MCU，频率高达 480 MHz"*

### 1.5 STAR-MC1 与 Cortex-M33 的关系

```
ARMv8-M Mainline 架构（共同基础）
  ├── ARM UK 设计
  │     └── Cortex-M33 / Cortex-M35P / Cortex-M55
  └── ARM China（安谋中国）设计
        └── STAR-MC1 / STAR-MC2
```

- **架构兼容**：都是 ARMv8-M，Thumb-2 指令集相同
- **核心不同**：CPUID 不同，微架构不同，性能不同
- **Zephyr 影响**：可能需要专门的 STAR-MC1 支持（不能直接用 Cortex-M33 配置）

### 1.6 对 Zephyr 移植的影响

Zephyr 当前配置（错误）：

```kconfig
# 假设的配置
CONFIG_CPU_CORTEX_M33=y          # 应该是 STAR-MC1
CONFIG_SYS_CLOCK_HW_CYCLES_PER_SEC=120000000   # 应该是 480000000
```

实际需要：
- CPU 核心：STAR-MC1（ARMv8-M Mainline，指令集兼容 Cortex-M33）
- 频率：480 MHz
- I-Cache：32 KB, 512 Sets, 32 Bytes/Line, 2-Way
- D-Cache：16 KB, 128 Sets, 32 Bytes/Line, 4-Way

**注意**：即使 boot ROM header 格式搞定了，Zephyr CPU 配置错误也会导致
早期初始化崩溃（时钟树、缓存配置、MPU 设置等）。

### 1.7 教训

1. **芯片 marketing 名 ≠ 芯片 ID**：BK7258 是 marketing 名，BK7236 是芯片 ID
2. **同系列不同核心**：BK7258/BK7236 可能用不同的 CPU 核心
3. **Cortex-M33 ≠ STAR-MC1**：架构兼容但核心不同，CPUID 不同
4. **做移植前先确认 CPUID**：用 J-Link 读 CPUID 是最可靠的方法

---

## 2. 镜像格式逆向

### 现象

BKFIL 烧 bk_idk prebuilt `ab_bootloader.bin` 到 0x0，串口无输出。
烧 bk_idk `normal_bootloader.bin` 到 0x0，串口无输出。
烧 Zephyr packaged bin 到 0x0，串口无输出。

### 关键对比

找到涂鸦固件 `T5-ai-project_QIO_1.0.0.bin`（2.1MB，完整 flash 镜像），
跟 bk_idk prebuilt `bootloader.bin` 对比前 0x130 字节：

| 偏移 | bk_idk bootloader | 涂鸦固件 | 差异 |
|---|---|---|---|
| 0x000 | `0000 0328 c101 0002` | `0000 0328 c101 0002` | ✅ vector table 相同 |
| 0x100 | `424b 3732 3336` (BK7236) | `0000 0000 0000` | ❌ bk_idk magic 在此 |
| 0x110 | `0000 0000 0000` | `424b 3732 3336` (BK7236) | ❌ 涂鸦 magic 在此 |

### 核心发现

**涂鸦的 magic "BK7236\0" 在偏移 0x110，不是 bk_idk 的 0x100！**

差异是 0x10（16 字节）。我们之前的打包脚本 `bk_image_patch.py` 把 magic 写在 0x100 —— **位置错了！**

### 涂鸦 partition 布局

从涂鸦固件烧录后的串口 log：
```
u_bootloader enter
jump toxx:0x2010000       ← app 在 0x02010000
```

| 项 | bk_idk 假设 | 涂鸦实际 |
|---|---|---|
| Bootloader | 0x0 | 0x0（相同） |
| **App 地址** | 0x02011000 | **0x02010000** |
| **magic 偏移** | 0x100 | **0x110** |

### 修正打包脚本

```python
# bk_image_patch.py
MAGIC = b'\x42\x4b\x37\x32\x33\x36\x00'   # "BK7236\0"
MAGIC_OFFSET = 0x110   # 涂鸦 T5AI: 0x110（非 bk_idk 的 0x100）
```

---

## 3. SWD 调试全流程

### 3.1 接线

J-Link V9（20-pin）→ T5AI SWD 排针（10-pin）杜邦线飞线：

| J-Link Pin | 信号 | 板子 SWD 排针 |
|---|---|---|
| 1 | VCC/VTref | VCC/3V3 |
| 7 | TMS/SWDIO | SWDIO |
| 9 | TCK/SWCLK | SWCLK |
| **15** | **nSRST** | **nRST**（关键！） |
| 2/4/6/... | GND | GND |

**踩坑**：最初没接 Pin 15（nSRST），J-Link 报：
```
WARNING: RESET (pin 15) high, but should be low.
```
接上 RESET 线后才进入正常 reset 流程。

### 3.2 SWD 物理层成功

J-Link connect 后识别到：

```
Found SW-DP with ID 0x1BE12AEB       ← ARM China 自定义 ID
DPIDR: 0x1BE12AEB
CoreSight SoC-400 or earlier
AP[0]: AHB-AP (IDR: 0x1AEB0015)
CPUID register: 0x631F1320
Implementer code: 0x63 (ARM China)
Found STAR r1p0, Little endian.
```

**SWD 物理层完全通** —— 能识别芯片、读 CPUID、扫描 CoreSight 组件。

### 3.3 CPU halt 失败

但接下来：

```
J-Link> halt
WARNING: CPU could not be halted
```

**CPU 无法 halt！** 关键信息：

```
Security extension: implemented
Secure debug: disabled               ← 关键
```

### 3.4 halt 失败的原因分析

ARM TrustZone 调试机制：
- **DAP（Debug Access Port）**：独立硬件，用于 SWD 协议握手
- **AHB-AP**：总线访问端口，通过它读内存
- **CPU Debug Logic**：控制 CPU halt/step/breakpoint

J-Link 能识别 SW-DP（DAP 工作），但 halt 失败（CPU Debug Logic 被禁用）。
**`Secure debug: disabled`** 意味着 secure domain 的调试逻辑关闭。

### 3.5 按住 RESET 测试

```
J-Link> connect + h       ← CPU 在 reset 状态
PC = 00000000             ← 读到全 0（reset 默认值）
SP = 00000000
J-Link> regs              ← 松开 RESET 后
CPU is not halted !       ← CPU 跑起来后 SWD 失效
```

**结论**：CPU 在 reset 状态时 J-Link 能 halt（其实是 reset 停止），但 reset 释放后立即失去控制。

---

## 4. 锁定类型诊断

### 4.1 三种可能的锁

| 类型 | 位置 | 可逆性 |
|---|---|---|
| **EFUSE 永久锁** | 芯片熔丝 | ❌ 物理不可逆 |
| **软件禁用** | boot ROM / 固件写寄存器 | ✅ 可绕过 |
| **Secure boot 鉴权** | 需要 debug certificate | ⚠️ 需要私钥 |

### 4.2 擦除 flash 测试（关键！）

如果锁在**固件层**（涂鸦固件运行时禁用 SWD），擦除 flash 后应该恢复。
如果锁在**boot ROM 或 EFUSE 层**，擦除 flash 无效。

```cmd
bk_loader.exe erase -p 7 -b 115200 --chip-erase
```

擦除成功（"EraseFlash ->pass"），断电重新上电后立即 J-Link connect：

```
J-Link> halt
WARNING: CPU could not be halted       ← 仍然失败！
```

**擦除整个 flash 后 SWD 仍然不工作** → 锁**不在固件层**。

### 4.3 烧 bk_idk 原版固件测试

如果锁在**涂鸦固件层**（涂鸦代码禁用 SWD），烧 bk_idk 原版（开发用，不禁用 SWD）应该恢复。

烧 bk_idk `normal_bootloader.bin` 到 0x0，然后 J-Link connect：

```
J-Link> halt
WARNING: CPU could not be halted       ← 仍然失败！
```

**烧 Beken 原版固件后 SWD 仍然不工作** → 锁**不在涂鸦固件层**。

### 4.4 结论

```
擦除 flash       → SWD 不工作
烧 bk_idk 原版   → SWD 不工作
烧涂鸦固件       → SWD 不工作
```

**锁在 boot ROM 或 EFUSE 层** —— 每次 CPU 启动，boot ROM 都禁用 SWD，
与 flash 内容无关。

---

## 5. Secure Boot 机制深度分析（源码级）

### 5.1 发现 bootrom.bin

bk_idk 的 secure boot 测试项目提供了一份 boot ROM 镜像：

```
bk_idk/projects/security/secureboot_tfm_test/config/bk7236/bootrom.bin
大小: 73544 字节
```

这是 secure boot 测试用的 boot ROM 实现（链接到 SRAM，跟真实 mask ROM 逻辑相似）。

### 5.2 boot ROM 字符串分析

提取字符串找 secure boot 决策逻辑：

```
bk: aon boot flag=%x
bk: Read lifecycle: %s
bk: Secure boot can't be disabled when lifecycle > DM !
bk: Secure Boot Pubkey Hash in OTP are blank!
bk: Secure Boot is bypassed!
bk: Start Primary Boot...
bk: Primary Boot verified fail! Try Recovery Boot...
bk: Magic Number incorrect
bk: Bad Signature Scheme: 0x%x
bk: efuse data=%x
```

**完整启动决策树**：

```
CPU 上电
  ↓
读 OTP/EFUSE (hal_otp_init)
  ↓
读 Lifecycle 状态 (LCS)
  ├─ LCS ≤ DM (开发模式)
  │   └─ Secure boot 可选
  │       ├─ OTP 公钥哈希空白 → bypass
  │       └─ OTP 有公钥哈希 → 验签
  └─ LCS > DM (量产模式)
      └─ Secure boot 强制开启（不可禁用）
  ↓
读 manifest（镜像签名信息）
  ↓
验证签名 + Hash
  ├─ 通过 → 跳转到 app
  └─ 失败 → 尝试 Recovery Boot → 都失败则挂起
```

### 5.3 LCS 状态机（来自源码 `dubhe_otp.h`）

```c
DBH_DEV_LCS_CM      = 0,    // Chip Manufacturing（芯片制造，出厂初始）
DBH_DEV_LCS_DM      = 1,    // Development Mode（开发模式，可调试）
DBH_DEV_LCS_DD      = 3,    // Debug Disabled（调试禁用，量产）
DBH_DEV_LCS_DR      = 7,    // Deployed/RMA（部署/返修，最严格）
DBH_DEV_LCS_INVALID = 0xFF  // 无效
```

**单向状态机**（来自 `hal_otp_with_dubhe.c:265`）：

```c
if (cur_lcs > target_lcs) {
    // 错误：不能从高 LCS 回退到低 LCS
}
```

```
CM(0) → DM(1) → DD(3) → DR(7)
 出厂    开发    量产    返修
可调试   可调试   ❌锁    ❌锁
        ↑                ↑
       可回到这里吗？   到这里就永久锁死
```

### 5.4 OTP 完整布局（来自 `dubhe_otp.h`）

```
偏移    内容                         用途
0x00    MODEL_ID                     设备型号
0x04    MODEL_KEY                    厂商密钥
0x14    DEVICE_ID                    设备 ID
0x18    DEV_ROOT_KEY                 设备根密钥
0x28    SEC_BT_PK_HASH (32字节)      Secure Boot 公钥哈希
0x48    SEC_DBG_PK_HASH (32字节)     Secure Debug 公钥哈希
0x68    LCS (4字节)                  Lifecycle State ← 决定一切！
0x7C    LOCK_CTRL                    锁定控制
0x80    USR_NON_SEC_REGION           用户非安全区
```

### 5.5 LCS 读取实现（来自 `dubhe_otp.c`）

```c
static arm_ce_dev_lcs_t _arm_ce_get_lcs(void) {
    uint32_t output = 0;
    _DBH_READ_OTP_INFO(0x68, 4, &output);          // 读 OTP 偏移 0x68
    lcs = output & DBH_LIFE_CYCLE_MASK;
    if (lcs == 0 || lcs == 1 || lcs == 3 || lcs == 7)
        return lcs;
    else
        return 0xFF;  // INVALID
}
```

**LCS 通过 Dubhe 加密引擎读**，不是普通内存访问。

---

## 6. 尝试读 LCS（失败记录）

### 6.1 尝试 1：bk_efuse_read_byte

TuyaOS 有 `bk_efuse_read_byte(addr, data)` API。在涂鸦固件 `user_main()` 加诊断代码读 0x68：

```c
bk_efuse_driver_init();
uint8_t lcs_byte = 0xFF;
bk_efuse_read_byte(0x68, &lcs_byte);
```

**结果**：链接失败 —— `bk_efuse_read_byte` 在 CP（Co-Processor）库里，AP（Application Processor）没链接。

### 6.2 尝试 2：直接读 EFUSE 寄存器

查 efuse_ll.h 发现传统 EFUSE 控制器：

```
EFUSE_R_BASE = 0x44880000
EFUSE_F_ADDR = 5 bit (掩码 0x1F，最大地址 31)
```

**传统 EFUSE 只有 32 字节！** 地址 0x68 会被 mask 成 `0x68 & 0x1F = 0x08`，读错位置。

### 6.3 尝试 3：直接读 Dubhe 加密引擎寄存器（关键实验）

bk_idk 源码显示 Dubhe 加密引擎基地址 `DUBHE_BASE_S = 0x4b110000`：
- OTP Manager @ +0x400
- OTP Space @ +0x1000（LCS 在偏移 0x68）

在涂鸦固件 `user_main()`（`tal_log_init` 之后）加诊断代码：

```c
volatile uint32_t *dubhe = (volatile uint32_t *)0x4b110000U;
printf("LCS_raw=0x%08x\n", dubhe[(0x1000+0x68)/4]);
printf("SB_PK  =0x%08x\n", dubhe[(0x1000+0x28)/4]);
```

**结果（串口实际输出）**：
```
=====LCS=====
OTP_SET  = 0x00000001    (INIT_DONE=1, DIRECT_RD=0)
LCS_raw  = 0x00000000    ← LCS 读到 0
LCS_inv  = 0xFFFFFFFF    ← 取反
SB_PK    = 0x00000000    ← Secure Boot PK Hash 读到 0
DBG_PK   = 0x00000000    ← Debug PK Hash 读到 0
```

但同一次实验中，OTP Space 偏移 0x18-0x20（DEV_ROOT_KEY）**读到了非零值**：
```
+0x1018 = 0x59e34b8b
+0x101c = 0xae88f4c9
+0x1020 = 0x1c276473
```

### 6.4 TrustZone 安全过滤（最终发现）

**AP 能读 DEV_ROOT_KEY，但读不到 LCS/PK_HASH** —— 这是 TrustZone 安全访问控制：

| OTP 区域 | 偏移 | AP(non-secure) 读 | 实际含义 |
|---|---|---|---|
| MODEL_ID / MODEL_KEY | 0x00-0x13 | ✅ 可读 | 非敏感信息 |
| DEV_ROOT_KEY | 0x18-0x27 | ✅ 可读 | 设备根密钥（非安全侧可用） |
| **SEC_BT_PK_HASH** | **0x28-0x47** | ❌ **读出 0** | Secure Boot 公钥哈希（secure-only） |
| **SEC_DBG_PK_HASH** | **0x48-0x67** | ❌ **读出 0** | Secure Debug 公钥哈希（secure-only） |
| **LCS** | **0x68-0x6B** | ❌ **读出 0** | Lifecycle State（secure-only） |

**结论**：LCS 和 PK_HASH 是 **secure-only** 区域，AP（non-secure 代码）读取时被 TrustZone 过滤返回 0。

这意味着**无法通过 AP 固件读取 LCS 真实值**——除非：
1. 跑 secure 固件（TFM/secure boot ROM）
2. 或通过 CP 的 secure service 间接读取

### 6.5 根本障碍总结

T5AI 有**两套 OTP**：

| 类型 | 控制器 | 容量 | 存储 | 访问方式 |
|---|---|---|---|---|
| **传统 EFUSE** | 0x44880000 | 32 字节 | MAC/calibration | 直接寄存器 |
| **Dubhe OTP** | 0x4b110000+0x1000 | ~256 字节 | LCS/密钥/哈希 | Dubhe 引擎 + **TrustZone 过滤** |

**LCS 在 Dubhe OTP（偏移 0x68）**，但：
1. 传统 EFUSE 读不到（地址超出 32 字节范围）
2. 直接读 Dubhe OTP Space 被 TrustZone 过滤（secure-only，返回 0）
3. Dubhe 加密引擎驱动只在 CP 的 `secure_calibration` 组件里
4. AP 固件**无法读取 LCS 真实值**

### 6.4 多核架构限制

T5AI 是多核芯片：
- **AP**（Application Processor）：跑 LVGL/UI（我们的 user_main 在这）
- **CP**（Co-Processor）：跑 WiFi/蓝牙/**安全服务**

AP 想读 Dubhe OTP 需要：
1. 通过 IPC 调用 CP 的 secure service
2. 或者直接访问 Dubhe 寄存器（需要逆向加密引擎协议）

两者都超出"简单诊断"的范围。

---

## 7. Ghidra 反汇编涂鸦固件（重大突破）

### 7.1 分析目标

虽然 bk_idk 提供了 secure boot 源码，但**涂鸦固件本身是黑盒**（闭源二进制）。
用 Ghidra 反汇编涂鸦 UA bin（纯 app 代码），可以：
- 找到涂鸦定制的 boot 流程
- 定位 LCS 读取的实际寄存器地址
- 理解 secure boot 验签逻辑

### 7.2 Ghidra 导入配置（踩坑记录）

分析对象：`T5-ai-project_UA_1.0.0.bin`（1.9MB，纯 app 代码）

| 参数 | 正确值 | 选错的后果 |
|---|---|---|
| **Format** | Raw Binary | — |
| **Language** | `ARM:LE:32:v8-m:default` | 选 `BE`(大端) → 字节序反，SP 显示为 `00F70928h` 而非 `2809F700h` |
| **Endian** | **LE**（小端） | 选 BE → 所有反汇编都是垃圾 |
| **Base Address** | **`0x02010000`** | 设为 0x0 → 地址偏移，找不到字符串 |
| **调用约定** | default (AAPCS) | 选 APCS → 参数传递错误 |
| **Auto Analyze** | 勾选 Decompiler Parameter ID | 不勾 → 反编译质量差 |

**最关键的教训**：Cortex-M 用 **Thumb-2 指令集**，不是 32-bit ARM 指令。
如果反汇编结果全是 `ldmiaeq` / `subcs`（带条件后缀的 32-bit 指令），说明 Ghidra
用了 ARM 模式——需要从 vector table 自动识别 Thumb。

### 7.3 从 Vector Table 自动识别 Thumb

Ghidra 不会自动反汇编 Raw Binary。手动步骤：

1. 按 **G** → 输入 `02010000`（vector table 起点）
2. 按 **`** 键（反引号）循环数据类型 → 选 `undefined4`
3. 验证显示：
   ```
   02010000  undefined4  2809F700h    ← SP = 0x2809F700 ✓
   02010004  undefined4  02052E99h    ← Reset handler ✓
   ```
4. **双击 `02052E99h`** → Ghidra 跳到 `02052E98` 并自动用 Thumb 模式反汇编

地址 bit 0 = 1 是 ARM Cortex-M 的 **Thumb 标记**。Ghidra 从 vector table
跳转时自动识别这个 bit，切换到 Thumb 模式。

### 7.4 Reset Handler 分析（关键发现）

反汇编完全正确后，看到 Reset handler 的完整代码：

```assembly
; === 开启外设时钟 ===
02052E98  push {r3, lr}
02052E9A  ldr  r3, =0x44010000           ; SOC_SYS_REG_BASE
02052E9AA  ldr  r2, [r3, #0x30]          ; CPU_DEVICE_CLK_ENABLE
02052EB2  orr  r2, r2, #0x8000           ; 开启某时钟
02052EB6  str  r2, [r3, #0x30]

; === 访问 Dubhe 加密引擎 ===
02052EB8  ldr  r3, =0x4B100000           ; DUBHE_BASE_S
02052EBA  ldr  r2, [r3, #0x2C8]          ; 读控制寄存器
02052ECE  orr  r2, r2, #0x3              ; 设 bit 0-1
02052ED2  str  r2, [r3, #0x2C8]

; === ★ 读 LCS 值（关键代码）★ ===
02052ED6  ldr  r3, =0x4B100000           ; Dubhe base
02052ED8  ldr  r2, [r3, #0x2C4]          ; 条件寄存器
02052EDC  lsls r2, r2, #0x1F             ; 测试 bit 0
02052EDE  bmi  LAB_02052EF0              ; bit 0=1 → 跳过 LCS 检查
02052EE0  ldr  r3, [r3, #0x7C8]          ; ★ Dubhe + 0x7C8 = LCS 镜像！
02052EE4  and  r3, r3, #0xF              ; 取低 4 位
02052EE8  cmp  r3, #0x7                  ; 跟 7 比较（LCS = DR?）
02052EEA  itt eq                         ; 如果 == 7
02052EEC  ldr  r2, =0x44890000           ; 配置安全外设
02052EEE  str  r3, [r2, #0x8]
```

### 7.5 LCS 镜像寄存器发现

**关键发现**：涂鸦固件的 Reset handler 从 **Dubhe + 0x7C8** 读取 LCS 值，
不是从 OTP Space + 0x68！

| 之前尝试的地址 | 结果 | 原因 |
|---|---|---|
| OTP Space + 0x68 (`0x4B111068`) | 读到 0 | OTP 直接读取被 TrustZone 过滤 |
| **Dubhe + 0x7C8 (`0x4B1007C8`)** | **待验证** | **LCS 状态镜像寄存器**（Dubhe 控制器自动加载） |

Dubhe 加密引擎在初始化时把 OTP 中的 LCS 加载到内部状态寄存器（+0x7C8），
AP 代码读这个镜像就能获取当前 LCS——不需要直接访问 OTP。

这是 bk_idk 源码中 `_arm_ce_get_lcs()` 的实际硬件路径：
```
源码: _DBH_READ_OTP_INFO(0x68, ...) → 间接通过 Dubhe 引擎读
实际: Dubhe 控制器自动把 OTP LCS 加载到 +0x7C8 镜像寄存器
```

### 7.6 Ghidra 分析的价值

| 发现 | 价值 |
|---|---|
| LCS 镜像在 Dubhe + 0x7C8 | 可以用 AP 代码直接读到 LCS 真实值 |
| Reset handler 在 boot 早期检查 LCS | 理解 secure boot 决策流程 |
| 条件寄存器 Dubhe + 0x2C4 | 控制是否检查 LCS |
| 0x44890000 外设 | DR 模式下配置的安全外设 |

**从反汇编到发现只用了 10 分钟**——Ghidra 的价值远超手工分析。

### 7.7 LCS 实际读取结果（颠覆性发现）

在涂鸦固件 user_main 加代码读 Dubhe+0x7C8，串口实际输出：

```
=====LCS MIRROR=====
Dubhe+0x7C8 = 0x00000001  & 0xF = 1
DM (Development) - SWD should work!
Dubhe+0x2C4 = 0x00000001  bit0 = 1
=====END=====
```

**LCS = 1 = DM（Development Mode）！！！**

这彻底推翻了第 9 章基于行为推断的"LCS > DM（量产模式）"结论。

### 7.8 DM 模式下的重新理解

| 现象 | 之前的推断 | DM 模式下的真实解释 |
|---|---|---|
| 无签名镜像不跑 | secure boot 拒绝 | ❌ **镜像 header 格式不完整** |
| SWD halt 失败 | EFUSE 永久锁 | ❌ **可能是软件禁用或时序问题** |
| 擦除 flash 后 SWD 不工作 | boot ROM 层锁 | ❌ **boot ROM 进入下载循环，SWD 时序冲突** |
| 涂鸦签名固件能跑 | 有签名密钥 | ❌ **有完整 header 数据** |

**DM 模式下 secure boot 可以 bypass，自编镜像理论上可以运行！**

### 7.9 之前推断错误的原因

第 9 章通过"4 个无签名固件都不跑"推断 LCS > DM，但忽略了第三种可能：

```
原因 A：secure boot 拒绝（签名验证失败）   ← 之前假设的
原因 B：boot ROM 直接跳转失败              ← 没考虑
原因 C：镜像 header 格式不完整              ← 真实原因
```

涂鸦固件在偏移 0x040-0x10F 有额外 header 数据（CRC、版本等），bk_idk 和 Zephyr
都缺少这些数据。boot ROM 在 DM 模式下不验证签名，但**仍然校验 header 格式**——
没有正确的 header 就不跳转。

**教训：行为推断可能遗漏替代解释。只有读到实际寄存器值才能确认。**

---

## 8. 网络搜索结果

### 8.1 公开破解方法

搜索 BK7258/BK7236 SWD unlock，**没有找到公开的破解成功案例**。

找到的相关资料：
- [BK7258 固件逆向防护](https://www.cnblogs.com/vboxprotector/p/19396801.html) —— 讲**软件层**禁用 SWD 的方法（`board_debug_disable`），不是 EFUSE 锁
- [Realtek SWD 保护文档](https://aiot.realmcu.com/zh/latest/rtos/secure/swd_protection/index.html) —— 通用 ARM MCU 的 eFuse 保护机制说明
- [Cionlabs BK7238 JTAG 指南](https://cionlabs.com/knowledge-base/jtag-debugging-setup/) —— 用 JTAG（不是 SWD）调试 BK7238

### 8.2 软件禁用 vs 硬件锁

博客园文章显示 BK7258 有软件禁用 SWD 的方法：

```c
void board_debug_disable() {
    *(volatile uint32_t *)0x40000008 |= (1 << 24);  // 禁用 SWD 时钟
    pinmux_set_function(PB0, PB0_GPIO);              // 复用为 GPIO
}
```

**但这是软件禁用（可逆）**，跟我们遇到的 boot ROM/EFUSE 锁（不可逆）不同。

### 8.3 OpenBeken 社区

[OpenBeken 项目](https://github.com/openshwprojects/OpenBK7231T_App) 专门逆向 Beken 芯片，
但主要支持老款 BK7231T/N，**BK7258/BK7236 支持有限**。

---

## 9. 最终结论（已更新）

### 11.1 LCS 状态确认

通过 Ghidra 反汇编找到 LCS 镜像寄存器（Dubhe+0x7C8），实际读取确认：

```
LCS = 1 = DM (Development Mode)
```

**T5AI 开发板处于开发模式，不是量产模式。**

### 11.2 重新理解 SWD 锁定

基于完整诊断：

| 测试 | 结果 | DM 模式下的重新理解 |
|---|---|---|
| 擦除 flash 后 SWD 不工作 | boot ROM 进入下载循环 | SWD 时序跟下载循环冲突 |
| 烧 bk_idk 原版 SWD 不工作 | 固件可能禁用 SWD | bk_idk 可能有 board_debug_disable |
| SWD 物理层通 | DAP 工作 | 硬件接线正确 |
| CPU halt 失败 | 调试逻辑可能被软件禁用 | **不是永久锁，可能恢复** |

**更新结论：SWD 不是永久锁死。LCS=DM 允许调试，只是被软件或时序问题阻止。**

### 11.3 无签名镜像不跑的真正原因

不是 secure boot 拒绝，而是 **镜像 header 格式不完整**：

| 固件 | 0x040-0x10F 区域 | 能跑？ |
|---|---|---|
| 涂鸦固件 | ✅ 有完整 header（CRC、版本等） | ✅ 跑 |
| bk_idk | ❌ 全 0 padding | ❌ 不跑 |
| Zephyr | ❌ vector table 延续 | ❌ 不跑 |

boot ROM 在 DM 模式下不验证签名，但**仍然校验 header 格式**。

### 11.4 恢复 SWD / 运行自编镜像的可能性

| 方法 | 可行性 | 说明 |
|---|---|---|
| 补全 header 格式 | ✅ 高 | 分析涂鸦 header 数据，补到 Zephyr 打包 |
| 找到 board_debug_disable 并绕过 | ✅ 高 | Ghidra 反汇编找 SWD 禁用代码 |
| 修复 SWD 时序 | ⚠️ 中 | 用 connect under reset 抓住窗口 |
| 擦除 flash | ❌ | boot ROM 进入下载循环 |
| 改 EFUSE LCS | ❌ | LCS=DM 已经是最低调试模式，无法更好 |

**LCS=DM 意味着自编镜像和 SWD 调试都有恢复希望！**

---

## 10. 涂鸦 bootloader + Zephyr app 方案

### 10.1 方案设计

基于 LCS=DM 的发现，设计了**涂鸦 bootloader + Zephyr app** 方案：

```
Flash 布局：
  0x00000-0x0FFFF: 涂鸦 bootloader（从 QIO bin 提取，格式正确）
  0x10000-0x209000: Zephyr app（magic @ offset 0x100，无 CRC 块化）
```

优势：
- 不需要自己处理 bootloader 的复杂 header 格式
- 涂鸦 bootloader 已知能跑（有正确 CRC 块化 + magic）
- 只需让 Zephyr app 格式被 bootloader 接受

### 10.2 UA bin 格式分析

涂鸦 UA bin（纯 app）格式比 QIO bin（完整镜像）简单：

| 特性 | QIO bin (bootloader) | UA bin (app) |
|---|---|---|
| magic 偏移 | 0x110（CRC 块化后） | **0x100**（无 CRC） |
| CRC 块化 | ✅ 有（每 34 字节 + 2 CRC） | ❌ **无** |
| 烧录地址 | 0x0 | **0x10000** |

app 不需要 CRC 块化 → 打包脚本大大简化。

### 10.3 Zephyr 链接地址修改

从 `0x02000000`（Flash base）改为 `0x02010000`（app 地址）：

```dts
/* bk7258_evb.dts */
flash0: flash@2010000 {
    compatible = "soc-nv-flash";
    reg = <0x02010000 0x003F0000>;    /* ~4 MB - 64K bootloader */
};
```

来源：涂鸦串口 log `jump to 0x2010000`。

### 10.4 烧录测试结果

烧涂鸦 QIO bin 到 0x0 + Zephyr app 到 0x10000，**Zephyr 串口无任何输出**。

之前看到的以下 log 来自**涂鸦 QIO 固件运行**（不是 Zephyr）：
```
sys_hal_early_init success              ← 涂鸦 bootloader
write 0x44820010=0x2c1b                 ← 涂鸦 bootloader 配置 UART0
use_apll_set_baudrate success           ← 涂鸦 bootloader
================
CheckCRC ->fail ,Address = 0x00209000   ← 涂鸦固件自身 CRC 校验（与 Zephyr 无关）
```

**重要澄清**：`CheckCRC ->fail` 是涂鸦固件运行时的 OTA 自检 log，
跟 Zephyr 完全无关。Zephyr 烧进去后**从来没有产生过任何串口输出**。

### 10.5 Zephyr 无输出的真实原因（已确认！）

**通过 soc_reset_hook 三重诊断确认：boot ROM 没有跳转到 Zephyr。**

在 Zephyr `soc_reset_hook` 中加三重诊断：
```c
void soc_reset_hook(void) {
    // 1. 启用 SWD（写 DEBUG_CONFIG）
    *(volatile uint32_t *)0x440100E0 = 0xFFFFFFFF;
    *(volatile uint32_t *)0x440100E4 = 0xFFFFFFFF;
    // 2. 戳 UART 输出 'R'
    *(volatile uint32_t *)0x44010030 |= (1 << 2);
    *(volatile uint32_t *)0x4482001C = 'R';
    // 3. 死循环
    while (1) {}
}
```

烧到 flash 0x0 后结果：

| 诊断指标 | 结果 | 含义 |
|---|---|---|
| 串口输出 'R' | ❌ 无 | UART 没戳 |
| Secure debug: enabled | ❌ disabled | DEBUG_CONFIG 没写 |
| J-Link halt 成功 | ❌ 失败 | SWD 没启用 |

**三个指标全部失败 = soc_reset_hook 没执行 = boot ROM 没跳转到 Zephyr。**

### 10.6 完整问题链确认

```
LCS = DM（secure boot bypass）✓ 确认
  ↓ 但
boot ROM 仍然校验 header 格式 ✓ 确认
  ↓ 我们的 Zephyr 缺少正确 header
boot ROM 不跳转 ✗ 确认
  ↓ Zephyr 代码根本没执行
无输出 + SWD 不可用 ✗ 确认
```

**问题精确锁定**：boot ROM 的 header 格式校验。
LCS=DM 只 bypass 签名验证，不 bypass header 格式校验。

### 10.7 下一步方案（三个方向）

#### 方案 1：涂鸦 header + Zephyr 代码拼合（最快验证）

把涂鸦固件已知的正确 header（0x000-0x13F）直接拿来用，
只改 vector table 的 Reset handler 指向 Zephyr：

```
涂鸦 header (0x000-0x13F, 含 magic + version + CRC)
  + Zephyr 代码 (0x140+)
  ↓ 改 Reset = Zephyr Reset_Handler 地址
  ↓ 烧到 flash 0x0
boot ROM 接受涂鸦 header → 跳转 → Zephyr 跑！
```

优势：不需要理解 header 每个字段，直接复用涂鸦格式。

#### 方案 2：J-Link 完全绕过 boot ROM

利用已恢复的 SWD（通过涂鸦固件启用）：
```
1. 烧涂鸦固件 → 启用 SWD → J-Link halt
2. J-Link loadbin 烧 Zephyr 到 flash
3. setpc 到 Zephyr Reset_Handler
4. go（不需要 boot ROM 跳转！）
```

优势：完全绕过 header 校验。
劣势：每次上电需要 J-Link 手动跳转。

#### 方案 3：分析 bootrom.bin 找 header 格式

用 Ghidra 分析 bk_idk 的 bootrom.bin（73KB 测试版），
找 magic 校验逻辑和需要的 header 字段：

- magic 校验在哪个偏移
- version 字段是否必需
- CRC 怎么计算
- size 字段在哪

优势：从根本上理解 header 格式，能自己打包。

### 10.6 当前进展与下一步

```
✅ LCS=DM 确认（secure boot 可 bypass）
✅ 涂鸦 bootloader 能跑（但只跑它自己，不跳 Zephyr）
✅ UA bin 格式分析（magic @ 0x100, 无 CRC 块化）
❌ Zephyr 烧进去无任何输出（boot ROM 是否跳转未知）
```

下一步方向（按优先级）：

1. **用 Ghidra 分析 boot ROM 跳转逻辑**
   - boot ROM 在什么条件下跳转到 0x0（或 0x10000）
   - 是否需要特定 header 字段（不只是 magic）
   - 在 UA bin 中找 boot ROM 读取的 header 结构

2. **修正 Zephyr CPU 配置**
   - 改 CONFIG_CPU_CORTEX_M33 → STAR-MC1（如果 Zephyr 支持）
   - 改 SYS_CLOCK_HW_CYCLES_PER_SEC 120MHz → 480MHz
   - 确保 Reset_Handler 不会在早期初始化崩溃

3. **简化诊断**
   - 写一个最小的裸 Reset_Handler（纯汇编戳 UART）
   - 不依赖 Zephyr 任何初始化
   - 验证 boot ROM 是否跳转到我们的代码

### 10.7 ★ SWD 调试恢复（重大突破）★

**通过修改涂鸦固件启用 SWD，成功恢复 J-Link 调试！**

#### 发现过程

bk_idk 源码中找到 debug 控制寄存器（`sys_ll.h:5959`）：
```
sys_debug_config0 @ 0x440100E0  (SOC_SYS_REG_BASE + 0x38*4)
sys_debug_config1 @ 0x440100E4  (SOC_SYS_REG_BASE + 0x39*4)
```

在涂鸦固件 `user_main()` 中加代码：
```c
volatile uint32_t *dbg0 = (volatile uint32_t *)0x440100E0;
volatile uint32_t *dbg1 = (volatile uint32_t *)0x440100E4;

// 读当前值
PR_NOTICE("DEBUG_CONFIG0 = 0x%08x", *dbg0);  // = 0x00000000

// 启用所有 debug 功能
*dbg0 = 0xFFFFFFFF;
*dbg1 = 0xFFFFFFFF;

// 死循环等 J-Link
while (1) {}
```

#### 实际结果

串口输出：
```
DEBUG_CONFIG0 = 0x00000000        ← 原来 debug 被禁用！
DEBUG_CONFIG1 = 0x00000000
After enable: DEBUG_CONFIG0 = 0xffffffff
After enable: DEBUG_CONFIG1 = 0xffffffff
SWD enabled! Connect J-Link NOW and halt!
```

J-Link 连接结果：
```
Secure debug: enabled              ← ★ 从 disabled 变成 enabled！
J-Link> halt
PC = 08068580, CycleCnt = 20FA99D1 ← ★ halt 成功！
SP = 2809F698, MSP = 2809F698
LR = 02055679                       ← 在 app 代码区域
```

#### 核心发现

**SWD 锁不是 EFUSE 永久锁，是软件寄存器锁！**

| 之前认为 | 实际 |
|---|---|
| EFUSE 永久锁 | ❌ **软件寄存器锁** |
| LCS 导致 | ❌ **DEBUG_CONFIG0/1 寄存器** |
| 无法恢复 | ✅ **写 0xFFFFFFFF 即恢复** |

整个 SWD 调试锁定的根源：
- 寄存器 `DEBUG_CONFIG0` (0x440100E0) = 0 → debug 禁用
- 寄存器 `DEBUG_CONFIG1` (0x440100E4) = 0 → debug 禁用
- 这可能是 boot ROM 或涂鸦固件在启动时设置的

#### 看门狗超时问题

初次 halt 成功后过几秒，CPU 被**看门狗超时复位**（PC 变成全 0）。
涂鸦固件的独立看门狗（IWDT）在 halt 时继续运行。

解决：在涂鸦固件中禁用看门狗 + 持续重新启用 SWD：
```c
// 禁用看门狗
*(volatile uint32_t *)0x44000600 = 0;  // AON_WDT
*(volatile uint32_t *)0x44800000 = 0;  // WDT

// while(1) 里持续操作
while (1) {
    *dbg0 = 0xFFFFFFFF;  // 持续启用 SWD
    *aon_wdt = 0;        // 持续禁用看门狗
}
```

**但代码禁用不彻底**——涂鸦固件可能在别处重新启用 IWDT。
最终解决：用 **J-Link Commander Script** 在 halt 后**立即**写寄存器禁用看门狗。

#### 完整调试流程（Commander Script）

创建 `debug.txt`：
```
halt
w4 0x44000600 0           # 禁用 AON_WDT
w4 0x44800000 0           # 禁用 WDT
mem32 0x02000000 4        # 读 Flash
mem32 0x4B1007C8 4        # 读 Dubhe LCS
mem32 0x440100E0 4        # 读 DEBUG_CONFIG
savebin bootrom.bin 0x06000000 0x20000  # dump boot ROM
regs
```

在涂鸦固件输出 `SWD enabled!` 后立即执行：
```cmd
JLink.exe -device CORTEX-M33 -if SWD -speed 1000 ^
  -autoconnect 1 -CommanderScript debug.txt
```

**一条命令完成全部操作**——halt → 禁用看门狗 → 读内存 → dump。

#### 最终读取结果

成功读到的数据：

| 地址 | 读到 | 含义 |
|---|---|---|
| `0x02000000` | `28030000 020001C1` | Flash vector table：SP=0x28030000, Reset=0x020001C1（涂鸦 bootloader） |
| `0x4B1007C8` | `00000001` | Dubhe LCS = 1 = **DM（开发模式）** 最终确认 ✓ |
| `0x440100E0` | `FFFFFFFF` | DEBUG_CONFIG0 = 我们写入的值（SWD 已启用） |
| `0x06000000` | `FFFFFFFF...` | **boot ROM 全 0xFF（读不到）** |

#### boot ROM 读不到的原因

boot ROM（0x06000000）通过 SWD 读到的全是 0xFF——这是**芯片硬件总线设计**：

```
CPU ←→ ICODE（指令总线）←→ Boot ROM ✓  (CPU 能执行)
J-Link ←→ AHB-AP ←→ DATA（数据总线）←×← Boot ROM (调试器读不到)
```

Boot ROM 只连指令总线，不连数据总线。不是安全保护，是物理设计。
**dump boot ROM 的唯一方法**：让 CPU 执行代码从 ROM 拷贝到 SRAM。

### 10.8 SWD 调试总结

#### 最终状态

| 能力 | 状态 | 说明 |
|---|---|---|
| halt CPU | ✅ | 通过涂鸦固件启用 DEBUG_CONFIG |
| 读 Flash | ✅ | 验证镜像内容 |
| 读 SRAM | ✅ | 看运行时数据 |
| 读外设寄存器 | ✅ | DEBUG_CONFIG/Dubhe/SYS_REG |
| 读 OTP/LCS | ✅ | Dubhe+0x7C8 = LCS 镜像 |
| 读 boot ROM | ❌ | 硬件总线限制（ROM 只连 ICODE） |
| 写 Flash | ✅ | loadfile 烧录 |
| 设断点 | ✅ | 8 个硬件断点 |
| 单步 | ✅ | step 命令 |

#### SWD 锁定机制完整图景

```
┌────────────────────────────────────────────┐
│  BK7236/T5AI SWD 锁定真相                   │
├────────────────────────────────────────────┤
│                                            │
│  锁定来源：DEBUG_CONFIG0/1 寄存器 = 0       │
│  （不是 EFUSE！不是 LCS！不是 TrustZone！）  │
│                                            │
│  寄存器地址：                               │
│    0x440100E0 (sys_debug_config0)          │
│    0x440100E4 (sys_debug_config1)          │
│                                            │
│  启用方法：                                 │
│    写 0xFFFFFFFF 到两个寄存器               │
│    Secure debug: disabled → enabled        │
│                                            │
│  谁设置的？                                 │
│    boot ROM 或涂鸦固件在启动时清零          │
│                                            │
│  限制：                                     │
│    需要 CPU 先跑起来才能写寄存器            │
│    不能从 reset 直接启用（需要借助固件）     │
│                                            │
└────────────────────────────────────────────┘
```

#### 借助涂鸦固件实现 SWD 的方法

由于 DEBUG_CONFIG 需要 CPU 执行代码才能写，**不能从 reset 直接启用 SWD**。
解决方案：在涂鸦固件 `user_main` 里加代码：

```c
void user_main(void) {
    tal_log_init(...);

    // 启用 SWD
    *(volatile uint32_t *)0x440100E0 = 0xFFFFFFFF;
    *(volatile uint32_t *)0x440100E4 = 0xFFFFFFFF;

    // 禁用看门狗
    *(volatile uint32_t *)0x44000600 = 0;
    *(volatile uint32_t *)0x44800000 = 0;

    // 死循环保持 SWD 可用
    while (1) {
        *(volatile uint32_t *)0x440100E0 = 0xFFFFFFFF;
        *(volatile uint32_t *)0x44000600 = 0;
    }
}
```

烧录涂鸦 QIO bin，启动后 SWD 可用，J-Link 可 halt。

### 10.9 BKFIL 烧录方案全部失败记录

尝试了多种方案让 Zephyr 跑在 flash 0x10000，全部失败：

| 方案 | 结果 | 原因 |
|---|---|---|
| 烧完整 QIO bin + 烧 Zephyr @0x10000 | ❌ 无输出 | Zephyr 的 64K erase 擦了 0x0 的 bootloader |
| 先烧 Zephyr @0x10000 + 再烧 QIO bin @0x0 | ❌ 涂鸦 app 跑了 | QIO bin 1.8MB 覆盖了 0x10000 的 Zephyr |
| 先烧 Zephyr @0x10000 + 再烧 64KB bootloader @0x0 | ❌ 无输出 | 64KB 缺少后续校验数据（partition/CRC/RF calib） |
| 合并 QIO bin + dd 写入 Zephyr | ❌ 无输出 | CRC 块化被修改破坏 |
| J-Link loadbin 到 flash | ❌ 无 flash driver | J-Link 没有 BK7236 flash 驱动 |

#### BKFIL 64K erase 行为

BKFIL 烧录时**总是先做 64K erase**，擦除 flash 第一个 64K block（0x0-0xFFFF），
不管 file_startAddr 是多少：

```
file_startAddr : 0x00010000
Start 4K Erase          ← 擦烧录地址的 4K sector
Start 64K Erase         ← 总是擦 0x0-0xFFFF（第一个 64K block）
```

这意味着**任何 BKFIL 烧录都会擦除 bootloader 区域**。
只有烧到 0x0 的文件能恢复 bootloader。

#### 正确顺序的发现

如果**反过来**（先 Zephyr 后 QIO bin），理论上可行：
```
1. 烧 Zephyr @0x10000 → 64K erase 擦 0x0-0xFFFF（无所谓）→ Zephyr 写入 0x10000
2. 烧 QIO bin @0x0    → 64K erase 擦 0x0-0xFFFF（不影响 0x10000）→ 写 0x0
```

但 QIO bin 是完整的 1.8MB（0x0-0x1C9100），烧到 0x0 时**覆盖了 0x10000 的 Zephyr**。

#### 只烧 64KB bootloader 的尝试

提取 QIO bin 的前 64KB 作为 bootloader-only：
```bash
dd if=QIO.bin of=bootloader_only.bin bs=65536 count=1
```

烧 Zephyr @0x10000 + bootloader_only @0x0 → 无输出。
原因：bootloader 启动时校验整个 flash 完整性（CRC、partition table、RF 校准等），
64KB 缺少这些后续数据导致校验失败，bootloader 不输出直接挂起。

#### 当时可行方案：嵌入 Zephyr 到涂鸦固件

> 更新：后续已经验证可以自制 bootloader 并由 BootROM 直接启动，详见 [12-custom-bootloader.md](12-custom-bootloader.md)。本节保留为当时调查阶段的失败记录和阶段性方案。

在涂鸦固件 `user_main` 里用涂鸦的 flash API 把 Zephyr 写到 flash 0x10000，
然后跳转执行。这样绕过 BKFIL 的擦除限制。

```
1. 把 Zephyr bin（9KB）转成 C 数组嵌入涂鸦固件
2. user_main 里：
   a. 启用 SWD
   b. 用 flash erase + write API 写 Zephyr 到 0x10000
   c. 跳转到 Zephyr Reset_Handler
3. 编译 + 烧涂鸦 QIO bin（含 Zephyr 数据）
4. 板子启动 → 涂鸦固件 → 写 Zephyr 到 flash → 跳转
```

### 10.10 UART 改用 UART1

UART0 被 BKFIL 下载占用。soc_reset_hook 改用 UART1 输出：

| UART | 基地址 | 时钟 bit | 引脚 | 用途 |
|---|---|---|---|---|
| UART0 | 0x44820000 | bit 2 | 下载口 | BKFIL 下载 |
| **UART1** | **0x45830000** | **bit 10** | **TX=P00, RX=P01** | **Zephyr 输出** |

```c
// soc_reset_hook 改用 UART1
#define BK_UART1_BASE       0x45830000U
#define BK_UART1_FIFO_PORT  (BK_UART1_BASE + 0x07U * 4U)  // 0x4583001C
#define BK_UART1_cken_BIT   (1U << 10)

// 开 UART1 时钟
*clk_en |= BK_UART1_cken_BIT;
// 戳 UART1 FIFO
*fifo = 'R';
```

来源：bk_idk sys_ll.h:1164 `uart1_cken` bit[10]

---

## 11. 学到的知识总结

### 11.1 ★ 最重要的教训：SWD 锁是软件寄存器，不是硬件永久锁 ★

整个调查走了最大弯路：**花了数小时排查 EFUSE/TrustZone/LCS，最后发现只是两个寄存器**。

| 陷阱 | 真相 |
|---|---|
| "Secure debug: disabled" 看起来像 EFUSE 锁 | 实际是 `DEBUG_CONFIG0` 寄存器 = 0 |
| 擦除 flash 后 SWD 不工作 | boot ROM 每次启动重置 DEBUG_CONFIG |
| LCS 推断错误 | 行为推断遗漏了"软件寄存器"这个可能 |

**根本原因**：DEBUG_CONFIG0/1 寄存器（0x440100E0/E4）= 0 → debug 禁用。
写 0xFFFFFFFF → secure debug enabled → J-Link 完全可用。

**教训**：遇到调试锁定，**先查芯片的系统寄存器**，不要一上来就猜 EFUSE/TrustZone。

### 11.2 ARM TrustZone 安全架构

### 11.2 一次性编程存储（OTP/EFUSE）

- **传统 EFUSE**：小容量（32字节），存 MAC/calibration
- **Dubhe OTP**：大容量（256字节），存密钥/LCS/哈希
- 两者是**不同的硬件控制器**

### 11.3 LCS 生命周期状态机

- **CM → DM → DD → DR** 单向递增
- DM 模式可调试，DD/DR 模式锁死
- 商业芯片防回退的核心机制

### 11.4 Secure Boot 完整流程

```
CPU 复位 → boot ROM → 读 LCS → 读 OTP 公钥哈希
→ 验证镜像签名 → 跳转 app
```

### 11.5 黑盒调试方法论

- **对比法**：涂鸦固件 vs bk_idk prebuilt，找 magic 位置差异
- **排除法**：擦除 flash / 烧原版固件，逐层排除锁定来源
- **源码对照**：bk_idk 提供完整 secure boot 源码，理解机制
- **工具组合**：BKFIL（烧录）+ J-Link（SWD）+ 源码（机制）

### 11.6 多核 SoC 架构

- T5AI 是**异构多核**：AP（UI）+ CP（WiFi/安全）
- AP 和 CP 有不同的固件和库
- 跨核访问安全资源需要 IPC

---

## 12. 对 Zephyr 移植的影响

### 10.1 已确认的修正点

| 项 | 原配置 | 正确配置 |
|---|---|---|
| CPU | Cortex-M33 | **STAR-MC1**（ARM China） |
| 频率 | 120 MHz | **480 MHz** |
| Magic 偏移 | 0x100 | **0x110**（涂鸦格式） |
| App 地址 | 0x02011000 | **0x02010000**（涂鸦格式） |

### 10.2 盲调策略

由于 SWD 不可用，Zephyr 移植只能**靠串口 log 盲调**：

1. 修正 Zephyr 链接地址到 0x02010000
2. 打包时 magic 写到 0x110
3. 在 `soc_reset_hook` 戳 UART 寄存器输出诊断字符
4. 烧录后看串口输出判断执行到了哪一步

### 10.3 CPU 时钟配置

STAR-MC1 是 480MHz，不是之前假设的 120MHz。
需要修改 Zephyr Kconfig：

```kconfig
config SYS_CLOCK_HW_CYCLES_PER_SEC
    int
    default 480000000    # 不是 120000000
```

UART 波特率计算也依赖正确的时钟配置。

---

## 13. 参考资源

### 源码

- [bk_idk secure boot 测试项目](https://github.com/lijian/project/TuyaOpen/bk_idk/tree/main/projects/security/secureboot_tfm_test)
- [Dubhe OTP 驱动源码](https://github.com/lijian/project/TuyaOpen/bk_idk/tree/main/components/tfm/tfm/platform/ext/target/beken/common/hal/accelerator/dubhe_driver)
- [TuyaOpen T5AI 平台](https://github.com/lijian/project/TuyaOpen/TuyaOpen/platform/T5AI)

### 文档

- [BK7258 固件逆向防护](https://www.cnblogs.com/vboxprotector/p/19396801.html)
- [Realtek SWD 保护机制](https://aiot.realmcu.com/zh/latest/rtos/secure/swd_protection/index.html)
- [Cionlabs BK7238 JTAG 调试](https://cionlabs.com/knowledge-base/jtag-debugging-setup/)
- [Segger J-Link 故障排除](https://kb.segger.com/J-Link_Troubleshooting)

### 工具

- **BKFIL** (bk_loader.exe)：Beken 烧录工具，支持 flash 读写擦除
- **J-Link Commander** (JLinkExe)：SWD/JTAG 调试工具
- **Ghidra**：免费开源反汇编工具（未使用，有源码时不需要）

---

## 14. 教训与反思

### 12.1 时间投入

这次调查花了大量时间在 SWD 上，最终确认不可用。
如果一开始就接受涂鸦官方声明（"不支持 J-Link"），可以省很多时间。

**但调查过程本身的学习价值远超结果** —— 理解了完整的 IoT 安全机制。

### 12.2 方法论改进

**应该更早做的**：
1. 读官方文档（涂鸦明确说不支持 J-Link）
2. 确认芯片 ID（BKFIL log 一开始就显示 BK7236）
3. 对比涂鸦固件格式（magic 0x110 差异很快就找到）

**过度投入的**：
1. 反复尝试 J-Link connect（确认失败后还试了多种 reset 策略）
2. 尝试在 AP 固件读 LCS（架构限制注定了失败）

### 12.3 适合 T5AI 的调试方式

既然 SWD 不可用，T5AI 上的调试应该用：

1. **串口 log**（主要方式）
2. **Ghidra 静态分析**（理解代码逻辑）
3. **二进制对比**（找格式差异）
4. **源码阅读**（bk_idk 提供完整源码）

## 13. 如何继续: boot ROM 跳转逻辑破解（方向 A 完整记录）

### 13.1 问题定义

Zephyr 已经烧到 flash 0x10000，但 boot ROM 不跳转。
芯片上电后 UART 无输出，soc_reset_hook 的诊断 'R' 没有发出。

### 13.2 方法: Ghidra 反汇编 bootrom.bin + t5ai_bootloader.bin

**第一步**: 确认 chip 实际用的哪个 bootloader。

```bash
# 两种 bootloader 方案
# bootrom.bin — TFM secure boot 测试用, 72KB, magic "bootrom ver1.1"
# t5ai_bootloader.bin — 涂鸦生产用, 64KB, magic "BK7236\0\x10"
```

发现 **生产固件用的是 t5ai_bootloader.bin**，bootrom.bin 只用于安全测试。两者的 header 格式完全不同（偏移 0x100 分别放 bootrom 名称和分区表）。

**第二步**: 对比能跑的 QIO/UA 固件和 Zephyr 的 header。

```
对比文件:
  switch_demo_QIO_1.0.0.bin — 完整 QIO 镜像（bootloader + app 合一）
  switch_demo_UA_1.0.0.bin — 用户 app（纯 app）
  t5ai_bootloader.bin — bootloader 二进制
  zephyr_app.bin — Zephyr 编译产物
```

工具: `python3 tools/compare_headers.py`（读取各文件前 0x200 字节逐字段对比）

**第三步**: Ghidra 分析 bootloader 的 app 校验逻辑。

```bash
# 导入 t5ai_bootloader.bin
python3.10 -m pyghidra.ghidra_launch --install-dir /path/ghidra_12.1.2_PUBLIC \
  ghidra.app.util.headless.AnalyzeHeadless /tmp/ghidra_proj bootloader_analysis \
  -import t5ai_bootloader.bin \
  -processor ARM:LE:32:v8-m \
  -loader BinaryLoader -loader-baseAddr 0x02000000
```

关键发现:
- Reset_Handler @ 0x020001C1 → 初始化硬件 → 调用 main @ 0x02004268
- Bootloader 字符串含 `PATCH_HEADER_LEN`, `diff2ya_header`, `magic_ver`, `src_crc32`
- 校验 flow: 读 app 开头 header → 检查 magic_ver → 读 src_crc32 → 读 app_start_addr → CRC 校验 → 跳转

**第四步**: 定位具体的 header 差异。

`python3 tools/compare_header_fields.py` 输出:

| 字段 | UA (能跑的) | Zephyr (不能跑的) |
|------|------------|-------------------|
| SP | 0x2809F700 | 0x28001DD8 ✗ |
| Magic (0x100) | 42 4b 37 32 33 36 00 00 | 42 4b 37 32 33 36 00 02 ✗ |
| Reset | 0x02052E99 (在代码区) | 0x020106F9 (在代码区) ✓ |

### 13.3 根因（2 个 bug）

**Bug 1: Magic 第 8 字节不为 0**

旧 `bk_image_patch.py` 只写 7 字节 `"BK7236\0"` 到偏移 0x100。原 zephyr 二进制在 0x107 处有向量表数据 `0x02`，未被覆盖。修补后 8 字节为 `42 4b 37 32 33 36 00 02`。bootloader 读 `magic_ver` 时，version = 0x02 ≠ 预期值 0x00，校验失败。

**Bug 2: SP 与 bootloader 冲突**

原 SP = 0x28001DD8（SRAM0 开头 7KB 处）。bootloader 代码运行到 0x28030000+。app 的初始 SP 设在 bootloader 的内存范围内，可能导致执行异常。正确值应接近 640KB SRAM 顶部 (0x2809FFFC)。

### 13.4 修复

```bash
python3 tools/bk_image_patch.py zephyr_app.bin zephyr_bk7258_patched.bin
```

效果:
- SP: 0x28001DD8 → 0x2809FFFC
- Magic: 424b373233360002 → 424b373233360000

### 13.5 如果还不行，下一步做什么

若修复后 bootloader 仍不跳转，说明还需要补充 YA header 的更多字段：

1. **反汇编 t5ai_bootloader 的 PATCH_HEADER 解析函数**
   - 函数在 0x02004268（从 Reset_Handler BL 过去）
   - 需要确认它读的字段顺序和偏移

2. **从 switch_demo_UA.bin 中提取完整的 YA header 结构**
   - 0x140-0x1FF 可能有 app_start_addr 和 CRC32 字段
   - 需要解析 bl2 前的完整数据结构

3. **在 Zephyr 的 soc.c Reset_Handler 加串口输出**
   - 在跳转前输出 "B" 确认 bootloader 执行到跳转点
   - 输出 Header 各字段的值辅助调试

4. **尝试纯汇编 Reset_Handler（方向 D）**
   - 绕过 bootloader 直接模拟 vector table
   - 确认硬件本身没问题

---

*文档日期：2026-06-29*
*调查耗时：约 6 小时（不含之前的 SWD 锁分析）*
*结论：boot ROM 跳转失败根因已定位（SP + magic），修复工具已实现。如仍不跳转，需要进一步解析 PATCH_HEADER 的 CRC 和 app_start_addr 字段。*
