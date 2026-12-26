from __future__ import annotations

import asyncio
import datetime
import json
import logging
import os
from pathlib import Path

from ..config import Settings
from .probe import ffprobe

log = logging.getLogger("feeders.thumbs")

_locks: dict[int, asyncio.Lock] = {}
# 同时执行 ffmpeg 抽帧的并发上限（缩略图）
_semaphore = asyncio.Semaphore(2)
# 雪碧图只允许 1 个 ffmpeg 在跑，且都是后台任务，绝不能拖慢视频流
_sprite_sem = asyncio.Semaphore(1)

# 后台雪碧图队列：接口只入队不等待，避免把 HTTP 连接和 CPU 一起占死
_sprite_queue: asyncio.Queue[int] | None = None
_sprite_pending: set[int] = set()
_sprite_failed: set[int] = set()
_sprite_ready: set[int] = set()


def _lock(vid: int) -> asyncio.Lock:
    return _locks.setdefault(vid, asyncio.Lock())


def thumb_path(settings: Settings, vid: int) -> Path:
    return settings.thumb_dir / f"{vid}.jpg"


def sprite_paths(settings: Settings, vid: int) -> tuple[Path, Path]:
    return settings.sprite_dir / f"{vid}.jpg", settings.sprite_dir / f"{vid}.json"


async def _run(cmd: list[str], timeout: float) -> tuple[int, bytes]:
    # nice: 抽帧/雪碧图永远让路给播放
    proc = await asyncio.create_subprocess_exec(
        "nice", "-n", "10", *cmd,
        stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE,
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, b"timeout"
    return proc.returncode, err


async def _make_thumb(src: str, dst: Path, seek: float, timeout: int, quality: int) -> bool:
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-ss", f"{seek:.2f}", "-i", src,
        "-frames:v", "1", "-vf", "scale='min(640,iw)':-2",
        "-q:v", str(quality), str(dst),
    ]
    rc, err = await _run(cmd, timeout)
    if rc != 0 or not dst.exists() or dst.stat().st_size == 0:
        log.warning("thumb failed seek=%.1f %s rc=%s: %s", seek, src, rc, err.decode("utf-8", "replace")[:200])
        return False
    return True


async def ensure_thumb(settings: Settings, vid: int, src: str, duration: float | None) -> Path | None:
    dst = thumb_path(settings, vid)
    if dst.exists() and dst.stat().st_size > 0:
        return dst
    async with _lock(vid):
        if dst.exists() and dst.stat().st_size > 0:
            return dst
        if not os.path.exists(src):
            return None
        seeks = [3.0, 1.0, 0.0] if (duration and duration > 3) else [1.0, 0.0]
        async with _semaphore:
            for s in seeks:
                if await _make_thumb(src, dst, s, settings.thumb_timeout, settings.thumb_quality):
                    return dst
    return None


async def ensure_sprite(settings: Settings, vid: int, src: str, duration: float | None) -> tuple[Path, Path] | None:
    img, meta = sprite_paths(settings, vid)
    if img.exists() and meta.exists():
        return img, meta
    async with _lock(vid):
        if img.exists() and meta.exists():
            return img, meta
        if not os.path.exists(src):
            return None
        async with _sprite_sem:
            dur = duration
            if not dur:
                info = await ffprobe(src, settings.probe_timeout)
                dur = (info or {}).get("duration")
            if not dur or dur <= 0:
                return None
            count = min(60, max(1, int(dur // 2)))
            interval = dur / count
            cols, cell_w, cell_h = 10, 160, 90
            rows = max(1, (count + cols - 1) // cols)
            vf = (
                f"fps=1/{interval:.4f},scale={cell_w}:{cell_h}:force_original_aspect_ratio=decrease,"
                f"pad={cell_w}:{cell_h}:(ow-iw)/2:(oh-ih)/2,tile={cols}x{rows}"
            )
            # -skip_frame nokey：只解码关键帧（约 1s 出图，vs 全片解码 10~15s），
            # 顺带把 CPU 占用压到可以忽略的水平。-threads 1 避免抢多核。
            cmd = [
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-threads", "1", "-skip_frame", "nokey", "-i", src,
                "-vf", vf, "-frames:v", "1", "-q:v", "6", str(img),
            ]
            rc, err = await _run(cmd, max(45, settings.thumb_timeout))
            if rc != 0 or not img.exists():
                log.warning("sprite failed %s rc=%s: %s", src, rc, err.decode("utf-8", "replace")[:200])
                return None
            meta.write_text(json.dumps({
                "interval": interval, "cols": cols, "rows": rows,
                "cell_w": cell_w, "cell_h": cell_h, "count": count, "duration": dur,
            }), encoding="utf-8")
        return img, meta


def schedule_sprite(vid: int) -> None:
    """把某条视频的雪碧图生成丢进后台队列（幂等，不阻塞请求）。"""
    global _sprite_queue
    if vid in _sprite_pending or vid in _sprite_failed:
        return
    if _sprite_queue is None:
        _sprite_queue = asyncio.Queue()
    _sprite_pending.add(vid)
    _sprite_queue.put_nowait(vid)


def _warm_allowed(settings: Settings) -> bool:
    """批量预热窗口：夜间（sprite_warm_start ~ sprite_warm_end）+ 系统负载低。"""
    hour = datetime.datetime.now().hour
    start, end = settings.sprite_warm_start % 24, settings.sprite_warm_end % 24
    if start < end:
        in_window = start <= hour < end
    elif start > end:
        in_window = hour >= start or hour < end
    else:
        in_window = True
    if not in_window:
        return False
    try:
        load1 = os.getloadavg()[0]
    except OSError:
        return True
    return load1 <= settings.sprite_warm_load


async def sprite_worker(settings: Settings, db_path) -> None:
    """后台雪碧图流水线：前端点名的一律优先即时生成；全库预热只在夜间低负载时跑。"""
    global _sprite_queue
    import aiosqlite

    from ..paths import host_to_container

    if _sprite_queue is None:
        _sprite_queue = asyncio.Queue()
    while True:
        vid: int | None = None
        try:
            # 1) 按需队列优先：前端正在看 / 马上要看的视频，立刻生成
            while not _sprite_queue.empty():
                cand = _sprite_queue.get_nowait()
                img, meta = sprite_paths(settings, cand)
                if img.exists() and meta.exists():
                    _sprite_pending.discard(cand)
                    continue
                vid = cand
                break
            # 2) 没活且处在「夜间 + 低负载」窗口 → 全库预热一条（按 id 降序，新视频优先）
            if vid is None and _warm_allowed(settings):
                async with aiosqlite.connect(db_path) as db:
                    cur = await db.execute(
                        "SELECT id FROM videos WHERE missing=0 AND duration IS NOT NULL AND duration>0"
                        " ORDER BY id DESC"
                    )
                    rows = await cur.fetchall()
                for r in rows:
                    cand = r[0]
                    if cand in _sprite_failed or cand in _sprite_pending or cand in _sprite_ready:
                        continue
                    img, meta = sprite_paths(settings, cand)
                    if img.exists() and meta.exists():
                        _sprite_ready.add(cand)
                        continue
                    vid = cand
                    _sprite_pending.add(cand)
                    break
            # 3) 还是没活 → 等新请求（最多 30s，之后重新看预热窗口）；有请求会立刻唤醒
            if vid is None:
                try:
                    cand = await asyncio.wait_for(_sprite_queue.get(), timeout=30)
                except asyncio.TimeoutError:
                    continue
                img, meta = sprite_paths(settings, cand)
                if img.exists() and meta.exists():
                    _sprite_pending.discard(cand)
                    continue
                vid = cand
            try:
                async with aiosqlite.connect(db_path) as db:
                    db.row_factory = aiosqlite.Row
                    cur = await db.execute("SELECT host_path, duration FROM videos WHERE id=?", (vid,))
                    row = await cur.fetchone()
                if not row:
                    _sprite_failed.add(vid)
                    continue
                src = host_to_container(settings, row["host_path"])
                res = await ensure_sprite(settings, vid, src, row["duration"])
                if res:
                    _sprite_ready.add(vid)
                else:
                    _sprite_failed.add(vid)
            finally:
                _sprite_pending.discard(vid)
            # 每张之间留点喘息，别和正在播放的视频抢磁盘/CPU
            await asyncio.sleep(0.8)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.warning("sprite worker error: %s", exc)
            await asyncio.sleep(3)
