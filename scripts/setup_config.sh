#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG="$ROOT/bot/config.local.yaml"
EXAMPLE="$ROOT/bot/config.example.yaml"

if [ -f "$CONFIG" ]; then
    echo "config.local.yaml 已存在，跳过"
    exit 0
fi

cp "$EXAMPLE" "$CONFIG"
TOKEN=$(openssl rand -hex 16)
python3 - "$CONFIG" "$TOKEN" <<'PY'
import sys
from pathlib import Path
import yaml

path = Path(sys.argv[1])
token = sys.argv[2]
data = yaml.safe_load(path.read_text())
data.setdefault("onebot", {})["access_token"] = token
path.write_text(yaml.dump(data, allow_unicode=True, default_flow_style=False))
PY

echo "已创建 $CONFIG"
echo "请编辑该文件，填入群号、QQ 号、LLM API Key 等信息"
