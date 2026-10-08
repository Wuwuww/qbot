#!/usr/bin/env bash
# NapCat + NoneBot2 一键部署
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG="$ROOT/bot/config.local.yaml"

if [ ! -f "$CONFIG" ]; then
    bash "$ROOT/scripts/setup_config.sh"
fi

TOKEN=$(python3 - "$CONFIG" <<'PY'
import sys, yaml
from pathlib import Path
data = yaml.safe_load(Path(sys.argv[1]).read_text())
print(data.get("onebot", {}).get("access_token", ""))
PY
)

if [ -z "$TOKEN" ] || [ "$TOKEN" = "your_secure_token_here" ]; then
    TOKEN=$(openssl rand -hex 16)
    python3 - "$CONFIG" "$TOKEN" <<'PY'
import sys, yaml
from pathlib import Path
path = Path(sys.argv[1])
token = sys.argv[2]
data = yaml.safe_load(path.read_text())
data.setdefault("onebot", {})["access_token"] = token
path.write_text(yaml.dump(data, allow_unicode=True, default_flow_style=False))
PY
fi

echo "==> [1/4] 安装机器人依赖"
if [ ! -d "$ROOT/bot/.venv" ]; then
    bash "$ROOT/scripts/install.sh"
fi

echo "==> [2/4] 启动 NapCat"
mkdir -p "$ROOT/napcat/config" "$ROOT/napcat/qq_data"

if sudo docker ps -a --format '{{.Names}}' | grep -q '^napcat$'; then
    sudo docker rm -f napcat 2>/dev/null || true
fi

sudo docker run -d \
    --name napcat \
    --restart always \
    -p 6099:6099 \
    -e NAPCAT_UID=$(id -u) \
    -e NAPCAT_GID=$(id -g) \
    -e WS_ENABLE=true \
    -e "WS_URLS=[\"ws://172.17.0.1:8080/onebot/v11/ws\"]" \
    -e "WS_TOKEN=${TOKEN}" \
    -v "$ROOT/napcat/config:/app/napcat/config" \
    -v "$ROOT/napcat/qq_data:/app/.config/QQ" \
    --add-host=host.docker.internal:host-gateway \
    mlikiowa/napcat-docker:latest

# 等待 NapCat 生成配置文件后写入 WS 客户端
sleep 5
python3 - "$ROOT" "$TOKEN" <<'PY'
import json, sys
from pathlib import Path
root, token = sys.argv[1], sys.argv[2]
for path in Path(f"{root}/napcat/config").glob("onebot11_*.json"):
    if path.name.endswith("_template.json"):
        continue
    data = json.loads(path.read_text())
    data.setdefault("network", {})["websocketClients"] = [{
        "name": "NoneBot2",
        "enable": True,
        "url": "ws://172.17.0.1:8080/onebot/v11/ws",
        "messagePostFormat": "array",
        "reportSelfMessage": False,
        "token": token,
        "heartInterval": 30000,
        "reconnectInterval": 30000,
    }]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    print(f"configured {path.name}")
PY
sudo docker restart napcat >/dev/null

echo "==> [3/4] 配置 systemd 服务"
sed -e "s|@BOT_ROOT@|$ROOT|g" -e "s|@RUN_USER@|$(id -un)|g" \
    "$ROOT/deploy/qq-bot.service" | sudo tee /etc/systemd/system/qq-bot.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable qq-bot
sudo systemctl restart qq-bot

echo "==> [4/4] 检查状态"
sleep 3
sudo systemctl status qq-bot --no-pager -l | head -15
echo ""
sudo docker ps --filter name=napcat --format 'NapCat: {{.Status}}'
echo ""
PUBLIC_IP=$(curl -s --max-time 3 ifconfig.me 2>/dev/null || hostname -I | awk '{print $1}')
echo "============================================"
echo "  部署完成！请按以下步骤操作："
echo "============================================"
echo ""
echo "1. 编辑配置（填入群号、QQ号、LLM API Key）:"
echo "   nano $ROOT/bot/config.local.yaml"
echo ""
echo "2. 浏览器打开 NapCat WebUI 扫码登录游戏号:"
echo "   http://${PUBLIC_IP}:6099/webui"
echo "   查看 WebUI 密码: sudo docker logs napcat 2>&1 | tail -20"
echo ""
echo "3. 用游戏号加入目标 QQ 群"
echo ""
echo "4. 重启服务使配置生效:"
echo "   sudo systemctl restart qq-bot"
echo "   sudo docker restart napcat"
echo ""
echo "5. 测试:"
echo "   群里 @机器人 提问"
echo "   超级用户发送 /总结"
echo "============================================"
