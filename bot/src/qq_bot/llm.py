"""LLM 调用封装，支持 OpenAI 兼容 API。"""

from __future__ import annotations

import httpx

from qq_bot.config import LLM_API_BASE, LLM_API_KEY, LLM_MODEL


class LLMError(Exception):
    pass


async def chat_completion(
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> str:
    if not LLM_API_KEY:
        raise LLMError("未配置 LLM_API_KEY，请在 .env.prod 中设置")

    url = f"{LLM_API_BASE.rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": False,
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code != 200:
            raise LLMError(f"LLM 请求失败 ({resp.status_code}): {resp.text[:500]}")
        data = resp.json()

    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError) as e:
        raise LLMError(f"LLM 响应格式异常: {data}") from e


DAILY_SUMMARY_SYSTEM = """你是一位专业的群聊信息整理助手。请根据提供的群聊记录，生成结构化的每日总结报告。

要求：
1. 用中文输出，Markdown 格式
2. 包含以下章节：
   - 📊 今日概览（消息数量、活跃成员、主要话题）
   - 🔥 重要讨论（提炼核心观点，按主题分组）
   - 💡 策略与决策（如有交易策略、投资观点、操作计划等，单独列出并标注发言人）
   - 👤 关注用户发言摘要（如有指定关注用户的消息，单独汇总其关键观点）
   - 📌 待跟进事项（如有未决问题或约定事项）
3. 客观准确，不编造未出现的信息
4. 对交易/策略类内容要特别仔细提取，保留关键数字、标的、方向、理由"""


QA_SYSTEM = """你是一位 knowledgeable 的助手，正在 QQ 群聊中回答用户的问题。
请基于你的知识回答，如果问题涉及群聊上下文，会提供相关聊天记录供参考。
回答要简洁清晰，适合在群聊中阅读，避免过长。"""
