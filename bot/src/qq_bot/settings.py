"""加载本地配置文件 config.local.yaml。"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import yaml

BOT_ROOT = Path(__file__).resolve().parents[2]
LOCAL_CONFIG = BOT_ROOT / "config.local.yaml"
EXAMPLE_CONFIG = BOT_ROOT / "config.example.yaml"


def _load_yaml() -> dict[str, Any]:
    if not LOCAL_CONFIG.exists():
        raise FileNotFoundError(
            f"未找到本地配置文件: {LOCAL_CONFIG}\n"
            f"请先执行: cp {EXAMPLE_CONFIG.name} {LOCAL_CONFIG.name} 并填入配置"
        )
    with LOCAL_CONFIG.open(encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def _section(name: str) -> dict[str, Any]:
    data = _load_yaml()
    value = data.get(name, {})
    return value if isinstance(value, dict) else {}


def apply_to_environ() -> None:
    """将配置注入环境变量，供 NoneBot2 读取。"""
    onebot = _section("onebot")
    bot = _section("bot")
    groups = _section("groups")
    schedule = _section("schedule")
    llm = _section("llm")

    os.environ.setdefault("ENVIRONMENT", "prod")
    os.environ.setdefault("DRIVER", "~fastapi+~httpx+~websockets")
    os.environ.setdefault("HOST", "0.0.0.0")
    os.environ.setdefault("PORT", "8080")

    if token := onebot.get("access_token"):
        os.environ["ONEBOT_V11_ACCESS_TOKEN"] = str(token)
    if superusers := bot.get("superusers"):
        os.environ["SUPERUSERS"] = json.dumps(superusers)
    if nickname := bot.get("nickname"):
        os.environ["NICKNAME"] = json.dumps(nickname, ensure_ascii=False)
    if target_groups := groups.get("target_groups"):
        os.environ["TARGET_GROUPS"] = json.dumps(target_groups)
    if watch_users := groups.get("watch_users"):
        os.environ["WATCH_USERS"] = json.dumps(watch_users)
    if summary_hour := schedule.get("summary_hour"):
        os.environ["SUMMARY_HOUR"] = str(summary_hour)
    if summary_minute := schedule.get("summary_minute"):
        os.environ["SUMMARY_MINUTE"] = str(summary_minute)
    if api_base := llm.get("api_base"):
        os.environ["LLM_API_BASE"] = str(api_base)
    if api_key := llm.get("api_key"):
        os.environ["LLM_API_KEY"] = str(api_key)
    if model := llm.get("model"):
        os.environ["LLM_MODEL"] = str(model)


def get_onebot_token() -> str:
    return str(_section("onebot").get("access_token", ""))
