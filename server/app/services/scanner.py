from __future__ import annotations

import asyncio
import logging
import os
import time

import aiosqlite

from ..config import Settings
from ..paths import clean_title, container_to_host, host_to_container, is_video_file
from ..db import connect

log = logging.getLogger("feeders.scanner")

_progress: dict[int, dict] = {}
_locks: dict[int, asyncio.Lock] = {}


def _walk(root: str, limit: int, prog: dict | None = None) -> list[tuple[str, int, float]]:
    out: list[tuple[str, int, float]] = []
    scanned = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") and d not in ("@eaDir", "#recycle", "$RECYCLE.BIN")]
        for name in filenames:
            scanned += 1
            if prog is not None and scanned % 200 == 0:
                prog["scanned"] = scanned
                prog["found"] = len(out)
            if not is_video_file(name):
                continue
            full = os.path.join(dirpath, name)
            try:
                st = os.stat(full)
            except OSError:
                continue
            out.append((full, st.st_size, st.st_mtime))
            if len(out) >= limit:
                if prog is not None:
                    prog["scanned"] = scanned
                    prog["found"] = len(out)
                return out
    if prog is not None:
        prog["scanned"] = scanned
        prog["found"] = len(out)
    return out


def scan_status(folder_id: int) -> dict:
    return _progress.get(folder_id, {"state": "idle"})


async def scan_folder(settings: Settings, folder_id: int, host_path: str | None = None) -> dict:
    """Scan one folder in its own DB connection. Safe to run as background task."""
    lock = _locks.setdefault(folder_id, asyncio.Lock())
    if lock.locked():
        return {"state": "busy"}
    async with lock:
        prog = {"state": "running", "phase": "walking", "scanned": 0, "found": 0,
                "added": 0, "updated": 0, "removed": 0, "started_at": time.time()}
        _progress[folder_id] = prog
        try:
            return await _scan_inner(settings, folder_id, host_path, prog)
        except Exception as exc:  # 兜底：别让前端一直卡在「扫描中」
            log.exception("scan folder %s failed", folder_id)
            _progress[folder_id] = {"state": "error", "error": f"扫描失败：{exc}"}
            return _progress[folder_id]


async def _scan_inner(settings: Settings, folder_id: int, host_path: str | None, prog: dict) -> dict:
    async with connect(settings.db_path) as db:
        if host_path is None:
            cur = await db.execute("SELECT host_path FROM folders WHERE id=?", (folder_id,))
            row = await cur.fetchone()
            if not row:
                _progress[folder_id] = {"state": "error", "error": "目录不存在"}
                return _progress[folder_id]
            host_path = row["host_path"]
        container_root = host_to_container(settings, host_path)
        if not os.path.isdir(container_root):
            return await _fail(db, folder_id, f"目录不存在或未挂载：{host_path}")

        files = await asyncio.to_thread(_walk, container_root, settings.max_scan_files, prog)

        cur = await db.execute("SELECT COUNT(*) AS c FROM videos WHERE folder_id=? AND missing=0", (folder_id,))
        existing = (await cur.fetchone())["c"]
        if existing > 0 and not files:
            return await _fail(db, folder_id, "扫描结果为空，已中止以保护现有索引")

        prog["phase"] = "indexing"
        prog["total"] = len(files)
        now = time.time()
        seen: set[str] = set()
        added = updated = 0
        for idx, (full, size, mtime) in enumerate(files, 1):
            rel = os.path.relpath(full, container_root)
            if rel.startswith(".."):
                continue
            hpath = container_to_host(settings, full)
            seen.add(hpath)
            cur = await db.execute("SELECT id, size, mtime FROM videos WHERE host_path=?", (hpath,))
            row = await cur.fetchone()
            if row is None:
                await db.execute(
                    "INSERT INTO videos (folder_id, rel_path, host_path, size, mtime, title, added_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?)",
                    (folder_id, rel, hpath, size, mtime, clean_title(os.path.basename(full)), now, now),
                )
                added += 1
            elif row["size"] != size or abs(row["mtime"] - mtime) > 1e-6:
                await db.execute(
                    "UPDATE videos SET size=?, mtime=?, missing=0, probed=0, updated_at=? WHERE id=?",
                    (size, mtime, now, row["id"]),
                )
                updated += 1
            else:
                await db.execute("UPDATE videos SET missing=0 WHERE id=? AND missing=1", (row["id"],))
            prog["added"], prog["updated"], prog["processed"] = added, updated, idx

        removed = 0
        cur = await db.execute("SELECT id, host_path FROM videos WHERE folder_id=? AND missing=0", (folder_id,))
        for row in await cur.fetchall():
            if row["host_path"] not in seen:
                await db.execute("UPDATE videos SET missing=1, updated_at=? WHERE id=?", (now, row["id"]))
                removed += 1

        await db.execute(
            "UPDATE folders SET last_scan_at=?, last_scan_error=NULL,"
            " last_found=?, last_added=?, last_updated=?, last_removed=? WHERE id=?",
            (now, len(files), added, updated, removed, folder_id),
        )
        await db.commit()
        result = {"state": "done", "found": len(files), "added": added, "updated": updated,
                  "removed": removed, "finished_at": time.time(),
                  "elapsed": round(time.time() - prog["started_at"], 2)}
        _progress[folder_id] = result
        log.info("scan %s found=%s added=%s updated=%s removed=%s", host_path, len(files), added, updated, removed)
        return result


async def _fail(db: aiosqlite.Connection, folder_id: int, msg: str) -> dict:
    _progress[folder_id] = {"state": "error", "error": msg}
    await db.execute("UPDATE folders SET last_scan_error=? WHERE id=?", (msg, folder_id))
    await db.commit()
    log.warning("scan folder %s: %s", folder_id, msg)
    return _progress[folder_id]
