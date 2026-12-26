from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import aiosqlite

SCHEMA = """
CREATE TABLE IF NOT EXISTS folders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    host_path TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    added_at REAL NOT NULL,
    last_scan_at REAL,
    last_scan_error TEXT
);
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    folder_id INTEGER NOT NULL REFERENCES folders(id) ON DELETE CASCADE,
    rel_path TEXT NOT NULL,
    host_path TEXT NOT NULL UNIQUE,
    size INTEGER NOT NULL,
    mtime REAL NOT NULL,
    duration REAL,
    width INTEGER,
    height INTEGER,
    vcodec TEXT,
    acodec TEXT,
    container TEXT,
    title TEXT NOT NULL,
    probed INTEGER NOT NULL DEFAULT 0,
    missing INTEGER NOT NULL DEFAULT 0,
    added_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE(folder_id, rel_path)
);
CREATE INDEX IF NOT EXISTS idx_videos_folder ON videos(folder_id, missing, added_at);
CREATE INDEX IF NOT EXISTS idx_videos_added ON videos(missing, added_at DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_videos_probed ON videos(probed, missing);
CREATE TABLE IF NOT EXISTS favorites (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS progress (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
    position REAL NOT NULL DEFAULT 0,
    duration REAL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


async def init_db(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    async with aiosqlite.connect(path) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA foreign_keys=ON")
        await db.executescript(SCHEMA)
        await _migrate(db)
        await db.execute("PRAGMA user_version=2")
        await db.commit()


async def _migrate(db: aiosqlite.Connection) -> None:
    """给老库补上「上次扫描结果」字段（幂等）。"""
    cur = await db.execute("PRAGMA table_info(folders)")
    cols = {r[1] for r in await cur.fetchall()}
    for col, decl in (
        ("last_found", "INTEGER"),
        ("last_added", "INTEGER"),
        ("last_updated", "INTEGER"),
        ("last_removed", "INTEGER"),
    ):
        if col not in cols:
            await db.execute(f"ALTER TABLE folders ADD COLUMN {col} {decl}")
    # 老库补列后 last_found 是 NULL，前端会误报「没找到视频」——
    # 用该目录当前视频数回填（幂等），没有扫描记录的保持 NULL。
    await db.execute(
        "UPDATE folders SET last_found = ("
        " SELECT COUNT(*) FROM videos v WHERE v.folder_id = folders.id AND v.missing = 0"
        ") WHERE last_found IS NULL AND last_scan_at IS NOT NULL"
    )


@asynccontextmanager
async def connect(path: Path) -> AsyncIterator[aiosqlite.Connection]:
    db = await aiosqlite.connect(path)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA foreign_keys=ON")
    try:
        yield db
    finally:
        await db.close()


async def open_db(path: Path) -> AsyncIterator[aiosqlite.Connection]:
    async with connect(path) as db:
        yield db
