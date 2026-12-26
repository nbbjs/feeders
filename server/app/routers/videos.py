from __future__ import annotations

import os
import time

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel

from ..config import Settings, get_settings
from ..deps import get_db, require_auth
from ..paths import host_to_container
from ..services import transcode
from ..services.compat import classify
from ..services.thumbs import ensure_thumb, schedule_sprite, sprite_paths, thumb_path

router = APIRouter(prefix="/api/videos", tags=["videos"], dependencies=[Depends(require_auth)])

MIME = {".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
        ".mkv": "video/x-matroska", ".ogv": "video/ogg", ".ogg": "video/ogg",
        ".ts": "video/mp2t", ".avi": "video/x-msvideo"}


def _row_video(r: aiosqlite.Row) -> dict:
    d = dict(r)
    d["favorite"] = bool(d.pop("favorite", 0))
    return d


async def _settings_map(db: aiosqlite.Connection) -> dict[str, str]:
    cur = await db.execute("SELECT key, value FROM settings")
    return {r["key"]: r["value"] for r in await cur.fetchall()}


def _needs_transcode(row: aiosqlite.Row) -> bool:
    return classify(row["vcodec"], row["acodec"], row["container"]) == "transcode"


@router.get("")
async def list_videos(
    folder_id: int | None = None,
    q: str | None = None,
    favorite: bool = False,
    sort: str = "added",
    limit: int = Query(50, ge=1, le=100000),
    offset: int = Query(0, ge=0),
    seed: int | None = None,
    db: aiosqlite.Connection = Depends(get_db),
):
    where = ["v.missing=0"]
    args: list = []
    if folder_id is not None:
        where.append("v.folder_id=?")
        args.append(folder_id)
    if q:
        where.append("(v.title LIKE ? OR v.rel_path LIKE ?)")
        args += [f"%{q}%", f"%{q}%"]
    if favorite:
        where.append("f.video_id IS NOT NULL")
    order = "v.added_at DESC, v.id DESC"
    if sort == "name":
        order = "v.title COLLATE NOCASE ASC, v.id ASC"
    elif sort == "recent":
        order = "COALESCE(p.updated_at,0) DESC, v.id DESC"
    elif sort == "random":
        # 稳定洗牌：同一 seed 翻页顺序一致，前端分批加载不会重复/漏条
        order = f"((v.id * {int(seed or 1) * 2654435761}) % 1000003) ASC, v.id ASC"
    sql = (
        "SELECT v.id, v.folder_id, v.rel_path, v.title, v.duration, v.width, v.height, v.vcodec, v.acodec,"
        " v.container, v.size, v.probed, v.added_at,"
        " CASE WHEN f.video_id IS NULL THEN 0 ELSE 1 END AS favorite,"
        " COALESCE(p.position,0) AS position"
        " FROM videos v LEFT JOIN favorites f ON f.video_id=v.id LEFT JOIN progress p ON p.video_id=v.id"
        f" WHERE {' AND '.join(where)} ORDER BY {order} LIMIT ? OFFSET ?"
    )
    cur = await db.execute(sql, (*args, limit, offset))
    out = []
    for r in await cur.fetchall():
        d = _row_video(r)
        d["needs_transcode"] = _needs_transcode(r)
        out.append(d)
    return out


@router.get("/stats")
async def video_stats(db: aiosqlite.Connection = Depends(get_db)):
    """仪表盘统计：总数/总时长/总占用/收藏数/分辨率分布。"""
    cur = await db.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(duration),0) AS dur, COALESCE(SUM(size),0) AS size"
        " FROM videos WHERE missing=0"
    )
    row = await cur.fetchone()
    cur = await db.execute(
        "SELECT v.width AS w, v.height AS h, COUNT(*) AS c FROM videos v WHERE v.missing=0"
        " GROUP BY v.width, v.height"
    )
    buckets = {"1080p 及以上": 0, "720p": 0, "480p": 0, "低于 480p": 0, "未知": 0}
    for r in await cur.fetchall():
        w, h = r["w"] or 0, r["h"] or 0
        if not w or not h:
            buckets["未知"] += r["c"]
            continue
        short = min(w, h)
        if short >= 1080:
            buckets["1080p 及以上"] += r["c"]
        elif short >= 720:
            buckets["720p"] += r["c"]
        elif short >= 480:
            buckets["480p"] += r["c"]
        else:
            buckets["低于 480p"] += r["c"]
    cur = await db.execute("SELECT COUNT(*) AS n FROM favorites f JOIN videos v ON v.id=f.video_id WHERE v.missing=0")
    fav = (await cur.fetchone())["n"]
    cur = await db.execute("SELECT COUNT(*) AS n FROM folders")
    folders = (await cur.fetchone())["n"]
    return {
        "total": row["n"], "duration": row["dur"], "size": row["size"],
        "favorites": fav, "folders": folders,
        "resolutions": [{"label": k, "count": v} for k, v in buckets.items() if v],
    }


@router.get("/{vid}")
async def get_video(vid: int, db: aiosqlite.Connection = Depends(get_db)):
    cur = await db.execute(
        "SELECT v.*, CASE WHEN f.video_id IS NULL THEN 0 ELSE 1 END AS favorite,"
        " COALESCE(p.position,0) AS position"
        " FROM videos v LEFT JOIN favorites f ON f.video_id=v.id LEFT JOIN progress p ON p.video_id=v.id"
        " WHERE v.id=?",
        (vid,),
    )
    row = await cur.fetchone()
    if not row:
        raise HTTPException(404, "视频不存在")
    d = _row_video(row)
    d.pop("host_path", None)
    d["needs_transcode"] = _needs_transcode(row)
    return d


class ProgressBody(BaseModel):
    position: float
    duration: float | None = None


@router.post("/{vid}/favorite")
async def toggle_favorite(vid: int, db: aiosqlite.Connection = Depends(get_db)):
    cur = await db.execute("SELECT 1 FROM favorites WHERE video_id=?", (vid,))
    if await cur.fetchone():
        await db.execute("DELETE FROM favorites WHERE video_id=?", (vid,))
        state = False
    else:
        await db.execute("INSERT INTO favorites (video_id, created_at) VALUES (?,?)", (vid, time.time()))
        state = True
    await db.commit()
    return {"favorite": state}


@router.post("/{vid}/progress")
async def save_progress(vid: int, body: ProgressBody, db: aiosqlite.Connection = Depends(get_db)):
    await db.execute(
        "INSERT INTO progress (video_id, position, duration, updated_at) VALUES (?,?,?,?)"
        " ON CONFLICT(video_id) DO UPDATE SET position=excluded.position, duration=excluded.duration, updated_at=excluded.updated_at",
        (vid, max(0.0, body.position), body.duration, time.time()),
    )
    await db.commit()
    return {"ok": True}


async def _video_or_404(db: aiosqlite.Connection, vid: int) -> aiosqlite.Row:
    cur = await db.execute("SELECT * FROM videos WHERE id=? AND missing=0", (vid,))
    row = await cur.fetchone()
    if not row:
        raise HTTPException(404, "视频不存在")
    return row


@router.get("/{vid}/stream")
async def stream(vid: int, request: Request, db: aiosqlite.Connection = Depends(get_db),
                 settings: Settings = Depends(get_settings)):
    row = await _video_or_404(db, vid)
    path = host_to_container(settings, row["host_path"])
    if not os.path.isfile(path):
        raise HTTPException(404, "文件不存在")
    size = os.path.getsize(path)
    mime = MIME.get(os.path.splitext(path)[1].lower(), "application/octet-stream")
    start, end = 0, size - 1
    status_code = 200
    rng = request.headers.get("range")
    if rng and rng.startswith("bytes="):
        part = rng[6:].split(",")[0].strip()
        try:
            if part.startswith("-"):
                length = int(part[1:])
                start = max(0, size - length)
            else:
                a, _, b = part.partition("-")
                start = int(a) if a else 0
                end = int(b) if b else size - 1
        except ValueError:
            start, end = 0, size - 1
        else:
            end = min(end, size - 1)
            if start > end or start >= size:
                return StreamingResponse(iter(()), status_code=416,
                                         headers={"Content-Range": f"bytes */{size}"})
            status_code = 206
    length = end - start + 1
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
        "Content-Range": f"bytes {start}-{end}/{size}",
        "Cache-Control": "private, max-age=0",
        "X-Accel-Buffering": "no",
    }
    if status_code == 206 or request.method == "HEAD":
        return StreamingResponse(_file_iter(path, start, length), status_code=status_code,
                                 media_type=mime, headers=headers)
    return StreamingResponse(_file_iter(path, start, length), status_code=status_code,
                             media_type=mime, headers=headers)


async def _file_iter(path: str, start: int, length: int, chunk: int = 256 * 1024):
    import asyncio

    def _open():
        f = open(path, "rb")
        f.seek(start)
        return f

    f = await asyncio.to_thread(_open)
    try:
        remaining = length
        while remaining > 0:
            data = await asyncio.to_thread(f.read, min(chunk, remaining))
            if not data:
                break
            remaining -= len(data)
            yield data
    finally:
        await asyncio.to_thread(f.close)


@router.get("/{vid}/playback")
async def playback(vid: int, db: aiosqlite.Connection = Depends(get_db),
                   settings: Settings = Depends(get_settings)):
    row = await _video_or_404(db, vid)
    smap = await _settings_map(db)
    enabled = smap.get("transcode_enabled", "0") == "1"
    quality = smap.get("transcode_quality", "720p")
    encoder = smap.get("transcode_encoder", "auto")
    kind = classify(row["vcodec"], row["acodec"], row["container"])
    if kind == "direct":
        return {"mode": "direct", "ready": True}
    if not enabled:
        return {"mode": "disabled", "ready": False, "reason": "浏览器可能不支持该编码，转码开关未开启"}
    res = await transcode.ensure(settings, row, quality, encoder)
    return {"mode": res["state"], "ready": res["ready"], "reason": res.get("reason")}


@router.get("/{vid}/transcode")
async def transcode_stream(vid: int, db: aiosqlite.Connection = Depends(get_db),
                           settings: Settings = Depends(get_settings)):
    row = await _video_or_404(db, vid)
    smap = await _settings_map(db)
    if smap.get("transcode_enabled", "0") != "1":
        raise HTTPException(400, "转码未开启")
    quality = smap.get("transcode_quality", "720p")
    encoder = smap.get("transcode_encoder", "auto")
    res = await transcode.ensure(settings, row, quality, encoder)
    if not res["ready"]:
        return JSONResponse({"state": res["state"], "reason": res.get("reason")}, status_code=202)
    return FileResponse(res["mp4"], media_type="video/mp4",
                        headers={"Cache-Control": "private, max-age=86400", "X-Accel-Buffering": "no"})


@router.get("/{vid}/thumb")
async def thumb(vid: int, db: aiosqlite.Connection = Depends(get_db), settings: Settings = Depends(get_settings)):
    row = await _video_or_404(db, vid)
    dst = thumb_path(settings, vid)
    if not dst.exists():
        src = host_to_container(settings, row["host_path"])
        await ensure_thumb(settings, vid, src, row["duration"])
    if not dst.exists():
        raise HTTPException(404, "暂无缩略图")
    return FileResponse(dst, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/{vid}/sprite")
async def sprite(vid: int, db: aiosqlite.Connection = Depends(get_db), settings: Settings = Depends(get_settings)):
    await _video_or_404(db, vid)
    img, meta = sprite_paths(settings, vid)
    if not img.exists():
        # 不要在这里同步抽帧：ffmpeg 跑十几秒会把连接和 CPU 一起占死，
        # 丢给后台队列，本次直接 404（前端稍后重试 / 继续播放不受影响）。
        schedule_sprite(vid)
        return JSONResponse({"detail": "进度预览图生成中"}, status_code=404,
                            headers={"Cache-Control": "no-store"})
    return FileResponse(img, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/{vid}/sprite.json")
async def sprite_meta(vid: int, db: aiosqlite.Connection = Depends(get_db),
                      settings: Settings = Depends(get_settings)):
    await _video_or_404(db, vid)
    img, meta = sprite_paths(settings, vid)
    if not meta.exists():
        schedule_sprite(vid)
        return JSONResponse({"detail": "进度预览图生成中"}, status_code=404,
                            headers={"Cache-Control": "no-store"})
    return FileResponse(meta, media_type="application/json",
                        headers={"Cache-Control": "public, max-age=86400"})
