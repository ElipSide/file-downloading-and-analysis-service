"""Хранилище скачанных файлов на SQLite (stdlib, без внешних зависимостей)."""
import sqlite3
from contextlib import contextmanager

from . import config


@contextmanager
def _connect():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as c:
        c.execute(
            """
            CREATE TABLE IF NOT EXISTS files (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                candidate_id  TEXT    NOT NULL,
                name          TEXT    NOT NULL,
                content       TEXT    NOT NULL,
                downloaded_at TEXT    NOT NULL,
                UNIQUE(candidate_id, name)
            )
            """
        )
        c.execute(
            "CREATE INDEX IF NOT EXISTS idx_files_cid_time "
            "ON files(candidate_id, downloaded_at, id)"
        )


def save_file(candidate_id: str, name: str, content: str, downloaded_at: str) -> bool:
    """Сохранить файл. Возвращает True, если запись новая (не дубликат)."""
    with _connect() as c:
        cur = c.execute(
            "INSERT OR IGNORE INTO files(candidate_id, name, content, downloaded_at) "
            "VALUES (?, ?, ?, ?)",
            (candidate_id, name, content, downloaded_at),
        )
        return cur.rowcount > 0


def count_files(candidate_id: str) -> int:
    with _connect() as c:
        row = c.execute(
            "SELECT COUNT(*) AS n FROM files WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()
        return row["n"]


def list_files(candidate_id: str, page: int, page_size: int, sort: str):
    """Постранично вернуть файлы, отсортированные по времени скачивания."""
    order = "ASC" if sort == "asc" else "DESC"
    offset = (page - 1) * page_size
    with _connect() as c:
        total = c.execute(
            "SELECT COUNT(*) AS n FROM files WHERE candidate_id = ?", (candidate_id,)
        ).fetchone()["n"]
        rows = c.execute(
            f"""
            SELECT name, downloaded_at
            FROM files
            WHERE candidate_id = ?
            ORDER BY downloaded_at {order}, id {order}
            LIMIT ? OFFSET ?
            """,
            (candidate_id, page_size, offset),
        ).fetchall()
    items = [{"name": r["name"], "downloaded_at": r["downloaded_at"]} for r in rows]
    return items, total


def get_contents(candidate_id: str, names: list[str] | None = None):
    """Вернуть [(name, content), ...] для расчётов.

    names=None -> все файлы кандидата (режим «вообще все»).
    """
    with _connect() as c:
        if names:
            placeholders = ",".join("?" * len(names))
            rows = c.execute(
                f"SELECT name, content FROM files "
                f"WHERE candidate_id = ? AND name IN ({placeholders}) "
                f"ORDER BY downloaded_at, id",
                (candidate_id, *names),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT name, content FROM files WHERE candidate_id = ? "
                "ORDER BY downloaded_at, id",
                (candidate_id,),
            ).fetchall()
    return [(r["name"], r["content"]) for r in rows]
