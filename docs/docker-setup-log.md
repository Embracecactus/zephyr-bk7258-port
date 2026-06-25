# Docker环境配置实战记录

## 配置过程

本文档记录在WSL2环境下为BK7258 Zephyr移植配置Docker开发环境的完整过程。

## 环境信息

- **宿主机**: WSL2 Ubuntu
- **Docker镜像**: zephyr-ci:v1.0 (20.1GB)
- **镜像仓库**: crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci
- **Zephyr工作空间**: /home/lijian/project/zephyr/mcu-zephyr-project

## 问题发现与解决

### 问题1: 工具链未找到

**现象**:
```bash
arm-zephyr-eabi-gcc: command not found
```

**诊断**:
```bash
find / -name "arm*zephyr*gcc" 2>/dev/null
# 输出: /opt/toolchains/zephyr-sdk-0.17.4/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc
```

**解决**:
工具链实际安装在 `/opt/toolchains/zephyr-sdk-0.17.4/`，需要添加到PATH。

### 问题2: west命令未找到

**现象**:
```bash
west: command not found
```

**诊断**:
```bash
find / -name "west" -type f 2>/dev/null
# 输出: /opt/python/venv/bin/west
```

**解决**:
west安装在 `/opt/python/venv/bin/`，需要添加到PATH。

### 问题3: docker-compose版本警告

**现象**:
```bash
WARN[0000] the attribute `version` is obsolete
```

**解决**:
移除docker-compose.yml中的`version: '3.8'`字段。

## 最终配置

### docker-compose.yml

```yaml
services:
  zephyr-dev:
    image: crpi-njzo90d6qanuirs8.cn-hangzhou.personal.cr.aliyuncs.com/lijian_docker/zephyr-ci:v1.0
    container_name: zephyr-bk7258
    working_dir: /workspace
    volumes:
      # 移植项目目录
      - /home/lijian/project/TuyaOpen/zephyr-bk7258-port:/workspace/bk7258-port
      # ARMINO SDK (参考)
      - /home/lijian/project/TuyaOpen/bk_idk:/workspace/bk_idk:ro
      # Zephyr工作空间 (已有)
      - /home/lijian/project/zephyr/mcu-zephyr-project:/workspace/zephyr-workspace
    environment:
      # Zephyr环境变量
      - ZEPHYR_BASE=/workspace/zephyr-workspace/zephyr
      - ZEPHYR_TOOLCHAIN_VARIANT=zephyr
      - ZEPHYR_SDK_INSTALL_DIR=/opt/toolchains/zephyr-sdk-0.17.4
      # 完整PATH，包含工具链、west和其他必需工具
      - PATH=/opt/python/venv/bin:/opt/toolchains/zephyr-sdk-0.17.4/arm-zephyr-eabi/bin:/usr/local/bin:/usr/bin:/bin
    stdin_open: true
    tty: true
    network_mode: bridge
    user: "${UID:-1000}:${GID:-1000}"
```

### 关键路径说明

| 宿主机路径 | 容器内路径 | 用途 |
|-----------|-----------|------|
| /home/lijian/project/TuyaOpen/zephyr-bk7258-port | /workspace/bk7258-port | 移植项目 |
| /home/lijian/project/TuyaOpen/bk_idk | /workspace/bk_idk | ARMINO SDK参考 |
| /home/lijian/project/zephyr/mcu-zephyr-project | /workspace/zephyr-workspace | Zephyr工作空间 |

## 使用流程

### 启动环境

```bash
cd /home/lijian/project/TuyaOpen/zephyr-bk7258-port
docker-compose up -d
docker-compose exec zephyr-dev bash
```

### 环境验证

```bash
# 验证工具链
arm-zephyr-eabi-gcc --version
# 输出: arm-zephyr-eabi-gcc (Zephyr SDK 0.17.4) 12.2.0

# 验证west
west --version
# 输出: West version: v1.5.0

# 验证Zephyr路径
echo $ZEPHYR_BASE
# 输出: /workspace/zephyr-workspace/zephyr

# 验证工作空间
cd /workspace/zephyr-workspace
west list
```

### 停止环境

```bash
docker-compose down
```

## 技术细节

### Docker镜像信息

```
基础系统: Ubuntu 24.04.3 LTS
Zephyr SDK: v0.17.4
工具链: arm-zephyr-eabi-gcc 12.2.0
包管理器: west v1.5.0
Python: venv环境
```

### 环境变量优先级

PATH中工具的优先级顺序：
1. `/opt/python/venv/bin` - west和其他Python工具
2. `/opt/toolchains/zephyr-sdk-0.17.4/arm-zephyr-eabi/bin` - ARM工具链
3. `/usr/local/bin` - 本地工具
4. `/usr/bin` - 系统工具

## 常见问题

### Q: 如何查看容器内的环境变量？
```bash
docker-compose exec zephyr-dev env | grep -E "(ZEPHYR|PATH|SDK)"
```

### Q: 如何重新构建容器？
```bash
docker-compose down
docker-compose up -d --force-recreate
```

### Q: 如何进入已运行的容器？
```bash
docker-compose exec zephyr-dev bash
# 或
docker exec -it zephyr-bk7258 bash
```

## 经验总结

1. **工具链位置**: 不同版本的Zephyr SDK可能安装在不同路径，需要通过find命令定位
2. **PATH顺序**: 工具路径的先后顺序很重要，确保正确的工具优先
3. **west安装**: west通常在Python venv环境中，不在系统PATH中
4. **用户权限**: 使用user映射避免容器内创建文件的权限问题
5. **版本兼容**: 移除过时的docker-compose version字段避免警告

## 相关文档

- [Docker工作流程](docker-workflow.md)
- [环境搭建](02-environment.md)
- [快速开始](QUICKSTART.md)

## 更新记录

- 2026-06-25: 初始版本，记录WSL2+Docker环境配置过程
