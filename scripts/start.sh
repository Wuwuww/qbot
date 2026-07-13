#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BOT_DIR="$ROOT/bot"
VENV_DIR="$BOT_DIR/.venv"

if [ ! -d "$VENV_DIR" ]; then
    echo "请先运行 ./scripts/install.sh"
    exit 1
fi

source "$VENV_DIR/bin/activate"
cd "$BOT_DIR"
export ENVIRONMENT=prod

echo "启动 NoneBot2 机器人 (端口 8080)..."
exec python bot.py
