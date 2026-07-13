"""消息存储层，使用 SQLite 持久化群聊记录。"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from typing import Iterator

from qq_bot.config import DB_PATH


@dataclass
class MessageRecord:
    id: int
    group_id: int
    user_id: int
    nickname: str
    content: str
    created_at: datetime


def _init_db() -> None:
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                nickname TEXT NOT NULL DEFAULT '',
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_messages_group_date "
            "ON messages(group_id, created_at)"
        )
        conn.commit()


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def save_message(
    group_id: int,
    user_id: int,
    nickname: str,
    content: str,
    created_at: datetime | None = None,
) -> None:
    ts = (created_at or datetime.now()).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO messages (group_id, user_id, nickname, content, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (group_id, user_id, nickname, content, ts),
        )
        conn.commit()


def get_messages_by_date(
    group_id: int,
    target_date: date,
    watch_users: list[int] | None = None,
) -> list[MessageRecord]:
    start = datetime.combine(target_date, datetime.min.time()).isoformat()
    end = datetime.combine(target_date, datetime.max.time()).isoformat()

    query = (
        "SELECT id, group_id, user_id, nickname, content, created_at "
        "FROM messages WHERE group_id = ? AND created_at >= ? AND created_at <= ?"
    )
    params: list = [group_id, start, end]

    if watch_users:
        placeholders = ",".join("?" * len(watch_users))
        query += f" AND user_id IN ({placeholders})"
        params.extend(watch_users)

    query += " ORDER BY created_at ASC"

    with _connect() as conn:
        rows = conn.execute(query, params).fetchall()

    return [
        MessageRecord(
            id=row["id"],
            group_id=row["group_id"],
            user_id=row["user_id"],
            nickname=row["nickname"],
            content=row["content"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
        for row in rows
    ]


def get_all_messages_by_date(group_id: int, target_date: date) -> list[MessageRecord]:
    return get_messages_by_date(group_id, target_date, watch_users=None)


def count_messages_by_date(group_id: int, target_date: date) -> int:
    start = datetime.combine(target_date, datetime.min.time()).isoformat()
    end = datetime.combine(target_date, datetime.max.time()).isoformat()
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) as cnt FROM messages "
            "WHERE group_id = ? AND created_at >= ? AND created_at <= ?",
            (group_id, start, end),
        ).fetchone()
    return row["cnt"] if row else 0


_init_db()
