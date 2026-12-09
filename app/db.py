"""Activity log: every photo and watering attempt, stored in data/state.db.

Settings stay in setups/*.json; this only records what actually happened, so
status and history survive restarts.
"""

import sqlite3
from contextlib import closing
from datetime import datetime

from .config import DATA_DIR

DB_PATH = DATA_DIR / "state.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with closing(_connect()) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
              id INTEGER PRIMARY KEY,
              setup_id TEXT NOT NULL,
              kind TEXT NOT NULL,      -- 'photo' | 'pump'
              at TEXT NOT NULL,        -- ISO start time of the attempt
              ok INTEGER NOT NULL,
              error TEXT
            );
            CREATE INDEX IF NOT EXISTS events_setup ON events(setup_id, kind, at);
            """
        )


def record(setup_id: str, kind: str, at: datetime, ok: bool, error: str | None = None) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO events (setup_id, kind, at, ok, error) VALUES (?, ?, ?, ?, ?)",
            (setup_id, kind, at.isoformat(timespec="seconds"), int(ok), error),
        )


def last(setup_id: str, kind: str, ok_only: bool = False) -> datetime | None:
    sql = "SELECT MAX(at) FROM events WHERE setup_id = ? AND kind = ?"
    if ok_only:
        sql += " AND ok = 1"
    with closing(_connect()) as conn:
        (at,) = conn.execute(sql, (setup_id, kind)).fetchone()
    return datetime.fromisoformat(at) if at else None


def count(setup_id: str, kind: str) -> int:
    """Number of successful events of this kind."""
    with closing(_connect()) as conn:
        (n,) = conn.execute(
            "SELECT COUNT(*) FROM events WHERE setup_id = ? AND kind = ? AND ok = 1", (setup_id, kind)
        ).fetchone()
    return n


def recent(setup_id: str, limit: int = 20) -> list[dict]:
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT kind, at, ok, error FROM events WHERE setup_id = ? ORDER BY at DESC, id DESC LIMIT ?",
            (setup_id, limit),
        ).fetchall()
    return [{**dict(r), "ok": bool(r["ok"])} for r in rows]


def last_error(setup_id: str) -> str | None:
    """The error from the most recent event, or None if it succeeded."""
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT kind, ok, error FROM events WHERE setup_id = ? ORDER BY at DESC, id DESC LIMIT 1",
            (setup_id,),
        ).fetchone()
    return f"{row['kind']}: {row['error']}" if row and not row["ok"] else None


def delete_setup(setup_id: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM events WHERE setup_id = ?", (setup_id,))
