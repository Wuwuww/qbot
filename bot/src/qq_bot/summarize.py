"""Hierarchical daily summary: chunk -> map -> reduce."""

from __future__ import annotations

from datetime import date
from typing import Awaitable, Callable

from qq_bot.config import WATCH_USERS
from qq_bot.llm import DAILY_SUMMARY_SYSTEM, MAP_SUMMARY_SYSTEM, chat_completion
from qq_bot.storage import get_all_messages_by_date, get_messages_by_date

CompleteText = Callable[[str, str], Awaitable[str]]


def chunk_messages(messages: list, size: int) -> list[list]:
    if size < 1:
        raise ValueError("chunk size must be positive")
    return [messages[index : index + size] for index in range(0, len(messages), size)]


def format_messages(messages, title: str) -> str:
    if not messages:
        return f"## {title}\n（无消息）\n"
    lines = [f"## {title}"]
    for msg in messages:
        stamp = msg.created_at.strftime("%H:%M")
        lines.append(f"[{stamp}] {msg.nickname}({msg.user_id}): {msg.content}")
    return "\n".join(lines)


async def hierarchical_summary(
    group_id: int,
    target_date: date,
    *,
    complete: CompleteText | None = None,
    chunk_size: int = 40,
    watch_users: list[int] | None = None,
) -> str:
    messages = get_all_messages_by_date(group_id, target_date)
    if not messages:
        return f"{target_date.isoformat()} 群 {group_id} 无消息记录。"

    writer = complete or chat_completion
    watched = watch_users if watch_users is not None else WATCH_USERS
    watch_ids = set(watched or [])
    chunks = chunk_messages(messages, chunk_size)

    partials: list[str] = []
    for index, chunk in enumerate(chunks, start=1):
        watched_chunk = [msg for msg in chunk if msg.user_id in watch_ids] if watch_ids else []
        prompt = "\n".join(
            [
                f"群号: {group_id}",
                f"日期: {target_date.isoformat()}",
                f"片段: {index}/{len(chunks)}",
                format_messages(chunk, "片段消息"),
                format_messages(watched_chunk, "片段内关注用户"),
            ]
        )
        if len(chunks) == 1:
            partials.append(await writer(DAILY_SUMMARY_SYSTEM, prompt))
        else:
            partials.append(await writer(MAP_SUMMARY_SYSTEM, prompt))

    if len(partials) == 1:
        return partials[0]

    reduce_prompt = "\n\n".join(
        [
            f"群号: {group_id}",
            f"日期: {target_date.isoformat()}",
            f"总消息数: {len(messages)}",
            f"关注用户: {sorted(watch_ids) if watch_ids else '未配置'}",
            "以下是按时间顺序切分后的分段摘要，请合并成一份日报，去掉重复：",
            *[f"### 片段 {index}\n{text}" for index, text in enumerate(partials, start=1)],
        ]
    )
    return await writer(DAILY_SUMMARY_SYSTEM, reduce_prompt)


def get_watch_messages(group_id: int, target_date: date):
    if not WATCH_USERS:
        return []
    return get_messages_by_date(group_id, target_date, WATCH_USERS)
