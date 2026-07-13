"""每日总结插件：定时生成群聊日报并备份到服务器。"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path

from nonebot import get_driver, on_command
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.params import CommandArg
from nonebot.permission import SUPERUSER

from qq_bot.config import (
    BACKUP_DIR,
    SUMMARY_HOUR,
    SUMMARY_MINUTE,
    TARGET_GROUPS,
    WATCH_USERS,
)
from qq_bot.llm import DAILY_SUMMARY_SYSTEM, LLMError, chat_completion
from qq_bot.storage import (
    count_messages_by_date,
    get_all_messages_by_date,
    get_messages_by_date,
)


def _format_messages_for_llm(messages, title: str) -> str:
    if not messages:
        return f"## {title}\n（无消息）\n"
    lines = [f"## {title}\n"]
    for msg in messages:
        time_str = msg.created_at.strftime("%H:%M")
        lines.append(f"[{time_str}] {msg.nickname}({msg.user_id}): {msg.content}")
    return "\n".join(lines)


async def generate_daily_summary(group_id: int, target_date: date) -> str:
    all_messages = get_all_messages_by_date(group_id, target_date)
    watch_messages = (
        get_messages_by_date(group_id, target_date, WATCH_USERS)
        if WATCH_USERS
        else []
    )

    total_count = count_messages_by_date(group_id, target_date)
    if total_count == 0:
        return f"📅 {target_date.isoformat()} 群 {group_id} 今日无消息记录。"

    user_prompt_parts = [
        f"群号: {group_id}",
        f"日期: {target_date.isoformat()}",
        f"总消息数: {total_count}",
        f"关注用户 QQ: {WATCH_USERS if WATCH_USERS else '未配置'}",
        "",
        _format_messages_for_llm(all_messages, "全部聊天记录"),
    ]
    if WATCH_USERS and watch_messages:
        user_prompt_parts.append(
            _format_messages_for_llm(watch_messages, "关注用户发言（重点分析）")
        )

    summary = await chat_completion(
        DAILY_SUMMARY_SYSTEM,
        "\n".join(user_prompt_parts),
        max_tokens=8192,
    )
    return summary


def _save_backup(group_id: int, target_date: date, content: str) -> Path:
    filename = f"{target_date.isoformat()}_group_{group_id}.md"
    filepath = BACKUP_DIR / filename
    header = (
        f"# 群聊日报\n\n"
        f"- 群号: {group_id}\n"
        f"- 日期: {target_date.isoformat()}\n"
        f"- 生成时间: {datetime.now().isoformat()}\n\n"
        f"---\n\n"
    )
    filepath.write_text(header + content, encoding="utf-8")
    return filepath


async def run_daily_summary(bot: Bot, target_date: date | None = None):
    target = target_date or date.today()
    groups = TARGET_GROUPS or []

    if not groups:
        return

    for group_id in groups:
        try:
            summary = await generate_daily_summary(group_id, target)
            _save_backup(group_id, target, summary)

            # 发送到群里（分段发送，避免超长）
            report_header = f"📋 【{target.isoformat()} 群聊日报】\n\n"
            full_text = report_header + summary
            max_len = 4000
            if len(full_text) <= max_len:
                await bot.send_group_msg(group_id=group_id, message=full_text)
            else:
                chunks = [summary[i : i + max_len] for i in range(0, len(summary), max_len)]
                await bot.send_group_msg(
                    group_id=group_id,
                    message=report_header + chunks[0],
                )
                for chunk in chunks[1:]:
                    await bot.send_group_msg(group_id=group_id, message=chunk)
        except LLMError as e:
            await bot.send_group_msg(
                group_id=group_id,
                message=f"⚠️ 日报生成失败: {e}",
            )
        except Exception as e:
            await bot.send_group_msg(
                group_id=group_id,
                message=f"⚠️ 日报生成异常: {type(e).__name__}: {e}",
            )


# 注册定时任务
driver = get_driver()
_scheduler = None


@driver.on_startup
async def setup_scheduler():
    global _scheduler
    from apscheduler.schedulers.asyncio import AsyncIOScheduler

    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _scheduled_summary,
        "cron",
        hour=SUMMARY_HOUR,
        minute=SUMMARY_MINUTE,
        id="daily_summary",
    )
    _scheduler.start()


@driver.on_shutdown
async def shutdown_scheduler():
    global _scheduler
    if _scheduler:
        _scheduler.shutdown()


async def _scheduled_summary():
    from nonebot import get_bot

    try:
        bot = get_bot()
        await run_daily_summary(bot)
    except ValueError:
        pass  # bot 未连接


# 手动触发命令（超级用户）
summary_cmd = on_command("总结", aliases={"日报", "daily"}, permission=SUPERUSER)


@summary_cmd.handle()
async def handle_manual_summary(
    bot: Bot, event: GroupMessageEvent, args: Message = CommandArg()
):
    arg_text = args.extract_plain_text().strip()
    if arg_text == "昨天":
        target = date.today() - timedelta(days=1)
    elif arg_text:
        try:
            target = date.fromisoformat(arg_text)
        except ValueError:
            await summary_cmd.finish("用法: /总结 [YYYY-MM-DD|昨天]")
            return
    else:
        target = date.today()

    group_id = event.group_id
    await summary_cmd.send(f"正在生成 {target.isoformat()} 的日报，请稍候...")
    try:
        summary = await generate_daily_summary(group_id, target)
        _save_backup(group_id, target, summary)
        report = f"📋 【{target.isoformat()} 群聊日报】\n\n{summary}"
        max_len = 4000
        if len(report) <= max_len:
            await bot.send_group_msg(group_id=group_id, message=report)
        else:
            chunks = [summary[i : i + max_len] for i in range(0, len(summary), max_len)]
            await bot.send_group_msg(
                group_id=group_id,
                message=f"📋 【{target.isoformat()} 群聊日报】\n\n{chunks[0]}",
            )
            for chunk in chunks[1:]:
                await bot.send_group_msg(group_id=group_id, message=chunk)
    except LLMError as e:
        await summary_cmd.finish(f"⚠️ 日报生成失败: {e}")
        return
    await summary_cmd.finish("✅ 日报已生成并备份至服务器。")
