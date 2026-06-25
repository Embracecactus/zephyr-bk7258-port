# 上游贡献

## 目标

将BK7258移植提交到Zephyr官方仓库，使其成为正式支持的SoC。

## Zephyr贡献流程

### 1. 准备工作

#### 遵循开发规范

```bash
# 代码格式化
./scripts/format-code.sh

# 检查编码风格
./scripts/check-compliance.py
```

#### 许可证检查

确保所有文件包含正确的许可证头部：

```c
/*
 * Copyright (c) 2026 Your Name
 * SPDX-License-Identifier: Apache-2.0
 */
```

### 2. 代码组织

#### 目录结构

遵循Zephyr标准：

```
zephyr/
├── soc/beken/bk7258/        # SoC支持
├── boards/beken/tuya_t5_e1_ipex/ # 开发板支持
├── drivers/
│   ├── serial/uart_beken_bk7258.c
│   ├── gpio/gpio_beken_bk7258.c
│   └── ...
├── dts/bindings/                 # 设备树绑定
│   └── serial/
│       └── beken,bk7258-uart.yaml
└── include/dt-bindings/          # 设备树常量
```

#### Kconfig组织

```
archs/arm/Kconfig              → 添加BK7258架构
soc/beken/Kconfig              → 添加SoC选择
drivers/serial/Kconfig         → 添加UART驱动
# boards/ 不需要手动修改，使用自动发现
```

### 3. 文档要求

#### SoC文档

创建 `soc/beken/bk7258/doc/bk7258.rst`:

```rst
.. _bk7258:

BK7258
######

BK7258 is a highly integrated Wi-Fi 6 + BLE 5.4 IoT SoC
from Beken Corporation.

Overview
********

* ARM Cortex-M33 @ 120MHz
* 256KB SRAM + optional PSRAM
* 4MB Flash
* Wi-Fi 6 (802.11b/g/n/ax)
* BLE 5.4

Programming and Debugging
***************************

Hardware
********

Supported Features
******************

The BK7258 SoC has the following features:

* Cortex-M33 core with DSP extension
* Three cores: CM33 + CM33 + RISC-V
* Multiple UART, SPI, I2C interfaces
* DMA controller
* ... (更多功能)

.. note::

   This port is currently in experimental state.

References
**********

* `BK7258 Datasheet <https://www.bekencorp.com/>`__
* `ARMINO SDK <https://github.com/bekencorp/bk_idk>`__
```

#### 开发板文档

创建 `boards/beken/tuya_t5_e1_ipex/doc/index.rst`:

```rst
.. _tuya_t5_e1_ipex:

Tuya T5-E1-IPEX
###############

Overview
********

... (开发板描述)

Hardware
********

Supported Features
******************

- UART
- GPIO
- I2C
- SPI
- (更多功能)

Pinout
******

.. figure:: t5_e1_ipex.png
   :align: center
   :alt: T5-E1-IPEX Pinout

   T5-E1-IPEX Pinout

Programming and Debugging
***************************

... (烧录和调试说明)

References
**********

* `T5-E1-IPEX Datasheet <https://developer.tuya.com/>`__
```

### 4. 设备树绑定

#### UART绑定示例

`dts/bindings/serial/beken,bk7258-uart.yaml`:

```yaml
# Copyright (c) 2026 BK7258 Zephyr Port Contributors
# SPDX-License-Identifier: Apache-2.0

description: BK7258 UART

compatible: "beken,bk7258-uart"

include: uart-controller.yaml

properties:
    reg:
      required: true

    interrupts:
      required: true

    clocks:
      required: true

    current-speed:
      type: int
      description: Initial baud rate
```

### 5. 提交规范

#### Commit Message格式

```
<type>: <subject>

<body>

<footer>
```

**类型(type)**:
- `feat`: 新功能
- `fix`: 修复bug
- `docs`: 文档更新
- `style`: 代码格式
- `refactor`: 重构
- `test`: 测试相关
- `chore`: 构建/工具相关

**示例**:

```
soc: arm: add BK7258 SoC support

Add initial support for Beken BK7258 SoC:
- ARM Cortex-M33 core @ 120MHz
- 256KB SRAM + PSRAM support
- Basic peripherals: UART, GPIO, I2C, SPI
- Multi-core (CM33 + CM33 + RISC-V) architecture

Signed-off-by: Your Name <your.email@example.com>
```

### 6. 分支策略

#### 主分支

```
main
 └── soc/bk7258         # SoC支持
      └── boards/t5_e1  # 开发板支持
           └── drivers   # 外设驱动
                └── wifi # WiFi驱动
```

#### 开发流程

```bash
# 1. 创建功能分支
git checkout -b soc/bk7258

# 2. 开发和提交
git add soc/beken/bk7258/
git add boards/beken/tuya_t5_e1_ipex/
git commit -s -m "soc: arm: add BK7258 SoC support"

# 3. 推送到fork
git push origin soc/bk7258
```

### 7. Pull Request

#### PR模板

```markdown
## Summary
Add BK7258 SoC and T5-E1-IPEX board support to Zephyr.

## Changes
- [x] SoC support (ARM Cortex-M33)
- [x] Board support (T5-E1-IPEX)
- [x] UART driver
- [x] GPIO driver
- [ ] I2C driver (follow-up PR)
- [ ] SPI driver (follow-up PR)

## Testing
Tested on T5-E1-IPEX EVB:
- Hello World sample
- Blinky sample
- UART echo sample
- GPIO test

## Documentation
- Added SoC documentation
- Added board documentation
- Updated MAINTAINERS.md

## Checklist
- [x] License headers correct
- [x] Code formatted
- [x] No new compiler warnings
- [x] Tests pass
```

### 8. Review过程

#### 预期反馈

常见审查意见：
- **代码风格**: 需要遵循Zephyr编码规范
- **设备树**: 绑定文件需要更完善
- **文档**: 需要更详细的说明
- **测试**: 需要更多测试用例
- **Kconfig**: 配置选项需要优化

#### 迭代修改

```bash
# 根据反馈修改
git commit -s -m "soc: arm: fix Kconfig for BK7258"

# 推送更新
git push origin soc/bk7258
```

### 9. 维护者联系

#### 找到正确的维护者

查看 `zephyr/MAINTAINERS.md`：

```
SOC ARCH (ARM)
  M: Your Name <your.email@example.com>
  S: Supported

SERIAL DRIVERS
  M: Maintainer Name <email@example.com>
```

#### 标记PR

在PR中标记相关维护者：
```
@zephyr/kernel-maintainers
@zephyr/soc-maintainers
```

### 10. 合并后工作

#### 更新发布说明

关注即将发布的版本，确保BK7258包含在发布说明中。

#### 后续维护

- 修复用户报告的bug
- 添加新功能
- 更新文档
- 回答社区问题

## 分阶段提交策略

### 第一阶段：基础SoC支持

**PR1**: SoC核心支持
- SoC目录结构
- 链接脚本
- 基础启动代码
- 中断支持

**PR2**: 开发板支持
- 开发板定义
- 设备树
- 默认配置

**PR3**: UART驱动
- UART驱动实现
- 设备树支持
- 基础测试

### 第二阶段：基础外设

**PR4**: GPIO驱动
**PR5**: I2C驱动
**PR6**: SPI驱动
**PR7**: 定时器驱动

### 第三阶段：高级功能

**PR8**: DMA驱动
**PR9**: 看门狗驱动
**PR10**: PWM驱动

### 第四阶段：网络支持

**PR11**: Wi-Fi支持
**PR12**: BLE支持

## 质量检查清单

提交前确保：

### 代码质量

- [ ] 所有文件有正确的许可证头部
- [ ] 代码通过 `./scripts/format-code.sh`
- [ ] 无编译警告
- [ ] 无静态分析警告

### 功能完整性

- [ ] SoC能正常启动
- [ ] 至少一个示例程序能运行
- [ ] 基础外设工作正常
- [ ] 中断系统正常

### 文档完整性

- [ ] SoC文档完整
- [ ] 开发板文档完整
- [ ] 设备树绑定完整
- [ ] Kconfig文档完整

### 测试完整性

- [ ] 有基础测试用例
- [ ] 测试在硬件上通过
- [ ] CI测试通过

## 时间预估

| 阶段 | 预计时间 | 说明 |
|------|---------|------|
| 代码完善 | 1-2周 | 代码质量、文档完善 |
| 提交准备 | 3-5天 | 分支整理、PR撰写 |
| 审查反馈 | 2-4周 | 根据反馈修改 |
| 合并等待 | 1-2周 | 等待维护者审查 |

**总计**: 约2-3个月

## 成功标志

移植成功合并的标准：

1. ✅ 所有PR被合并
2. ✅ SoC出现在官方文档中
3. ✅ 开发板在 `west boards` 中显示
4. ✅ CI持续集成通过
5. ✅ 有用户成功使用

## 社区参与

### 问题跟踪

- 使用GitHub Issues跟踪bug
- 及时响应用户问题
- 标记和分类issues

### 贡献者培养

- 帮助新贡献者
- 审查其他PR
- 分享移植经验

## 参考资源

- [Zephyr贡献指南](https://docs.zephyrproject.org/latest/contribute/index.html)
- [Zephyr PR模板](https://github.com/zephyrproject-rtos/zephyr/blob/main/.github/PULL_REQUEST_TEMPLATE.md)
- [Zephyr编码规范](https://docs.zephyrproject.org/latest/contribute/coding_style.html)

## 持续维护

合并后工作：

- [ ] 监控相关issues
- [ ] 修复发现的bug
- [ ] 添加新特性
- [ ] 更新文档
- [ ] 参与社区讨论

---

**祝移植成功！🎉**
