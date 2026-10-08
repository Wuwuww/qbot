from __future__ import annotations

import asyncio
import json
from datetime import date, datetime
from pathlib import Path

from qq_bot.agent import run_agent
from qq_bot.demo import load_fixture, scripted_completer
from qq_bot.llm import ToolCall, parse_chat_response
from qq_bot.llm import LLMResponse
from qq_bot.storage import configure_storage, save_message, search_messages
from qq_bot.summarize import hierarchical_summary

FIXTURE = Path(__file__).parent / "fixtures" / "group_chat.json"
ROOT = Path(__file__).resolve().parents[2]


def _load(tmp_path):
    return load_fixture(FIXTURE, tmp_path / "messages.db")


def test_parse_tool_call_logs_shape():
    parsed = parse_chat_response(
        {
            "choices": [
                {
                    "message": {
                        "content": None,
                        "tool_calls": [
                            {
                                "id": "call_1",
                                "type": "function",
                                "function": {
                                    "name": "search_messages",
                                    "arguments": json.dumps({"query": "策略"}),
                                },
                            }
                        ],
                    }
                }
            ],
            "usage": {"prompt_tokens": 12, "completion_tokens": 4},
        },
        latency_ms=15,
        model="demo",
    )
    assert parsed.tool_calls[0].name == "search_messages"
    assert parsed.tool_calls[0].arguments["query"] == "策略"
    assert parsed.prompt_tokens == 12
    assert parsed.latency_ms == 15


def test_search_and_activity(tmp_path):
    chat_db = _load(tmp_path)
    found = search_messages(chat_db["group_id"], "策略", date(2026, 10, 7))
    assert len(found) == 1
    assert "三成" in found[0].content


def test_agent_calls_real_tools(tmp_path):
    chat_db = _load(tmp_path)

    async def _run():
        return await run_agent(
            chat_db["question"],
            chat_db["group_id"],
            complete=scripted_completer(chat_db["date"], chat_db["focus_user"]),
            today=chat_db["date"],
        )

    result = asyncio.run(_run())
    assert [step.tool for step in result.steps] == [
        "keyword_stats",
        "search_messages",
        "filter_by_user",
    ]
    assert "三成" in result.steps[1].observation
    assert "止损" in result.steps[2].observation
    assert "老周" in result.answer


def test_hierarchical_summary_maps_then_reduces(tmp_path):
    configure_storage(tmp_path / "messages.db")
    day = date(2026, 10, 7)
    for index in range(5):
        save_message(
            7,
            1,
            "小陈",
            f"消息{index}",
            created_at=datetime(2026, 10, 7, 9, index),
        )
    calls: list[str] = []

    async def fake(system: str, user: str) -> str:
        kind = "map" if system.startswith("你在做群聊日报") else "reduce"
        calls.append(kind)
        if kind == "map":
            return f"map:{user.count('消息')}"
        return "reduce:今日概览"

    summary = asyncio.run(hierarchical_summary(7, day, complete=fake, chunk_size=2))
    assert calls == ["map", "map", "map", "reduce"]
    assert summary == "reduce:今日概览"


def test_systemd_unit_is_parameterized():
    text = (ROOT / "deploy" / "qq-bot.service").read_text(encoding="utf-8")
    assert "@BOT_ROOT@" in text
    assert "/home/ubuntu/qq_bot" not in text


def test_usage_response_dataclass_defaults():
    response = LLMResponse(content="ok")
    assert response.tool_calls == []
    assert isinstance(response.tool_calls, list)
    assert ToolCall("1", "search_messages", {}).name == "search_messages"
