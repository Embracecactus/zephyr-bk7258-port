# 环境搭建

## 开发环境选项

### 选项1: Docker开发环境（推荐）

使用预配置的Docker镜像，无需手动配置环境。

#### 镜像信息

```
镜像: crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0
大小: 20.1GB
包含:
  - Zephyr SDK v0.17.4
  - ARM工具链 (arm-zephyr-eabi-gcc)
  - 构建工具 (cmake, ninja, west)
  - 基础系统: Ubuntu 24.04.3 LTS
```

#### 使用方法

```bash
# 启动Docker容器
docker run -it --rm \
    -v /home/lijian/project/TuyaOpen:/workspace \
    -v /path/to/bk_idk:/workspace/bk_idk \
    crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0

# 或者使用docker-compose（推荐）
```

#### 验证环境

```bash
# 进入容器后验证
export PATH="/opt/toolchains/zephyr-sdk-0.17.4/arm-zephyr-eabi/bin:$PATH"
export ZEPHYR_SDK_INSTALL_DIR="/opt/toolchains/zephyr-sdk-0.17.4"

arm-zephyr-eabi-gcc --version
west --version
cmake --version
ninja --version
```

**注意**: 使用docker-compose会自动设置这些环境变量。

#### 挂载目录说明

```
宿主机                          → 容器内
/home/lijian/project/TuyaOpen  → /workspace
/home/lijian/project/bk_idk    → /workspace/bk_idk
```

### 选项2: 本地安装

如果需要本地环境（非Docker），按以下步骤配置。

### 1. Zephyr开发环境

```bash
# 安装Zephyr SDK
cd ~
wget https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v0.16.7.1/zephyr-sdk-0.16.7.1_linux-x86_64.tar.xz
tar xvf zephyr-sdk-0.16.7.1_linux-x86_64.tar.xz
./zephyr-sdk-0.16.7.1/setup.sh -t arm-zephyr-eabi -h -c

# 克隆Zephyr仓库
cd ~/workspace
git clone https://github.com/zephyrproject-rtos/zephyr.git
cd zephyr
git checkout v3.7.0  # 使用稳定版本

# 安装Python依赖
pip3 install --user -r scripts/requirements.txt
```

### 2. ARM工具链

Zephyr SDK已包含ARM GCC工具链，版本：`arm-zephyr-eabi`

### 3. 调试工具

```bash
# J-Link（用于BK7258的调试）
sudo apt install openocd

# BK7258烧录工具（涂鸦提供的工具）
# TODO: 添加具体的烧录工具配置
```

### 4. 额外依赖

```bash
sudo apt install -y \
    git cmake ninja-build gperf \
    ccache dfu-util device-tree-compiler \
    xz-utils file make gcc-multilib \
    libsdl2-dev libmagic-dev
```

## 目录结构

### Docker环境目录

在Docker容器中的工作目录：

```
/workspace/                    # 容器内工作目录
├── bk_idk/                   # ARMINO SDK（挂载）
├── zephyr-bk7258-port/       # 移植文档（挂载）
└── zephyr/                   # Zephyr仓库（容器内或克隆）

# 如果容器内没有Zephyr，需要先克隆：
cd /workspace
git clone https://github.com/zephyrproject-rtos/zephyr.git
cd zephyr
git checkout v3.7.0
```

### 本地环境目录

```
~/workspace/
├── zephyr/              # Zephyr主仓库
├── bk_idk/             # ARMINO SDK（参考）
└── zephyr-bk7258/      # 移植工作目录
    ├── modules/         # Zephyr模块
    └── docs/           # 本文档
```

## 环境变量

在 `~/.bashrc` 或 `~/.zshrc` 中添加：

```bash
# Zephyr环境
export ZEPHYR_BASE=~/workspace/zephyr
export ZEPHYR_TOOLCHAIN_VARIANT=zephyr
export ZEPHYR_SDK_INSTALL_DIR=/path/to/zephyr-sdk

# 工作目录
export WORKSPACE=~/workspace

# 路径
export PATH=$ZEPHYR_SDK_INSTALL_DIR/arm-zephyr-eabi/bin:$PATH
```

## 验证安装

### Docker环境验证

```bash
# 进入容器
docker run -it --rm \
    -v /home/lijian/project/TuyaOpen:/workspace \
    crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0

# 在容器内验证
west --version
arm-zephyr-eabi-gcc --version

# 编译测试（使用现有板子）
cd /workspace/zephyr/samples/hello_world
west build -b nucleo_f103rb
```

### 本地环境验证

```bash
# 验证Zephyr环境
source $ZEPHYR_BASE/zephyr-env.sh
west --version

# 验证工具链
arm-zephyr-eabi-gcc --version

# 编译测试（使用现有板子）
cd $ZEPHYR_BASE/samples/hello_world
west build -b nucleo_f103rb
```

## 交叉编译配置

BK7258使用ARM Cortex-M33，需要确保工具链支持：

```bash
# 检查支持的架构
arm-zephyr-eabi-gcc --help=target | grep cortex-m33
```

## Docker配置文件

### docker-compose.yml

创建 `docker-compose.yml` 简化Docker使用：

```yaml
version: '3.8'

services:
  zephyr-dev:
    image: crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0
    container_name: zephyr-bk7258
    working_dir: /workspace
    volumes:
      # 项目目录
      - /home/lijian/project/TuyaOpen:/workspace
      # BK7258 SDK
      - /home/lijian/project/bk_idk:/workspace/bk_idk
      # Zephyr（如果容器内没有）
      - /home/lijian/project/zephyr:/workspace/zephyr
    environment:
      - ZEPHYR_BASE=/workspace/zephyr
      - ZEPHYR_TOOLCHAIN_VARIANT=zephyr
    # 保持容器运行
    stdin_open: true
    tty: true
```

### 使用docker-compose

```bash
# 启动容器
docker-compose up -d

# 进入容器
docker-compose exec zephyr-dev bash

# 停止容器
docker-compose down
```

## 常用Docker命令

```bash
# 直接运行容器
docker run -it --rm \
    -v /home/lijian/project/TuyaOpen:/workspace \
    crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0 \
    bash

# 后台运行
docker run -d \
    --name zephyr-bk7258 \
    -v /home/lijian/project/TuyaOpen:/workspace \
    crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0 \
    tail -f /dev/null

# 进入运行中的容器
docker exec -it zephyr-bk7258 bash

# 查看容器日志
docker logs -f zephyr-bk7258
```

## WSL2注意事项

由于你使用WSL2，需要注意：

### Docker Desktop配置

确保Docker Desktop正确配置：
- 启用WSL 2集成
- 挂载Windows盘符（如果需要访问Windows文件）

### 路径映射

```
Windows路径       WSL2路径          Docker挂载
C:\project        /mnt/c/project    /mnt/c/project
\\wsl$\Ubuntu\...  /home/...        /home/...
```

推荐使用WSL2路径（性能更好）。

### 性能优化

```bash
# 在WSL2中设置.dockerenv
echo "export DOCKER_HOST=tcp://localhost:2375" >> ~/.bashrc
```

## 下一步

环境搭建完成后，进入 [SDK分析](03-sdk-analysis.md) 了解ARMINO SDK的结构。
