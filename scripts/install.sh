#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BOT_DIR="$ROOT/bot"
VENV_DIR="$BOT_DIR/.venv"

echo "==> 安装 QQ 群聊机器人依赖"

# 系统依赖
if ! command -v python3 &>/dev/null; then
    echo "错误: 需要 Python 3.10+"
    exit 1
fi

PY_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "Python 版本: $PY_VERSION"

# 创建虚拟环境
if [ ! -d "$VENV_DIR" ]; then
    python3 -m venv "$VENV_DIR"
fi
source "$VENV_DIR/bin/activate"

pip install --upgrade pip
pip install -e "$BOT_DIR"

# 创建数据目录
mkdir -p "$BOT_DIR/data/backups"

# 检查配置
if [ ! -f "$BOT_DIR/config.local.yaml" ]; then
    bash "$ROOT/scripts/setup_config.sh"
fi

echo ""
echo "==> 安装完成"
echo ""
echo "下一步:"
echo "  1. 编辑 bot/config.local.yaml 配置群号、关注用户、LLM API"
echo "  2. 部署 NapCat 并扫码登录 (见 README.md)"
echo "  3. 启动机器人: ./scripts/start.sh"
