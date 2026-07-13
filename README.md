# qbot — QQ 群聊机器人

基于 **NapCat + NoneBot2** 的 QQ 群机器人，支持：

- 自动记录群消息（SQLite）
- 每日定时生成群聊日报（含策略/决策提取）
- 重点关注指定用户发言
- 日报备份到本地 Markdown
- @机器人 AI 问答（结合当日群聊上下文）

```
QQ 群 ←→ NapCat（协议端）←→ NoneBot2（机器人）←→ LLM API
                              ↓
                    SQLite + Markdown 备份
```

---

## 环境要求

| 组件 | 要求 |
|------|------|
| 系统 | Ubuntu 20.04+ / Debian 11+ |
| Python | 3.10+ |
| Docker | 运行 NapCat 需要 |
| 内存 | 建议 2GB+ |
| QQ 账号 | 小号/游戏号，已加入目标群 |

---

## 首次部署（一键）

```bash
git clone git@github.com:Wuwuww/qbot.git
cd qbot
chmod +x scripts/*.sh

# 1. 安装 Python 依赖
./scripts/install.sh

# 2. 生成本地配置文件并编辑
./scripts/setup_config.sh
nano bot/config.local.yaml

# 3. 一键部署 NapCat + 机器人 + 开机自启
./scripts/deploy.sh
```

编辑 `bot/config.local.yaml` 后，打开 NapCat WebUI 扫码登录 QQ：

```
http://<服务器IP>:6099/webui
```

WebUI 默认 Token 多为 `napcat`，可在日志中确认：

```bash
sudo docker logs napcat 2>&1 | tail -20
```

> **启动顺序**：先启动 NoneBot2，再启动 NapCat。`deploy.sh` 已按此顺序处理。

---

## 启动命令速查

### 一键部署 / 重新部署

```bash
./scripts/deploy.sh
```

### 手动启动（前台调试）

```bash
./scripts/start.sh
```

### Systemd 服务（推荐生产环境）

```bash
# 安装并启用开机自启
sudo cp deploy/qq-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable qq-bot

# 启动 / 停止 / 重启
sudo systemctl start qq-bot
sudo systemctl stop qq-bot
sudo systemctl restart qq-bot

# 查看状态
sudo systemctl status qq-bot
```

### NapCat 容器

```bash
# 启动 / 停止 / 重启
sudo docker start napcat
sudo docker stop napcat
sudo docker restart napcat

# 查看状态
sudo docker ps | grep napcat
```

### 常用组合

```bash
# 修改配置后重启全部
sudo systemctl restart qq-bot
sudo docker restart napcat

# 查看机器人实时日志
sudo journalctl -u qq-bot -f

# 查看 NapCat 实时日志
sudo docker logs -f napcat
```

---

## 配置说明

敏感配置写入 **`bot/config.local.yaml`**（已在 `.gitignore` 中，不会提交 Git）。

模板文件：`bot/config.example.yaml`

```yaml
onebot:
  access_token: "your_secure_token_here"   # 与 NapCat WS 连接 Token 一致

bot:
  superusers:                              # 可手动触发 /总结 的 QQ 号
    - 123456789
  nickname:                                 # 群里 @ 机器人时使用的昵称
    - "小助手"

groups:
  target_groups:                           # 监听的群号
    - 987654321
  watch_users:                             # 重点关注的发言人 QQ 号
    - 111111111

schedule:
  summary_hour: 23                         # 每日自动总结：时
  summary_minute: 30                       # 每日自动总结：分

llm:
  api_base: "https://api.openai.com/v1"
  api_key: "sk-your-api-key"
  model: "gpt-4o-mini"
```

修改配置后执行：

```bash
sudo systemctl restart qq-bot
sudo docker restart napcat
```

---

## 用法

### 1. @ 机器人问答

在群里 @ 机器人昵称并提问（昵称见 `config.local.yaml` 中 `bot.nickname`）：

```
@小助手 今天群里讨论的 BTC 策略是什么？
@小助手 帮我总结一下 ETH 的观点
```

机器人会结合**当日群聊记录**调用 LLM 回答。

---

### 2. 手动触发日报

仅 **超级用户**（`bot.superusers` 中配置的 QQ 号）可用：

| 命令 | 说明 |
|------|------|
| `/总结` | 总结今天的群聊 |
| `/总结 昨天` | 总结昨天 |
| `/总结 2026-07-09` | 总结指定日期 |

机器人会在群里发送日报，并备份到服务器。

---

### 3. 自动日报

每天在 `schedule.summary_hour:summary_minute`（默认 **23:30**）自动：

1. 读取当天群消息
2. 调用 LLM 生成结构化日报
3. 发送到目标群
4. 备份到 `bot/data/backups/`

日报通常包含：

- 今日概览（消息数、活跃成员、主要话题）
- 重要讨论摘要
- 策略与决策（交易观点、操作计划等）
- 关注用户发言摘要
- 待跟进事项

---

### 4. 消息记录

所有目标群的文本消息自动写入：

```
bot/data/messages.db
```

查看最近记录：

```bash
sqlite3 bot/data/messages.db \
  "SELECT nickname, content, created_at FROM messages ORDER BY id DESC LIMIT 10;"
```

---

### 5. 服务器手动生成日报（不发群）

```bash
cd bot && source .venv/bin/activate
python3 - <<'PY'
import asyncio
from datetime import date, datetime
from qq_bot.config import TARGET_GROUPS, BACKUP_DIR, WATCH_USERS
from qq_bot.llm import DAILY_SUMMARY_SYSTEM, chat_completion
from qq_bot.storage import get_all_messages_by_date, get_messages_by_date, count_messages_by_date

def fmt(msgs, title):
    if not msgs: return f"## {title}\n（无消息）\n"
    return "## " + title + "\n" + "\n".join(
        f"[{m.created_at:%H:%M}] {m.nickname}: {m.content}" for m in msgs
    )

async def run():
    gid, d = TARGET_GROUPS[0], date.today()
    all_m = get_all_messages_by_date(gid, d)
    watch = get_messages_by_date(gid, d, WATCH_USERS) if WATCH_USERS else []
    prompt = "\n".join([f"群号:{gid}", f"日期:{d}", fmt(all_m, "全部聊天记录"), fmt(watch, "关注用户")])
    summary = await chat_completion(DAILY_SUMMARY_SYSTEM, prompt, max_tokens=8192)
    p = BACKUP_DIR / f"{d.isoformat()}_group_{gid}.md"
    p.write_text(f"# 群聊日报\n\n{summary}", encoding="utf-8")
    print(f"已保存: {p}\n\n{summary}")

asyncio.run(run())
PY
```

---

## 目录结构

```
qbot/
├── bot/
│   ├── bot.py                 # 入口
│   ├── config.example.yaml    # 配置模板（可提交 Git）
│   ├── config.local.yaml      # 本地私密配置（勿提交）
│   ├── data/
│   │   ├── messages.db        # 消息数据库
│   │   └── backups/           # 日报 Markdown 备份
│   └── src/qq_bot/
│       ├── plugins/
│       │   ├── message_logger/    # 消息记录
│       │   ├── daily_summary/     # 每日总结
│       │   └── qa_handler/        # @ 问答
│       ├── settings.py            # 配置加载
│       ├── storage.py
│       └── llm.py
├── napcat/                    # NapCat 配置与 QQ 登录数据
├── scripts/
│   ├── install.sh             # 安装 Python 依赖
│   ├── setup_config.sh        # 生成本地配置
│   ├── deploy.sh              # 一键部署
│   └── start.sh               # 前台启动
├── deploy/
│   └── qq-bot.service         # systemd 服务文件
└── docker-compose.yml
```

---

## 常见问题

### NapCat 连不上 NoneBot2

- 确认 NoneBot2 在 8080 端口监听：`ss -tlnp | grep 8080`
- 确认 `config.local.yaml` 中 `onebot.access_token` 与 NapCat WS 配置一致
- Docker 环境下 WS 地址使用 `172.17.0.1:8080`，不要用 `127.0.0.1`
- 先启动 bot，再启动 NapCat

### @ 机器人没反应

- WebUI 中 QQ 是否在线（需扫码登录，不是只输入 WebUI Token）
- 游戏号是否在目标群里
- `@` 的昵称是否与 `bot.nickname` 一致
- 查看日志：`sudo journalctl -u qq-bot -f`

### 日报生成失败

- 检查 `llm.api_key` 是否有效
- 确认当天有消息记录
- 查看日志中的 LLM 报错

### QQ 掉线 / 需要重新登录

```bash
# 浏览器打开 WebUI 重新扫码
http://<服务器IP>:6099/webui
sudo docker restart napcat
```

---

## 安全建议

- **不要**将 `bot/config.local.yaml` 提交到 Git
- NapCat WebUI（6099 端口）建议防火墙限制 IP 访问
- 修改 NapCat 默认 WebUI 密码
- `onebot.access_token` 使用随机强密码
- 建议使用小号/游戏号，不要用主号

---

## LLM 配置参考

| 提供商 | api_base | model 示例 |
|--------|----------|------------|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| 腾讯 MaaS | `https://tokenhub-intl.tencentmaas.com/v1` | `deepseek-v4-flash-202605` |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |

所有 LLM 接口需兼容 **OpenAI Chat Completions API** 格式。
