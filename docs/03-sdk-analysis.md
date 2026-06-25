# ARMINO SDK 分析

## SDK结构概览

ARMINO SDK是博通集成开发的AIoT框架，以下是关键目录：

```
bk_idk/
├── components/           # 通用组件
├── middleware/
│   ├── arch/            # 架构相关代码
│   ├── boards/          # 开发板配置
│   ├── driver/          # 外设驱动
│   └── soc/             # SoC特定代码
│       └── bk7258/      # BK7258相关
├── projects/            # 示例项目
├── include/            # 公共头文件
└── tools/              # 构建工具
```

## BK7258关键文件

### 1. SoC配置

**文件**: `middleware/soc/bk7258/`

| 文件 | 用途 |
|------|------|
| `bk7258.defconfig` | 芯片默认配置 |
| `bk7258_bsp.ld` | 链接脚本 |
| `interrupts.c/h` | 中断向量表 |
| `mpu_cfg.c` | MPU配置 |
| `toolchain-bk7258.cmake` | 工具链配置 |

**关键配置信息**（从defconfig提取）：
```makefile
CONFIG_SOC_ARCH="cm33"           # ARM Cortex-M33
CONFIG_SOC_BK7258=y
CONFIG_CPU_CNT=3                 # 三核系统
CONFIG_FREERTOS=y                # 当前运行FreeRTOS
CONFIG_WIFI6=y                   # Wi-Fi 6
CONFIG_BLE=y                     # BLE 5.x
CONFIG_PSRAM=y                   # PSRAM支持
```

### 2. 寄存器定义

**文件**: `include/soc/bk7258/`

提供寄存器访问宏和芯片外设定义：
- `soc.h` - 寄存器读写宏
- `reg_base.h` - 寄存器基地址
- `*_cap.h` - 各外设能力定义

**关键内存映射**：
```c
#define SOC_PSRAM_DATA_ADDR_SEC     (0x60000000)
#define SOC_PSRAM_DATA_ADDR_NONSEC  (0x70000000)
```

### 3. 启动流程

BK7258启动需要理解的多核启动流程：

```
BL1 (Bootloader) → BL2 → App
                     ↓
                   CPU0 (主核)
                   CPU1 (从核)
                   CPU2 (从核, RISC-V)
```

### 4. 外设驱动

**目录**: `middleware/driver/bk7258/`

包含主要外设驱动：
- UART驱动
- GPIO驱动
- SPI/I2C驱动
- DMA驱动
- Wi-Fi/BLE驱动

## 内存布局

### SRAM布局

从链接脚本 `bk7258_bsp.ld` 分析：

```
区域        起始地址      大小
ITCM        0x00000000   64KB
DTCM        0x20000000   ~16KB
SRAM        0x22000000   256KB
PSRAM       0x60000000   可选
```

### 多核内存分配

```makefile
CONFIG_SYS_CPU1_OFFSET=0x21c0000  # CPU1内存偏移
```

## 时钟配置

```makefile
CONFIG_XTAL_FREQ_26M=y           # 外部晶振26MHz
CONFIG_DCO_FREQ=120000000         # DCO 120MHz
CONFIG_CPU_DEFAULT_FREQ_60M=y    # CPU默认60MHz
```

## 与涂鸦T5 SDK的对比

涂鸦T5-E1-IPEX使用BK7258，基于相同的ARMINO SDK。关键差异：

| 项目 | ARMINO | 涂鸦T5 |
|------|--------|--------|
| 芯片 | BK7258 | BK7258 |
| RTOS | FreeRTOS | FreeRTOS |
| 云服务 | 无 | 涂鸦云 |
| 开发工具 | GCC工具链 | 定制IDE |

## 移植要点

从SDK分析，Zephyr移植需要关注：

1. **启动代码**: 复制BL1之后的启动流程
2. **中断向量**: 将FreeRTOS的中断处理转为Zephyr格式
3. **内存管理**: 重新映射Zephyr的内存区域
4. **时钟初始化**: 使用Zephyr的时钟驱动框架
5. **外设HAL**: 将SDK驱动适配为Zephyr设备树模型

## 下一步

完成SDK分析后，进入 [SoC移植](04-soc-port.md) 开始实际移植工作。
