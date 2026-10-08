"""Lightweight ReAct loop over OpenAI-compatible tool calls."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Awaitable, Callable

from qq_bot.llm import LLMResponse, QA_SYSTEM, chat
from qq_bot.tools import TOOL_SPECS, ToolContext, execute_tool

Completer = Callable[[list[dict], list[dict]], Awaitable[LLMResponse]]


@dataclass
class AgentStep:
    tool: str
    arguments: dict
    observation: str


@dataclass
class AgentResult:
    answer: str
    steps: list[AgentStep] = field(default_factory=list)
    latency_ms: int = 0


async def _default_complete(messages: list[dict], tools: list[dict]) -> LLMResponse:
    return await chat(messages, tools=tools, temperature=0.2, max_tokens=1024)


async def run_agent(
    question: str,
    group_id: int,
    *,
    complete: Completer | None = None,
    backup_dir: Path | None = None,
    max_steps: int = 6,
    today: str | None = None,
) -> AgentResult:
    """Run a tool-using agent. `complete` is injectable so tests need no API key."""
    completer = complete or _default_complete
    ctx = ToolContext(group_id=group_id)
    if backup_dir is not None:
        ctx.backup_dir = backup_dir

    date_hint = f"今天的日期是 {today}。" if today else "需要按日期查询时，先根据问题里的日期，否则用今天。"
    messages: list[dict] = [
        {
            "role": "system",
            "content": (
                f"{QA_SYSTEM}\n当前群号由系统固定，不要猜测其他群。{date_hint}"
            ),
        },
        {"role": "user", "content": question},
    ]
    steps: list[AgentStep] = []
    started = time.perf_counter()

    for _ in range(max_steps):
        response = await completer(messages, TOOL_SPECS)
        if not response.tool_calls:
            answer = response.content or "没有生成回答。"
            return AgentResult(
                answer=answer,
                steps=steps,
                latency_ms=int((time.perf_counter() - started) * 1000),
            )

        messages.append(
            {
                "role": "assistant",
                "content": response.content,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.arguments, ensure_ascii=False),
                        },
                    }
                    for call in response.tool_calls
                ],
            }
        )
        for call in response.tool_calls:
            observation = await execute_tool(call.name, call.arguments, ctx)
            steps.append(AgentStep(call.name, call.arguments, observation))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": observation,
                }
            )

    return AgentResult(
        answer="工具调用次数已达上限，请缩小问题范围后重试。",
        steps=steps,
        latency_ms=int((time.perf_counter() - started) * 1000),
    )
