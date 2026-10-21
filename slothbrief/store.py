"""SQLite persistence for SlothBrief messages and digests."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from slothbrief.parser import ChatMessage


@dataclass(frozen=True)
class StoredMessage:
    """A parsed message with its database identity and processing state."""

    id: int
    message_hash: str
    message: ChatMessage


class ChatStore:
    """Manage groups, deduplicated messages, cursors and saved digests."""

    def __init__(self, db_path: str | Path | None = None):
        if db_path is None:
            db_path = Path.home() / "SlothBrief" / "slothbrief.sqlite3"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS groups (
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    last_processed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY,
                    group_id INTEGER NOT NULL REFERENCES groups(id),
                    message_hash TEXT NOT NULL,
                    timestamp TEXT NOT NULL,
                    sender TEXT,
                    text TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    processed INTEGER NOT NULL DEFAULT 0,
                    UNIQUE(group_id, message_hash)
                );

                CREATE INDEX IF NOT EXISTS idx_messages_new
                ON messages(group_id, processed, timestamp);

                CREATE TABLE IF NOT EXISTS digests (
                    id INTEGER PRIMARY KEY,
                    group_id INTEGER NOT NULL REFERENCES groups(id),
                    created_at TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    metrics_json TEXT NOT NULL DEFAULT '{}'
                );
                """
            )

    @staticmethod
    def _hash_message(message: ChatMessage) -> str:
        """Hash stable message content, including its timestamp and sender."""
        parts = (
            message.timestamp.isoformat(),
            message.sender or "",
            message.kind,
            message.text,
        )
        canonical = "\x1f".join(parts)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _group_id(self, conn: sqlite3.Connection, group_name: str) -> int:
        name = group_name.strip()
        if not name:
            raise ValueError("Group name cannot be empty")

        conn.execute(
            "INSERT INTO groups(name) VALUES (?) "
            "ON CONFLICT(name) DO NOTHING",
            (name,),
        )
        row = conn.execute(
            "SELECT id FROM groups WHERE name = ?",
            (name,),
        ).fetchone()
        return int(row["id"])

    def import_messages(
        self,
        group_name: str,
        messages: Iterable[ChatMessage],
    ) -> int:
        """Import messages; return how many were newly inserted."""
        inserted = 0

        with self._connect() as conn:
            group_id = self._group_id(conn, group_name)

            for message in messages:
                message_hash = self._hash_message(message)
                cursor = conn.execute(
                    """
                    INSERT INTO messages(
                        group_id, message_hash, timestamp,
                        sender, text, kind
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(group_id, message_hash) DO NOTHING
                    """,
                    (
                        group_id,
                        message_hash,
                        message.timestamp.isoformat(),
                        message.sender,
                        message.text,
                        message.kind,
                    ),
                )
                inserted += cursor.rowcount

        return inserted

    def get_unprocessed(self, group_name: str) -> list[StoredMessage]:
        """Return messages not yet committed to a successful digest."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM groups WHERE name = ?",
                (group_name.strip(),),
            ).fetchone()

            if row is None:
                return []

            rows = conn.execute(
                """
                SELECT id, message_hash, timestamp, sender, text, kind
                FROM messages
                WHERE group_id = ? AND processed = 0
                ORDER BY timestamp, id
                """,
                (row["id"],),
            ).fetchall()

        return [
            StoredMessage(
                id=int(item["id"]),
                message_hash=item["message_hash"],
                message=ChatMessage(
                    timestamp=datetime.fromisoformat(item["timestamp"]),
                    sender=item["sender"],
                    text=item["text"],
                    kind=item["kind"],
                ),
            )
            for item in rows
        ]

    def save_digest(
        self,
        group_name: str,
        summary: str,
        message_ids: Iterable[int],
        metrics: dict | None = None,
    ) -> int:
        """
        Save a digest and mark its source messages processed atomically.

        Only the message IDs supplied by the caller are marked processed.
        If the transaction fails, neither the digest nor cursor update
        is committed.
        """
        ids = list(dict.fromkeys(int(value) for value in message_ids))
        if not ids:
            raise ValueError("Cannot save a digest without source messages")

        now = datetime.now().astimezone().isoformat()
        metrics_json = json.dumps(metrics or {}, ensure_ascii=False)

        with self._connect() as conn:
            group = conn.execute(
                "SELECT id FROM groups WHERE name = ?",
                (group_name.strip(),),
            ).fetchone()

            if group is None:
                raise ValueError(f"Unknown group: {group_name}")

            group_id = int(group["id"])
            placeholders = ",".join("?" for _ in ids)

            source_rows = conn.execute(
                f"""
                SELECT id, timestamp FROM messages
                WHERE group_id = ? AND id IN ({placeholders})
                """,
                [group_id, *ids],
            ).fetchall()

            found_ids = {int(row["id"]) for row in source_rows}
            if found_ids != set(ids):
                raise ValueError(
                    "Some source message IDs do not belong to this group"
                )

            cursor_time = max(row["timestamp"] for row in source_rows)

            conn.execute(
                """
                INSERT INTO digests(group_id, created_at, summary, metrics_json)
                VALUES (?, ?, ?, ?)
                """,
                (group_id, now, summary, metrics_json),
            )
            digest_id = int(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

            conn.execute(
                f"""
                UPDATE messages SET processed = 1
                WHERE group_id = ? AND id IN ({placeholders})
                """,
                [group_id, *ids],
            )

            conn.execute(
                """
                UPDATE groups SET last_processed_at = ?
                WHERE id = ?
                """,
                (cursor_time, group_id),
            )

        return digest_id

    def get_cursor(self, group_name: str) -> datetime | None:
        """Return the latest timestamp successfully included in a digest."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT last_processed_at FROM groups WHERE name = ?",
                (group_name.strip(),),
            ).fetchone()

        if row is None or row["last_processed_at"] is None:
            return None

        return datetime.fromisoformat(row["last_processed_at"])

    def get_digest_history(self, group_name: str) -> list[dict]:
        """Return saved digests, newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT d.id, d.created_at, d.summary, d.metrics_json
                FROM digests d
                JOIN groups g ON g.id = d.group_id
                WHERE g.name = ?
                ORDER BY d.created_at DESC, d.id DESC
                """,
                (group_name.strip(),),
            ).fetchall()

        return [
            {
                "id": int(row["id"]),
                "created_at": datetime.fromisoformat(row["created_at"]),
                "summary": row["summary"],
                "metrics": json.loads(row["metrics_json"]),
            }
            for row in rows
        ]
