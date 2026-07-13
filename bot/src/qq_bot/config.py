"""机器人配置，从 config.local.yaml 加载。"""

from __future__ import annotations

import json
import os
from pathlib import Path

from qq_bot.settings import apply_to_environ

apply_to_environ()

BOT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = BOT_ROOT / "data"
BACKUP_DIR = DATA_DIR / "backups"
DB_PATH = DATA_DIR / "messages.db"


def _parse_int_list(raw: str) -> list[int]:
    if not raw.strip():
        return []
    try:
        return [int(x.strip()) for x in json.loads(raw)]
    except json.JSONDecodeError:
        return [int(x.strip()) for x in raw.split(",") if x.strip()]


TARGET_GROUPS: list[int] = _parse_int_list(os.getenv("TARGET_GROUPS", "[]"))
WATCH_USERS: list[int] = _parse_int_list(os.getenv("WATCH_USERS", "[]"))
SUMMARY_HOUR: int = int(os.getenv("SUMMARY_HOUR", "23"))
SUMMARY_MINUTE: int = int(os.getenv("SUMMARY_MINUTE", "30"))
LLM_API_BASE: str = os.getenv("LLM_API_BASE", "https://api.openai.com/v1")
LLM_API_KEY: str = os.getenv("LLM_API_KEY", "")
LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini")
SUPERUSERS: list[int] = _parse_int_list(os.getenv("SUPERUSERS", "[]"))

DATA_DIR.mkdir(parents=True, exist_ok=True)
BACKUP_DIR.mkdir(parents=True, exist_ok=True)
