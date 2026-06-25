# Docker开发工作流程

## 环境概览

你已有以下资源：

```
宿主机路径                          用途
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
/home/lijian/project/zephyr/       Zephyr工作空间
  └── mcu-zephyr-project/           包含zephyr/和modules/
/home/lijian/project/TuyaOpen/      项目根目录
  └── bk_idk/                       ARMINO SDK
  └── zephyr-bk7258-port/           移植项目
```

## 容器内路径映射

```
宿主机                                    容器内
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
/home/lijian/project/TuyaOpen/
  zephyr-bk7258-port              →  /workspace/bk7258-port
  bk_idk                          →  /workspace/bk_idk
/home/lijian/project/zephyr/
  mcu-zephyr-project              →  /workspace/zephyr-workspace
```

## 启动开发环境

### 方式1: 使用docker-compose（推荐）

```bash
cd /home/lijian/project/TuyaOpen/zephyr-bk7258-port
docker-compose up -d
docker-compose exec zephyr-dev bash
```

### 方式2: 使用docker命令

```bash
docker run -it --rm \
    -v /home/lijian/project/TuyaOpen/zephyr-bk7258-port:/workspace/bk7258-port \
    -v /home/lijian/project/TuyaOpen/bk_idk:/workspace/bk_idk:ro \
    -v /home/lijian/project/zephyr/mcu-zephyr-project:/workspace/zephyr-workspace \
    -e ZEPHYR_BASE=/workspace/zephyr-workspace/zephyr \
    crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0 \
    bash
```

## 容器内工作流程

### 1. 验证环境

```bash
# 在容器内执行
cd /workspace

# 验证Zephyr环境
echo $ZEPHYR_BASE
# 应该输出: /workspace/zephyr-workspace/zephyr

# 验证west
cd /workspace/zephyr-workspace
west --version
west list

# 验证工具链
arm-zephyr-eabi-gcc --version
```

### 2. 移植工作流程

```bash
# 在移植项目目录下工作
cd /workspace/bk7258-port

# 查看移植文档
ls docs/
cat docs/04-soc-port.md

# 参考ARMINO SDK
ls /workspace/bk_idk/middleware/soc/bk7258/
```

### 3. 修改Zephyr源码

```bash
# 在Zephyr工作空间中添加BK7258支持
cd /workspace/zephyr-workspace

# 创建SoC目录
mkdir -p zephyr/soc/arm/arm/beken_bk7258

# 创建开发板目录
mkdir -p boards/arm/tuya_t5_e1_ipex

# 编辑文件
vim zephyr/soc/arm/arm/beken_bk7258/Kconfig
```

### 4. 编译测试

```bash
# 进入Zephyr工作空间
cd /workspace/zephyr-workspace

# 编译hello_world示例（测试环境）
cd zephyr/samples/hello_world
west build -b nucleo_f103rb

# 编译BK7258项目（移植完成后）
west build -b tuya_t5_e1_ipex samples/hello_world
```

## 文件编辑

### 方式1: 容器内编辑（简单文件）

```bash
# 在容器内使用vim/nano
vim /workspace/zephyr-workspace/zephyr/soc/arm/arm/beken_bk7258/Kconfig
```

### 方式2: 宿主机编辑（推荐）

在WSL2或Windows中使用VSCode等编辑器：
- 路径: `/home/lijian/project/zephyr/mcu-zephyr-project/`
- 容器会实时看到修改

## 常用命令

### 容器管理

```bash
# 查看运行中的容器
docker ps

# 停止容器
docker-compose down

# 重启容器
docker-compose restart

# 查看日志
docker-compose logs -f
```

### 文件同步

```bash
# 从容器复制文件到宿主机
docker cp zephyr-bk7258:/workspace/zephyr-workspace/zephyr/soc/arm/arm/beken_bk7258/Kconfig \
          /home/lijian/project/backup/

# 从宿主机复制文件到容器
docker cp /home/lijian/project/test.c \
          zephyr-bk7258:/workspace/bk7258-port/
```

## 调试技巧

### 编译错误

```bash
# 清理构建
west build -b tuya_t5_e1_ipex -p always

# 查看详细日志
west build -b tuya_t5_e1_ipex --verbose
```

### 环境问题

```bash
# 检查环境变量
env | grep ZEPHYR

# 检查west配置
cat /workspace/zephyr-workspace/.west/config

# 重新初始化west（如果需要）
cd /workspace/zephyr-workspace
west init -l zephyr
```

## 权限问题

如果遇到文件权限问题，在宿主机执行：

```bash
# 修复Zephyr工作空间权限
sudo chown -R $USER:$USER /home/lijian/project/zephyr/mcu-zephyr-project
```

或更新docker-compose.yml添加用户映射（已配置）。

## 持久化工作

容器停止后：
- 代码修改保留在宿主机
- 构建产物保留在容器内（可重新挂载）
- 建议重要提交到Git

## 下一步

1. 启动Docker环境验证
2. 阅读 [SDK分析](03-sdk-analysis.md)
3. 开始 [SoC移植](04-soc-port.md)
