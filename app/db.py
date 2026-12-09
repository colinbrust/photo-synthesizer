"""Activity log, stored in data/state.db: every photo and watering attempt, plus every
JPEG in each camera's FTP folder (for the timelapse viewer).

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
              error TEXT,
              camera TEXT              -- camera id for photos, e.g. 'a7rv'
            );
            CREATE INDEX IF NOT EXISTS events_setup ON events(setup_id, kind, at);

            -- Every JPEG currently in a camera's FTP folder (kept in step with the server).
            CREATE TABLE IF NOT EXISTS jpegs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,  -- never reused: the browser caches previews by id
              camera TEXT NOT NULL,    -- camera id = folder on the FTP server
              path TEXT NOT NULL,      -- relative to the camera folder
              size INTEGER NOT NULL,
              modified TEXT,           -- file time on the server (UTC ISO)
              found_at TEXT NOT NULL,
              preview INTEGER NOT NULL DEFAULT 0,  -- 1 if data/previews/<camera>/ has a small copy
              UNIQUE (camera, path)
            );
            -- Left over from an earlier version that only counted photos after a "start" button.
            DROP TABLE IF EXISTS photos;
            DROP TABLE IF EXISTS timelapses;
            """
        )
        # Databases made before cameras had ids are missing the column.
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(events)")}
        if "camera" not in cols:
            conn.execute("ALTER TABLE events ADD COLUMN camera TEXT")


def record(
    setup_id: str, kind: str, at: datetime, ok: bool, error: str | None = None, camera: str | None = None
) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO events (setup_id, kind, at, ok, error, camera) VALUES (?, ?, ?, ?, ?, ?)",
            (setup_id, kind, at.isoformat(timespec="seconds"), int(ok), error, camera),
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
            "SELECT kind, at, ok, error, camera FROM events WHERE setup_id = ? ORDER BY at DESC, id DESC LIMIT ?",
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


# ---- JPEGs on the FTP server ----
def jpeg_paths(camera: str) -> set[str]:
    with closing(_connect()) as conn:
        return {r["path"] for r in conn.execute("SELECT path FROM jpegs WHERE camera = ?", (camera,))}


def add_jpeg(camera: str, path: str, size: int, modified: str | None, preview: bool) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            """INSERT OR IGNORE INTO jpegs (camera, path, size, modified, found_at, preview)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (camera, path, size, modified, datetime.now().isoformat(timespec="seconds"), int(preview)),
        )


def remove_jpegs(camera: str, paths: set[str]) -> None:
    with closing(_connect()) as conn, conn:
        conn.executemany("DELETE FROM jpegs WHERE camera = ? AND path = ?", [(camera, p) for p in paths])


def jpeg_stats(camera: str) -> dict:
    """count, first_id, last_id and newest found_at for a camera's JPEGs."""
    with closing(_connect()) as conn:
        row = conn.execute(
            """SELECT COUNT(*) AS count, MIN(id) AS first_id, MAX(id) AS last_id, MAX(found_at) AS last_found_at
               FROM jpegs WHERE camera = ?""",
            (camera,),
        ).fetchone()
    return dict(row)


def jpegs(camera: str, after_id: int = 0) -> list[dict]:
    """A camera's JPEGs in the order they arrived (oldest first)."""
    with closing(_connect()) as conn:
        rows = conn.execute(
            "SELECT id, path, size, modified, found_at, preview FROM jpegs WHERE camera = ? AND id > ? ORDER BY id",
            (camera, after_id),
        ).fetchall()
    return [{**dict(r), "preview": bool(r["preview"])} for r in rows]


def jpeg(jpeg_id: int) -> dict | None:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT id, camera, path, preview FROM jpegs WHERE id = ?", (jpeg_id,)).fetchone()
    return dict(row) if row else None
