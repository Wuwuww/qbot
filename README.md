# QQ 群聊机器人

基于 **NapCat + NoneBot2** 的 QQ 群聊机器人，支持：

- 自动记录群消息到本地 SQLite 数据库
- 每日定时生成群聊日报（含策略/决策提取）
- 重点关注指定用户的发言摘要
- 日报自动备份到服务器 `bot/data/backups/`
- @机器人 进行 AI 问答（结合当日群聊上下文）

## 架构

```
QQ 客户端 ←→ NapCat (协议端) ←→ NoneBot2 (机器人框架) ←→ LLM API
                                      ↓
                              SQLite + Markdown 备份
```

## 环境要求

| 组件 | 要求 |
|------|------|
| 系统 | Ubuntu 20.04+ / Debian 11+ |
| Python | 3.10+ |
| 内存 | 建议 2GB+ |
| QQ 账号 | 建议使用小号，已加目标群 |

## 快速部署

### 1. 安装机器人

```bash
cd /home/ubuntu/qq_bot
chmod +x scripts/*.sh
./scripts/install.sh
```

### 2. 创建并编辑配置

```bash
./scripts/setup_config.sh
nano bot/config.local.yaml
```

`config.local.yaml` 为本地私密配置（不会提交到 Git），示例：

```yaml
onebot:
  access_token: "your_secure_token_here"

bot:
  superusers:
    - 123456789
  nickname:
    - "小助手"

groups:
  target_groups:
    - 987654321
  watch_users: []

schedule:
  summary_hour: 23
  summary_minute: 30

llm:
  api_base: "https://tokenhub-intl.tencentmaas.com/v1"
  api_key: "sk-your-api-key"
  model: "deepseek-v4-flash-202605"
```

模板文件见 `bot/config.example.yaml`。

### 3. 部署 NapCat（协议端）

**方式 A：Docker（推荐）**

```bash
# 安装 Docker 并启动 NapCat
ONEBOT_TOKEN=your_secure_token_here ./scripts/install_napcat.sh
```

**方式 B：手动 Docker**

```bash
docker run -d \
  --name napcat --restart always \
  -p 6099:6099 \
  -e NAPCAT_UID=$(id -u) -e NAPCAT_GID=$(id -g) \
  -e WS_ENABLE=true \
  -e 'WS_URLS=["ws://172.17.0.1:8080/onebot/v11/ws"]' \
  -e WS_TOKEN=your_secure_token_here \
  -v $(pwd)/napcat/config:/app/napcat/config \
  -v $(pwd)/napcat/qq_data:/app/.config/QQ \
  mlikiowa/napcat-docker:latest
```

**登录 QQ：**

1. 浏览器打开 `http://服务器IP:6099/webui`
2. 查看 Token：`docker logs napcat`（默认 `napcat`）
3. 扫码登录 QQ 小号
4. 确认 WS 客户端已启用，URL 为 `ws://127.0.0.1:8080/onebot/v11/ws`

> Token 必须与 `bot/.env.prod` 中的 `ONEBOT_V11_ACCESS_TOKEN` 一致。

### 4. 启动机器人

**手动启动：**

```bash
./scripts/start.sh
```

**Systemd 开机自启：**

```bash
sudo cp deploy/qq-bot.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now qq-bot
sudo systemctl status qq-bot
```

> 启动顺序：先启动 NoneBot2，再启动/重启 NapCat。

## 功能说明

### 消息自动记录

机器人加入群后，所有文本消息自动存入 `bot/data/messages.db`。

### 每日总结

- **自动**：每天 `SUMMARY_HOUR:SUMMARY_MINUTE` 定时生成并发送到群
- **手动**：超级用户发送 `/总结` 或 `/总结 昨天` 或 `/总结 2026-07-08`

日报内容包括：
- 今日概览（消息数、活跃成员、主要话题）
- 重要讨论摘要
- 策略与决策（交易观点、操作计划等）
- 关注用户发言摘要
- 待跟进事项

备份文件保存在：

```
bot/data/backups/2026-07-08_group_987654321.md
```

### @问答

在群里 @机器人 并提问，机器人会结合当日群聊上下文进行回答。

示例：
```
@小助手 今天群里讨论的 BTC 策略是什么？
```

## 目录结构

```
qq_bot/
├── bot/                    # NoneBot2 机器人
│   ├── bot.py              # 入口
│   ├── .env.prod           # 配置文件
│   ├── data/
│   │   ├── messages.db     # 消息数据库
│   │   └── backups/        # 日报备份
│   └── src/qq_bot/
│       ├── plugins/
│       │   ├── message_logger/   # 消息记录
│       │   ├── daily_summary/    # 每日总结
│       │   └── qa_handler/       # @问答
│       ├── storage.py
│       └── llm.py
├── napcat/                 # NapCat 配置与 QQ 数据
├── scripts/                # 安装/启动脚本
├── deploy/                 # systemd 服务
└── docker-compose.yml
```

## 常见问题

**Q: NapCat 连接不上 NoneBot2？**
- 确认 NoneBot2 先启动且监听 8080 端口
- 确认 Token 两边一致
- Docker 环境下 WS URL 使用 `172.17.0.1` 而非 `127.0.0.1`

**Q: 机器人收不到群消息？**
- 确认 QQ 号已加入目标群
- 检查 `TARGET_GROUPS` 配置是否正确
- 查看日志：`journalctl -u qq-bot -f`

**Q: 日报生成失败？**
- 检查 `LLM_API_KEY` 是否有效
- 确认当天有消息记录

**Q: QQ 账号风控？**
- 建议使用注册较久的小号
- 避免频繁发消息
- 首次登录建议在 WebUI 手机扫码

## 安全建议

- 不要将 `bot/config.local.yaml` 提交到 Git
- NapCat WebUI (6099) 不要暴露到公网，或使用防火墙限制 IP
- 修改 NapCat 默认 WebUI 密码
- `ONEBOT_V11_ACCESS_TOKEN` 使用强密码

## LLM 推荐

| 提供商 | API Base | 模型 | 特点 |
|--------|----------|------|------|
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` | 便宜，中文好 |
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` | 质量稳定 |
| 通义千问 | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | 国内访问快 |
