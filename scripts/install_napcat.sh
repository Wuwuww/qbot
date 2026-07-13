#!/usr/bin/env bash
# NapCat Docker 安装与启动脚本
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG="$ROOT/bot/config.local.yaml"
TOKEN="${ONEBOT_TOKEN:-}"

if [ -z "$TOKEN" ] && [ -f "$CONFIG" ]; then
    TOKEN=$(python3 - "$CONFIG" <<'PY'
import sys, yaml
from pathlib import Path
data = yaml.safe_load(Path(sys.argv[1]).read_text())
print(data.get("onebot", {}).get("access_token", ""))
PY
)
fi
TOKEN="${TOKEN:-your_secure_token_here}"

if ! command -v docker &>/dev/null; then
    echo "Docker 未安装，正在安装..."
    sudo apt-get update
    sudo apt-get install -y docker.io docker-compose-v2
    sudo usermod -aG docker "$USER"
    echo "Docker 已安装，请重新登录后再次运行此脚本"
    exit 0
fi

mkdir -p "$ROOT/napcat/config" "$ROOT/napcat/qq_data"

echo "启动 NapCat 容器..."
docker run -d \
    --name napcat \
    --restart always \
    -p 6099:6099 \
    -e NAPCAT_UID=$(id -u) \
    -e NAPCAT_GID=$(id -g) \
    -e WS_ENABLE=true \
    -e "WS_URLS=[\"ws://172.17.0.1:8080/onebot/v11/ws\"]" \
    -e "WS_TOKEN=$TOKEN" \
    -v "$ROOT/napcat/config:/app/napcat/config" \
    -v "$ROOT/napcat/qq_data:/app/.config/QQ" \
    --add-host=host.docker.internal:host-gateway \
    mlikiowa/napcat-docker:latest

echo ""
echo "NapCat 已启动"
echo "  WebUI: http://$(hostname -I | awk '{print $1}'):6099/webui"
echo "  查看 Token: docker logs napcat"
echo ""
echo "请在 WebUI 中扫码登录 QQ，并确认 WS 客户端配置正确"
