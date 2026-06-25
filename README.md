# BK7258 Zephyr RTOS 移植项目

将博通集成 BK7258 芯片移植到 Zephyr RTOS，并贡献到官方仓库。

## 项目信息

| 项目 | 详情 |
|------|------|
| 芯片 | BK7258 |
| 厂商 | 博通集成电路（上海）股份有限公司 |
| 架构 | ARM Cortex-M33 (三核) |
| 无线 | Wi-Fi 6 + BLE 5.4 |
| 参考SDK | [ARMINO](https://github.com/bekencorp/bk_idk) |
| 参考平台 | 涂鸦 T5-E1-IPEX |

## 文档索引

| 文档 | 描述 |
|------|------|
| [01-overview.md](docs/01-overview.md) | 项目概述和范围 |
| [02-environment.md](docs/02-environment.md) | 开发环境搭建 |
| [docker-workflow.md](docs/docker-workflow.md) | **Docker开发工作流程** ⭐ |
| [03-sdk-analysis.md](docs/03-sdk-analysis.md) | ARMINO SDK分析 |
| [04-soc-port.md](docs/04-soc-port.md) | SoC级移植 |
| [09-next-steps-soc.md](docs/09-next-steps-soc.md) | **SoC移植后续步骤** ⭐ 新增 |
| [05-board-port.md](docs/05-board-port.md) | 开发板移植 |
| [06-peripheral-drivers.md](docs/06-peripheral-drivers.md) | 外设驱动开发 |
| [07-testing.md](docs/07-testing.md) | 测试验证 |
| [08-upstreaming.md](docs/08-upstreaming.md) | 上游贡献指南 |

## 移植进度

### 第一阶段：基础移植 🔄 (进行中)
- [x] SoC目录结构创建
- [x] Kconfig配置
- [x] CMakeLists.txt
- [x] soc.h头文件
- [x] 链接脚本
- [x] soc.c初始化代码
- [x] startup.c启动代码
- [ ] irq.c中断处理
- [ ] clock.c时钟配置
- [ ] 内存布局完善
- [ ] 中断系统配置

### 第二阶段：开发板支持 📋
- [ ] 开发板定义
- [ ] 设备树
- [ ] 默认配置

### 第三阶段：基础外设驱动 📋
- [ ] UART驱动
- [ ] GPIO驱动
- [ ] 定时器驱动
- [ ] 看门狗驱动

### 第四阶段：通信外设 📋
- [ ] I2C驱动
- [ ] SPI驱动
- [ ] DMA驱动

### 第五阶段：网络外设 📋
- [ ] Wi-Fi驱动
- [ ] BLE驱动

### 第六阶段：测试验证 📋
- [ ] 单元测试
- [ ] 集成测试
- [ ] 稳定性测试

### 第七阶段：上游贡献 📋
- [ ] 代码整理
- [ ] 文档完善
- [ ] PR提交
- [ ] 审查反馈

## 快速开始

### 环境准备

```bash
# 安装Zephyr SDK
wget https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v0.16.7.1/zephyr-sdk-0.16.7.1_linux-x86_64.tar.xz
tar xvf zephyr-sdk-0.16.7.1_linux-x86_64.tar.xz
./zephyr-sdk-0.16.7.1/setup.sh -t arm-zephyr-eabi

# 克隆Zephyr
cd ~/workspace
git clone https://github.com/zephyrproject-rtos/zephyr.git
cd zephyr
pip3 install --user -r scripts/requirements.txt
```

### 参考资源

- [Zephyr文档](https://docs.zephyrproject.org/)
- [Zephyr移植指南](https://docs.zephyrproject.org/latest/hardware/porting/index.html)
- [ARMINO SDK](https://github.com/bekencorp/bk_idk)
- [涂鸦开发者](https://developer.tuya.com/)

## 贡献

欢迎贡献！请查看 [上游贡献指南](docs/08-upstreaming.md) 了解如何参与。

## 许可证

本项目采用 Apache License 2.0 许可证。

## 致谢

- Zephyr项目社区
- 博通集成（芯片原厂）
- 涂鸦（T5平台支持）
