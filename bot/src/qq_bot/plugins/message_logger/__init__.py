"""消息记录插件：自动保存目标群的所有文本消息。"""

from nonebot import on_message
from nonebot.adapters.onebot.v11 import Bot, GroupMessageEvent, Message
from nonebot.rule import Rule

from qq_bot.config import TARGET_GROUPS
from qq_bot.storage import save_message


def _is_target_group() -> Rule:
    async def _check(event: GroupMessageEvent) -> bool:
        if not TARGET_GROUPS:
            return True  # 未配置则记录所有群
        return event.group_id in TARGET_GROUPS

    return Rule(_check)


def _extract_text(message: Message) -> str:
    parts = []
    for seg in message:
        if seg.type == "text":
            parts.append(str(seg.data.get("text", "")))
        elif seg.type == "at":
            parts.append(f"@{seg.data.get('qq', '')}")
        elif seg.type == "face":
            parts.append(f"[表情:{seg.data.get('id', '')}]")
        elif seg.type == "image":
            parts.append("[图片]")
        elif seg.type == "reply":
            parts.append("[回复]")
        else:
            parts.append(f"[{seg.type}]")
    return "".join(parts).strip()


logger_plugin = on_message(rule=_is_target_group(), priority=99, block=False)


@logger_plugin.handle()
async def handle_log_message(bot: Bot, event: GroupMessageEvent):
    text = _extract_text(event.message)
    if not text:
        return

    sender = event.sender
    nickname = sender.card or sender.nickname or str(event.user_id)

    save_message(
        group_id=event.group_id,
        user_id=event.user_id,
        nickname=nickname,
        content=text,
    )
