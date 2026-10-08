"""Offline demo: load a chat fixture and run the agent without an API key.

Usage (from bot/):
    PYTHONPATH=src python -m qq_bot.demo
    PYTHONPATH=src python -m qq_bot.demo --fixture tests/fixtures/group_chat.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
from datetime import datetime
from pathlib import Path

from qq_bot.agent import run_agent
from qq_bot.llm import LLMResponse, ToolCall
from qq_bot.storage import configure_storage, save_message
from qq_bot.summarize import hierarchical_summary

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIXTURE = ROOT / "tests" / "fixtures" / "group_chat.json"


def load_fixture(path: Path, db_path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    configure_storage(db_path)
    for item in payload["messages"]:
        save_message(
            group_id=int(payload["group_id"]),
            user_id=int(item["user_id"]),
            nickname=item["nickname"],
            content=item["content"],
            created_at=datetime.fromisoformat(item["created_at"]),
        )
    return payload


def scripted_completer(target_date: str, nickname: str):
    """Deterministic stand-in that still executes the real tools."""

    async def complete(messages: list[dict], tools: list[dict]) -> LLMResponse:
        del tools
        used = [msg.get("name") for msg in messages if msg.get("role") == "tool"]
        # tool role messages we append don't include name; count them
        used_count = sum(1 for msg in messages if msg.get("role") == "tool")
        if used_count == 0:
            return LLMResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        "stats",
                        "keyword_stats",
                        {"target_date": target_date, "keywords": ["策略", "仓位"]},
                    )
                ],
            )
        if used_count == 1:
            return LLMResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        "search",
                        "search_messages",
                        {"query": "策略", "target_date": target_date, "limit": 10},
                    )
                ],
            )
        if used_count == 2:
            return LLMResponse(
                content=None,
                tool_calls=[
                    ToolCall(
                        "user",
                        "filter_by_user",
                        {"target_date": target_date, "nickname": nickname, "limit": 10},
                    )
                ],
            )
        observations = [msg["content"] for msg in messages if msg.get("role") == "tool"]
        answer = (
            f"离线演示（未调用外部模型）。日期 {target_date}，脚本按固定顺序调用了"
            " keyword_stats、search_messages、filter_by_user。\n\n"
            "工具观察：\n"
            + "\n---\n".join(observations)
        )
        del used
        return LLMResponse(content=answer, tool_calls=[])

    return complete


async def _run(fixture: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        payload = load_fixture(fixture, Path(tmp) / "messages.db")
        group_id = int(payload["group_id"])
        target_date = payload["date"]
        nickname = payload.get("focus_user", "老周")
        question = payload.get(
            "question",
            f"{target_date} 群里讨论了什么策略？请看 {nickname} 的观点。",
        )
        result = await run_agent(
            question,
            group_id,
            complete=scripted_completer(target_date, nickname),
            today=target_date,
            backup_dir=Path(tmp),
        )
        print("# Agent trace")
        print(f"question: {question}")
        for index, step in enumerate(result.steps, start=1):
            print(f"\n## step {index}: {step.tool} {step.arguments}")
            print(step.observation)
        print("\n# Answer")
        print(result.answer)

        async def extractive(system: str, user: str) -> str:
            del system
            lines = [line for line in user.splitlines() if line.startswith("[")]
            preview = "\n".join(lines[:8]) or user[:500]
            return f"（离线抽取，非模型生成）\n{preview}"

        summary = await hierarchical_summary(
            group_id,
            datetime.fromisoformat(target_date).date(),
            complete=extractive,
            chunk_size=3,
        )
        print("\n# Hierarchical summary preview")
        print(summary)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the qbot agent on a local fixture")
    parser.add_argument("--fixture", type=Path, default=DEFAULT_FIXTURE)
    args = parser.parse_args()
    asyncio.run(_run(args.fixture))


if __name__ == "__main__":
    main()
