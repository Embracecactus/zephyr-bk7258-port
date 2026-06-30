# BK7258 Zephyr RTOS 移植指南

## 项目概述

本文档记录将博通集成 BK7258 芯片移植到 Zephyr RTOS 的完整过程，目标是将此移植贡献到 Zephyr 官方仓库。

## 芯片信息

| 项目 | 详情 |
|------|------|
| 芯片型号 | BK7258 |
| 厂商 | 博通集成电路（上海）股份有限公司 |
| 架构 | ARM Cortex-M33 (三核: CM33 + CM33 + RISC-V) |
| 无线 | Wi-Fi 6 (802.11b/g/n/ax) + BLE 5.4 |
| 应用 | IP摄像头、HMI、智能门铃等IoT设备 |

## SDK来源

- **官方SDK**: ARMINO Framework (博通集成)
- **GitHub**: https://github.com/bekencorp/bk_idk
- **当前RTOS**: FreeRTOS 10.x
- **工具链**: ARM GCC 10.3

## 移植范围

### 第一阶段：基础移植
- [ ] SoC架构支持
- [ ] 启动代码
- [ ] 内存布局（SRAM/PSRAM）
- [ ] 基础时钟配置

### 第二阶段：外设驱动
- [ ] UART（串口输出）
- [ ] GPIO
- [ ] 中断控制器（NVIC）
- [ ] 定时器（SysTick）
- [ ] I2C
- [ ] SPI
- [ ] DMA

### 第三阶段：高级功能
- [ ] Wi-Fi驱动
- [ ] BLE驱动
- [ ] Flash支持
- [ ] 电源管理

## Zephyr目录结构

移植将遵循Zephyr的标准结构：

```
zephyr/
├── arch/arm/core/              # ARM核心支持
├── soc/arm/                    # SoC支持
│   └── beken_bk7258/          # 新增
│       ├── Kconfig
│       ├── CMakeLists.txt
│       └── soc.c
├── boards/arm/                 # 开发板支持
│   └── bk7258_evb/            # 新增
│       ├── board.c
│       ├── Kconfig
│       └── dts/
└── drivers/                    # 外设驱动
    └── ...
```

## 参考资源

- [Zephyr移植指南](https://docs.zephyrproject.org/latest/hardware/porting/index.html)
- [ARM Cortex-M Zephyr支持](https://docs.zephyrproject.org/latest/arch/index.html)
- 类似芯片移植（Nordic nRF53、STM32等）

## 文档索引

1. [概述](01-overview.md) - 本文档
2. [环境搭建](02-environment.md) - 开发环境配置
3. [SDK分析](03-sdk-analysis.md) - ARMINO SDK结构分析
4. [SoC移植](04-soc-port.md) - 芯片级移植
5. [开发板移植](05-board-port.md) - 开发板配置
6. [外设驱动](06-peripheral-drivers.md) - 驱动开发
7. [测试验证](07-testing.md) - 测试方案
8. [上游贡献](08-upstreaming.md) - 提交流程
9. [下一步 SoC 工作](09-next-steps-soc.md) - 后续移植任务
10. [T5AI 安全调试记录](10-t5ai-secure-debug-log.md) - SWD/BootROM/烧录排查
11. [BootROM 逆向分析](11-bootrom-analysis.md) - BootROM 与 Tuya bootloader 分析
12. [自制 Bootloader 实战](12-custom-bootloader.md) - 替换 Tuya bootloader 的最小验证
