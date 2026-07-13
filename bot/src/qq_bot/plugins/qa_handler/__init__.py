"""@问答插件：被 @ 时基于 LLM 回答问题，可结合近期群聊上下文。"""

from __future__ import annotations

from datetime import date

from nonebot import on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.rule import to_me

from qq_bot.config import TARGET_GROUPS
from qq_bot.llm import LLMError, QA_SYSTEM, chat_completion
from qq_bot.storage import get_all_messages_by_date


def _extract_question(message: Message, self_id: int) -> str:
    parts = []
    for seg in message:
        if seg.type == "text":
            parts.append(str(seg.data.get("text", "")))
        elif seg.type == "at" and str(seg.data.get("qq", "")) != str(self_id):
            parts.append(f"@{seg.data.get('qq', '')}")
    return "".join(parts).strip()


def _get_recent_context(group_id: int, limit: int = 50) -> str:
    messages = get_all_messages_by_date(group_id, date.today())
    if not messages:
        return ""
    recent = messages[-limit:]
    lines = []
    for msg in recent:
        time_str = msg.created_at.strftime("%H:%M")
        lines.append(f"[{time_str}] {msg.nickname}: {msg.content}")
    return "\n".join(lines)


qa_handler = on_message(rule=to_me(), priority=10, block=True)


@qa_handler.handle()
async def handle_qa(bot: Bot, event: GroupMessageEvent):
    if TARGET_GROUPS and event.group_id not in TARGET_GROUPS:
        return

    question = _extract_question(event.message, int(bot.self_id))
    if not question:
        await qa_handler.finish("你好！有什么问题可以直接 @ 我提问。")
        return

    context = _get_recent_context(event.group_id)
    user_prompt = f"用户问题: {question}\n"
    if context:
        user_prompt += f"\n今日群聊上下文（供参考）:\n{context}"

    try:
        answer = await chat_completion(QA_SYSTEM, user_prompt, temperature=0.5)
    except LLMError as e:
        await qa_handler.finish(f"抱歉，暂时无法回答: {e}")
        return

    # 分段回复
    max_len = 4000
    if len(answer) <= max_len:
        await qa_handler.finish(answer)
    else:
        chunks = [answer[i : i + max_len] for i in range(0, len(answer), max_len)]
        await qa_handler.send(chunks[0])
        for chunk in chunks[1:-1]:
            await qa_handler.send(chunk)
        await qa_handler.finish(chunks[-1])
