# 快速启动

## 一键启动开发环境

```bash
# 进入项目目录
cd /home/lijian/project/TuyaOpen/zephyr-bk7258-port

# 启动Docker容器
docker-compose up -d

# 进入容器
docker-compose exec zephyr-dev bash
```

## 在容器内验证

```bash
# 验证Zephyr环境
echo $ZEPHYR_BASE
# 输出: /workspace/zephyr-workspace/zephyr

# 验证west
cd /workspace/zephyr-workspace
west --version

# 测试编译
cd zephyr/samples/hello_world
west build -b nucleo_f103rb
```

## 工作目录

```
/workspace/
├── bk7258-port/           # 移植项目（文档）
├── bk_idk/                # ARMINO SDK（参考）
└── zephyr-workspace/      # Zephyr工作空间
    ├── zephyr/            # 主仓库（在此修改）
    └── modules/           # 外部模块
```

## 开始移植

1. 阅读 `docs/03-sdk-analysis.md` 了解SDK
2. 按照 `docs/04-soc-port.md` 开始SoC移植

## 停止环境

```bash
docker-compose down
```

## 问题排查

### 容器无法启动
```bash
# 检查镜像是否存在
docker images | grep zephyr-ci

# 检查容器状态
docker ps -a
```

### 权限问题
```bash
# 修复工作空间权限
sudo chown -R $USER:$USER /home/lijian/project/zephyr/mcu-zephyr-project
```

### 环境变量未设置
```bash
# 检查环境变量
docker-compose exec zephyr-dev env | grep ZEPHYR
```

详细说明请查看 [Docker工作流程](docs/docker-workflow.md)
