"""Background worker: probe metadata for unprobed videos (single concurrency, low priority)."""
from __future__ import annotations

import asyncio
import logging
import os
import time

import aiosqlite

from ..config import Settings
from ..paths import host_to_container
from .probe import ffprobe

log = logging.getLogger("feeders.worker")

# 探测失败的退避秒数：期间不重复 ffprobe，避免坏文件被反复探测
_BACKOFF_SECONDS = 60.0
# 内存级退避记录（重启后清空，不写库）：video_id -> 上次失败时间戳
_fail_backoff: dict[int, float] = {}


async def probe_loop(settings: Settings, db_path) -> None:
    while True:
        try:
            async with aiosqlite.connect(db_path) as db:
                db.row_factory = aiosqlite.Row
                cur = await db.execute(
                    "SELECT id, host_path FROM videos WHERE probed=0 AND missing=0"
                    " ORDER BY added_at DESC LIMIT 8"
                )
                rows = await cur.fetchall()
                now = time.time()
                # 跳过仍在退避期内的失败项，取第一个可探测的候选
                row = next(
                    (r for r in rows if now - _fail_backoff.get(r["id"], 0) >= _BACKOFF_SECONDS),
                    None,
                )
                if row is None:
                    await asyncio.sleep(3)
                    continue
                cpath = host_to_container(settings, row["host_path"])
                if not os.path.exists(cpath):
                    await db.execute("UPDATE videos SET probed=1, missing=1 WHERE id=?", (row["id"],))
                    await db.commit()
                    _fail_backoff.pop(row["id"], None)
                    continue
                info = await ffprobe(cpath, settings.probe_timeout)
                if info:
                    await db.execute(
                        "UPDATE videos SET duration=?, width=?, height=?, vcodec=?, acodec=?, container=?, probed=1 WHERE id=?",
                        (info.get("duration"), info.get("width"), info.get("height"),
                         info.get("vcodec"), info.get("acodec"), info.get("container"), row["id"]),
                    )
                    _fail_backoff.pop(row["id"], None)
                else:
                    # ffprobe 失败：保留 probed=0，记录退避时间，稍后重试
                    _fail_backoff[row["id"]] = now
                await db.commit()
                await asyncio.sleep(0.2)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("probe loop error: %s", exc)
            await asyncio.sleep(5)
