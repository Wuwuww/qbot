"""消息存储层，使用 SQLite 持久化群聊记录。"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterator

from qq_bot.config import DB_PATH as _DEFAULT_DB_PATH


@dataclass
class MessageRecord:
    id: int
    group_id: int
    user_id: int
    nickname: str
    content: str
    created_at: datetime


_db_path = _DEFAULT_DB_PATH


def configure_storage(db_path) -> None:
    """Point the message store at another SQLite file and create tables."""
    global _db_path
    path = Path(db_path) if not isinstance(db_path, Path) else db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    _db_path = path
    _init_db()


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
    conn = sqlite3.connect(_db_path)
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


def _rows_to_records(rows) -> list[MessageRecord]:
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


def search_messages(
    group_id: int,
    query: str,
    target_date: date | None = None,
    limit: int = 20,
) -> list[MessageRecord]:
    sql = (
        "SELECT id, group_id, user_id, nickname, content, created_at "
        "FROM messages WHERE group_id = ? AND content LIKE ?"
    )
    params: list = [group_id, f"%{query}%"]
    if target_date is not None:
        start = datetime.combine(target_date, datetime.min.time()).isoformat()
        end = datetime.combine(target_date, datetime.max.time()).isoformat()
        sql += " AND created_at >= ? AND created_at <= ?"
        params.extend([start, end])
    sql += " ORDER BY created_at ASC LIMIT ?"
    params.append(limit)
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return _rows_to_records(rows)


def filter_messages(
    group_id: int,
    target_date: date,
    user_id: int | None = None,
    nickname: str | None = None,
    limit: int = 30,
) -> list[MessageRecord]:
    start = datetime.combine(target_date, datetime.min.time()).isoformat()
    end = datetime.combine(target_date, datetime.max.time()).isoformat()
    sql = (
        "SELECT id, group_id, user_id, nickname, content, created_at "
        "FROM messages WHERE group_id = ? AND created_at >= ? AND created_at <= ?"
    )
    params: list = [group_id, start, end]
    if user_id is not None:
        sql += " AND user_id = ?"
        params.append(int(user_id))
    if nickname:
        sql += " AND nickname LIKE ?"
        params.append(f"%{nickname}%")
    sql += " ORDER BY created_at ASC LIMIT ?"
    params.append(limit)
    with _connect() as conn:
        rows = conn.execute(sql, params).fetchall()
    return _rows_to_records(rows)


def activity_by_user(group_id: int, target_date: date) -> list[dict]:
    start = datetime.combine(target_date, datetime.min.time()).isoformat()
    end = datetime.combine(target_date, datetime.max.time()).isoformat()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT user_id, nickname, COUNT(*) AS cnt FROM messages "
            "WHERE group_id = ? AND created_at >= ? AND created_at <= ? "
            "GROUP BY user_id, nickname ORDER BY cnt DESC",
            (group_id, start, end),
        ).fetchall()
    return [
        {"user_id": row["user_id"], "nickname": row["nickname"], "count": row["cnt"]}
        for row in rows
    ]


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
