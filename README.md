# qbot

QQ group intel agent. NapCat and NoneBot2 record chat; a tool-calling loop answers questions from the database; daily reports are built with map-reduce summarization instead of stuffing the whole day into one prompt.

群聊情报 Agent：消息落库、按工具查库回答、分层生成日报。不扫码也能用 fixture 跑通 Agent 轨迹。

```
QQ 群 ←→ NapCat ←→ NoneBot2 ←→ Agent loop ←→ OpenAI-compatible LLM
                         │            │
                         │            ├─ search_messages
                         │            ├─ filter_by_user
                         │            ├─ keyword_stats
                         │            ├─ get_daily_report
                         │            └─ web_search
                         ↓
                   SQLite + Markdown 备份
```

## Tools

| Tool | 作用 |
|------|------|
| `search_messages` | 按日期和关键词检索消息 |
| `filter_by_user` | 按 QQ 号或昵称筛选发言 |
| `keyword_stats` | 活跃度与关键词计数 |
| `get_daily_report` | 读取已备份的日报 |
| `web_search` | DuckDuckGo 摘要，只用于核对术语 |

群号由服务端注入，模型不能改查其他群。

## Offline demo

不需要 QQ，也不需要 API key：

```bash
cd bot
pip install pytest pyyaml httpx
PYTHONPATH=src python -m qq_bot.demo
PYTHONPATH=src pytest -q
```

示例日报结构见 [examples/sample_daily_report.md](examples/sample_daily_report.md)。

## Design choices

- 问答是 ReAct / tool-calling，不再把当天 50 条消息直接塞进 prompt。
- 日报按片段 map，再 reduce 成一份报告，避免长上下文被截断。
- LLM 客户端记录 `latency_ms` 和 token usage。
- 评测不依赖在线模型：测试注入一个会发工具调用的 completer，断言真实 SQLite 查询结果。

## Deploy

| 组件 | 要求 |
|------|------|
| 系统 | Ubuntu 20.04+ / Debian 11+ |
| Python | 3.10+ |
| Docker | NapCat，以及可选的 bot 容器 |
| QQ | 小号，已加入目标群 |

```bash
git clone git@github.com:Wuwuww/qbot.git
cd qbot
chmod +x scripts/*.sh
./scripts/install.sh
./scripts/setup_config.sh
nano bot/config.local.yaml
./scripts/deploy.sh
```

NapCat WebUI：`http://<服务器IP>:6099/webui`。`deploy.sh` 会把 systemd 单元里的 `@BOT_ROOT@` 和 `@RUN_USER@` 换成当前仓库路径和用户。

容器化 bot 与 NapCat：

```bash
docker compose up -d --build
```

NapCat 的 WebSocket 指向 compose 网络里的 `ws://bot:8080/onebot/v11/ws`。如果 bot 跑在宿主机、只用 `deploy.sh`，脚本仍把 NapCat 指到 `ws://172.17.0.1:8080/onebot/v11/ws`。

### 配置

复制 `bot/config.example.yaml` 为 `bot/config.local.yaml`（已 gitignore）。

```yaml
onebot:
  access_token: "your_secure_token_here"
bot:
  superusers: [123456789]
  nickname: ["小助手"]
groups:
  target_groups: [987654321]
  watch_users: [111111111]
schedule:
  summary_hour: 23
  summary_minute: 30
llm:
  api_base: "https://api.openai.com/v1"
  api_key: "sk-your-api-key"
  model: "gpt-4o-mini"
```

改完后：

```bash
sudo systemctl restart qq-bot
sudo docker restart napcat
```

### 用法

群里 @ 昵称提问。Agent 会先调用工具再回答。

超级用户：

| 命令 | 说明 |
|------|------|
| `/总结` | 总结今天 |
| `/总结 昨天` | 总结昨天 |
| `/总结 2026-10-07` | 指定日期 |

默认每天 23:30 生成日报，发到群里，并写入 `bot/data/backups/`。

只在服务器上生成、不发群：

```bash
cd bot && source .venv/bin/activate
python3 - <<'PY'
import asyncio
from datetime import date
from qq_bot.config import TARGET_GROUPS, BACKUP_DIR
from qq_bot.summarize import hierarchical_summary

async def run():
    gid, day = TARGET_GROUPS[0], date.today()
    summary = await hierarchical_summary(gid, day)
    path = BACKUP_DIR / f"{day.isoformat()}_group_{gid}.md"
    path.write_text(summary, encoding="utf-8")
    print(path)

asyncio.run(run())
PY
```

### LLM

接口需要兼容 OpenAI Chat Completions，并且模型要支持 tools。

| 提供商 | api_base | model 示例 |
|--------|----------|------------|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 腾讯 MaaS | `https://tokenhub-intl.tencentmaas.com/v1` | `deepseek-v4-flash-202605` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |

## Layout

```
qbot/
├── bot/src/qq_bot/
│   ├── agent.py          # tool-calling loop
│   ├── tools.py
│   ├── summarize.py      # map-reduce daily report
│   ├── demo.py           # offline fixture runner
│   └── plugins/
├── bot/tests/
├── examples/sample_daily_report.md
├── deploy/qq-bot.service # @BOT_ROOT@ template
└── docker-compose.yml    # napcat + bot
```

## Troubleshooting

NapCat 连不上：确认 bot 在 8080 监听，token 一致，Docker 里不要用 `127.0.0.1`。先起 bot 再起 NapCat。

@ 没反应：QQ 是否在线、是否在目标群、昵称是否与 `bot.nickname` 一致。`sudo journalctl -u qq-bot -f`。

日报失败：看 `llm.api_key`，以及当天是否有消息。

不要提交 `bot/config.local.yaml`。6099 端口建议限制来源 IP。用小号，不用主号。
