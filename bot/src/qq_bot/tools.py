"""Tools the group-intel agent can call. group_id is injected, not model-chosen."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import httpx

from qq_bot.config import BACKUP_DIR
from qq_bot.storage import (
    activity_by_user,
    filter_messages,
    get_messages_by_date,
    search_messages,
)

logger = logging.getLogger("qq_bot.tools")

TOOL_SPECS: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_messages",
            "description": "按关键词检索某个日期的群消息。",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "关键词，子串匹配"},
                    "target_date": {"type": "string", "description": "YYYY-MM-DD，默认今天"},
                    "limit": {"type": "integer", "description": "最多返回条数，默认 20"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "filter_by_user",
            "description": "按 QQ 号或昵称筛选某个日期的发言。",
            "parameters": {
                "type": "object",
                "properties": {
                    "target_date": {"type": "string"},
                    "user_id": {"type": "integer"},
                    "nickname": {"type": "string"},
                    "limit": {"type": "integer"},
                },
                "required": ["target_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "keyword_stats",
            "description": "统计某个日期的活跃度和关键词出现次数。",
            "parameters": {
                "type": "object",
                "properties": {
                    "target_date": {"type": "string"},
                    "keywords": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "要计数的关键词；为空则只返回活跃度",
                    },
                },
                "required": ["target_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_daily_report",
            "description": "读取已经生成并备份的群聊日报 Markdown。",
            "parameters": {
                "type": "object",
                "properties": {"target_date": {"type": "string"}},
                "required": ["target_date"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": "查询公开网页摘要，用于核对群里提到的术语。不要用它编造群内观点。",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string"}},
                "required": ["query"],
            },
        },
    },
]


@dataclass
class ToolContext:
    group_id: int
    backup_dir: Path = BACKUP_DIR


def _parse_date(raw: str | None) -> date:
    if not raw:
        return date.today()
    return date.fromisoformat(raw)


def _format_messages(messages) -> str:
    if not messages:
        return "（没有匹配的消息）"
    lines = []
    for msg in messages:
        stamp = msg.created_at.strftime("%H:%M")
        lines.append(f"[{stamp}] {msg.nickname}({msg.user_id}): {msg.content}")
    return "\n".join(lines)


async def web_search(query: str) -> str:
    params = {"q": query, "format": "json", "no_html": "1", "skip_disambig": "1"}
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get("https://api.duckduckgo.com/", params=params)
            resp.raise_for_status()
            data = resp.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.info("web_search_failed query=%s error=%s", query, exc)
        return f"网页搜索失败: {exc}"

    abstract = (data.get("AbstractText") or "").strip()
    heading = (data.get("Heading") or "").strip()
    related = []
    for item in (data.get("RelatedTopics") or [])[:5]:
        if isinstance(item, dict) and item.get("Text"):
            related.append(item["Text"])
    parts = [f"query: {query}"]
    if heading:
        parts.append(f"heading: {heading}")
    if abstract:
        parts.append(abstract)
    if related:
        parts.append("related:\n- " + "\n- ".join(related))
    if len(parts) == 1:
        return f"query: {query}\n（公开摘要为空）"
    return "\n".join(parts)


async def execute_tool(name: str, arguments: dict, ctx: ToolContext) -> str:
    try:
        if name == "search_messages":
            found = search_messages(
                ctx.group_id,
                str(arguments.get("query") or ""),
                target_date=_parse_date(arguments.get("target_date")),
                limit=int(arguments.get("limit") or 20),
            )
            return _format_messages(found)
        if name == "filter_by_user":
            found = filter_messages(
                ctx.group_id,
                target_date=_parse_date(arguments.get("target_date")),
                user_id=arguments.get("user_id"),
                nickname=arguments.get("nickname"),
                limit=int(arguments.get("limit") or 30),
            )
            return _format_messages(found)
        if name == "keyword_stats":
            target = _parse_date(arguments.get("target_date"))
            keywords = arguments.get("keywords") or []
            if not isinstance(keywords, list):
                keywords = [str(keywords)]
            messages = get_messages_by_date(ctx.group_id, target)
            counts = {
                word: sum(1 for msg in messages if str(word) in msg.content)
                for word in keywords
            }
            activity = activity_by_user(ctx.group_id, target)
            lines = [
                f"日期: {target.isoformat()}",
                f"消息数: {len(messages)}",
                "活跃度:",
            ]
            if not activity:
                lines.append("- （无）")
            for row in activity:
                lines.append(f"- {row['nickname']}({row['user_id']}): {row['count']}")
            if counts:
                lines.append("关键词:")
                for word, count in counts.items():
                    lines.append(f"- {word}: {count}")
            return "\n".join(lines)
        if name == "get_daily_report":
            target = _parse_date(arguments.get("target_date"))
            path = ctx.backup_dir / f"{target.isoformat()}_group_{ctx.group_id}.md"
            if not path.exists():
                return f"还没有 {target.isoformat()} 的日报备份。"
            text = path.read_text(encoding="utf-8")
            return text[:6000]
        if name == "web_search":
            return await web_search(str(arguments.get("query") or ""))
        return f"未知工具: {name}"
    except (ValueError, TypeError, OSError) as exc:
        return f"工具执行失败: {exc}"


def tool_called_at(arguments: dict) -> datetime | None:
    raw = arguments.get("target_date")
    if not raw:
        return None
    return datetime.combine(date.fromisoformat(str(raw)), datetime.min.time())
