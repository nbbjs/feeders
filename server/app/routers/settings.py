from __future__ import annotations

import shutil

import aiosqlite
from fastapi import APIRouter, Depends

from ..config import Settings, get_settings
from ..deps import get_db, require_auth

router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_auth)])

DEFAULTS: dict[str, str] = {
    "transcode_enabled": "0",
    "transcode_quality": "720p",
    "transcode_encoder": "auto",
    "auto_next": "1",
    "default_speed": "1.0",
    "show_sprite": "0",
    "resume_enabled": "1",
    "shuffle_play": "0",
    "restart_on_revisit": "0",
}
ALLOWED = set(DEFAULTS)


@router.get("")
async def get_all(db: aiosqlite.Connection = Depends(get_db)):
    cur = await db.execute("SELECT key, value FROM settings")
    stored = {r["key"]: r["value"] for r in await cur.fetchall()}
    out = dict(DEFAULTS)
    out.update({k: v for k, v in stored.items() if k in ALLOWED})
    return out


@router.put("")
async def put_all(body: dict[str, str | bool | int | float], db: aiosqlite.Connection = Depends(get_db)):
    for k, v in body.items():
        if k not in ALLOWED:
            continue
        if isinstance(v, bool):
            v = "1" if v else "0"
        await db.execute(
            "INSERT INTO settings (key, value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (k, str(v)),
        )
    await db.commit()
    return await get_all(db)


@router.get("/gpu")
async def gpu_status():
    """返回核显(VAAPI)是否可用；未检测过则现场跑一次自检。"""
    from ..services import transcode
    available = await transcode.detect_gpu()
    return {"detected": True, "available": available}


@router.get("/cache")
async def cache_stats(settings: Settings = Depends(get_settings)):
    def size_of(p):
        total = 0
        if p.exists():
            for f in p.rglob("*"):
                if f.is_file():
                    try:
                        total += f.stat().st_size
                    except OSError:
                        pass
        return total
    return {
        "thumb": size_of(settings.thumb_dir),
        "sprite": size_of(settings.sprite_dir),
        "cache": size_of(settings.cache_dir),
    }


@router.post("/cache/clear")
async def cache_clear(settings: Settings = Depends(get_settings)):
    for d in (settings.thumb_dir, settings.sprite_dir, settings.cache_dir):
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
    return {"ok": True}
