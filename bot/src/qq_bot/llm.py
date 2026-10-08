"""OpenAI-compatible chat client with tool-calling and usage logs."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field

import httpx

from qq_bot.config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL

logger = logging.getLogger("qq_bot.llm")


class LLMError(Exception):
    pass


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class LLMResponse:
    content: str | None
    tool_calls: list[ToolCall] = field(default_factory=list)
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    latency_ms: int = 0
    model: str = ""


def parse_chat_response(data: dict, *, latency_ms: int = 0, model: str = "") -> LLMResponse:
    try:
        message = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"LLM 响应格式异常: {data}") from exc

    raw_calls = message.get("tool_calls") or []
    calls: list[ToolCall] = []
    for raw in raw_calls:
        fn = raw.get("function") or {}
        arguments = fn.get("arguments") or {}
        if isinstance(arguments, str):
            try:
                arguments = json.loads(arguments) if arguments.strip() else {}
            except json.JSONDecodeError as exc:
                raise LLMError(f"工具参数不是合法 JSON: {arguments}") from exc
        if not isinstance(arguments, dict):
            arguments = {}
        calls.append(
            ToolCall(
                id=str(raw.get("id") or fn.get("name") or "call"),
                name=str(fn.get("name") or ""),
                arguments=arguments,
            )
        )

    content = message.get("content")
    if isinstance(content, str):
        content = content.strip() or None

    usage = data.get("usage") or {}
    return LLMResponse(
        content=content,
        tool_calls=calls,
        prompt_tokens=usage.get("prompt_tokens"),
        completion_tokens=usage.get("completion_tokens"),
        latency_ms=latency_ms,
        model=model,
    )


def _log_usage(response: LLMResponse) -> None:
    logger.info(
        "llm_call model=%s latency_ms=%s prompt_tokens=%s completion_tokens=%s tool_calls=%s",
        response.model,
        response.latency_ms,
        response.prompt_tokens,
        response.completion_tokens,
        ",".join(call.name for call in response.tool_calls) or "-",
    )


async def chat(
    messages: list[dict],
    *,
    tools: list[dict] | None = None,
    temperature: float = 0.3,
    max_tokens: int = 4096,
    model: str | None = None,
) -> LLMResponse:
    if not LLM_API_KEY:
        raise LLMError("未配置 LLM_API_KEY，请在 config.local.yaml 或环境变量中设置")

    chosen = model or LLM_MODEL
    url = f"{LLM_API_BASE.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    payload: dict = {
        "model": chosen,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    started = time.perf_counter()
    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise LLMError(f"LLM 请求失败 ({resp.status_code}): {resp.text[:500]}")
        data = resp.json()
    latency_ms = int((time.perf_counter() - started) * 1000)
    parsed = parse_chat_response(data, latency_ms=latency_ms, model=chosen)
    _log_usage(parsed)
    return parsed


async def chat_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> str:
    response = await chat(
        [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    if not response.content:
        raise LLMError("LLM 未返回文本内容")
    return response.content


DAILY_SUMMARY_SYSTEM = """你是一位专业的群聊信息整理助手。请根据提供的群聊记录或分段摘要，生成结构化的每日总结报告。

要求：
1. 用中文输出，Markdown 格式
2. 包含以下章节：
   - 今日概览（消息数量、活跃成员、主要话题）
   - 重要讨论（提炼核心观点，按主题分组）
   - 策略与决策（如有交易策略、投资观点、操作计划等，单独列出并标注发言人）
   - 关注用户发言摘要（如有指定关注用户的消息，单独汇总其关键观点）
   - 待跟进事项（如有未决问题或约定事项）
3. 客观准确，不编造未出现的信息
4. 对交易/策略类内容要特别仔细提取，保留关键数字、标的、方向、理由"""


MAP_SUMMARY_SYSTEM = """你在做群聊日报的分段摘要。只根据给定片段提炼事实，用简短中文条目列出：话题、关键数字、发言人、未决事项。不要编造片段里没有的信息。"""


QA_SYSTEM = """你是 QQ 群里的情报助手。必须通过工具查询群聊记录后再回答，不要凭空编造群里没出现过的观点。
回答简洁，适合群聊阅读。若工具结果不足，直接说明缺少记录。"""
