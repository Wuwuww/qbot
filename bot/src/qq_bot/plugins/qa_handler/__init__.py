"""@问答插件：被 @ 时由 tool-calling agent 查库后回答。"""

from __future__ import annotations

from datetime import date

from nonebot import on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.rule import to_me

from qq_bot.agent import run_agent
from qq_bot.config import TARGET_GROUPS
from qq_bot.llm import LLMError
from qq_bot.textutil import split_text


def _extract_question(message: Message, self_id: int) -> str:
    parts = []
    for seg in message:
        if seg.type == "text":
            parts.append(str(seg.data.get("text", "")))
        elif seg.type == "at" and str(seg.data.get("qq", "")) != str(self_id):
            parts.append(f"@{seg.data.get('qq', '')}")
    return "".join(parts).strip()


qa_handler = on_message(rule=to_me(), priority=10, block=True)


@qa_handler.handle()
async def handle_qa(bot: Bot, event: GroupMessageEvent):
    if TARGET_GROUPS and event.group_id not in TARGET_GROUPS:
        return

    question = _extract_question(event.message, int(bot.self_id))
    if not question:
        await qa_handler.finish("你好！有什么问题可以直接 @ 我提问。")
        return

    try:
        result = await run_agent(question, event.group_id, today=date.today().isoformat())
        answer = result.answer
    except LLMError as e:
        await qa_handler.finish(f"抱歉，暂时无法回答: {e}")
        return

    chunks = split_text(answer)
    if len(chunks) == 1:
        await qa_handler.finish(chunks[0])
    else:
        await qa_handler.send(chunks[0])
        for chunk in chunks[1:-1]:
            await qa_handler.send(chunk)
        await qa_handler.finish(chunks[-1])
