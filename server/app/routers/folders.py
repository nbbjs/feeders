from __future__ import annotations

import os
import time

import aiosqlite
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel

from ..config import Settings, get_settings
from ..deps import get_db, require_auth
from ..paths import container_to_host, host_to_container, is_safe_vol_path, resolve_authorized, within_any
from ..services import fnnas
from ..services.scanner import scan_folder, scan_status

router = APIRouter(prefix="/api/folders", tags=["folders"], dependencies=[Depends(require_auth)])

VOLUMES = ("vol1", "vol2", "vol3")
HIDDEN_DIRS = {"@eaDir", "#recycle", "$RECYCLE.BIN"}


class FolderBody(BaseModel):
    path: str


def _safe_container_dir(settings: Settings, host_path: str) -> str | None:
    """校验 host 路径在允许的存储卷内，返回容器路径；越界/非法返回 None。"""
    if not is_safe_vol_path(host_path):
        return None
    cpath = host_to_container(settings, host_path)
    real = os.path.realpath(cpath)
    base = os.path.realpath(settings.media_prefix)
    if real != base and not real.startswith(base.rstrip("/") + "/"):
        return None
    return cpath


def _has_sub_dir(cdir: str) -> bool:
    try:
        for name in os.listdir(cdir):
            if name.startswith(".") or name in HIDDEN_DIRS:
                continue
            if os.path.isdir(os.path.join(cdir, name)):
                return True
    except OSError:
        pass
    return False


async def _authorized(settings: Settings) -> list[str] | None:
    """Return authorized folder list.

    None  := 授权接口不可用 / 已关闭授权（放行，不做白名单校验）
    []    := 接口可用，但当前没有任何已授权目录（拦截）
    list  := 接口可用，返回已授权目录前缀
    """
    if settings.allow_local_paths:
        return None
    return await fnnas.shared_accessible_folders(settings)


@router.get("/authorized")
async def authorized(settings: Settings = Depends(get_settings)):
    paths = await _authorized(settings)
    if paths is None:
        # 授权通道不可用：不拦截，前端也不展示"无授权目录"的误导信息
        return {"blocked": False, "unavailable": True, "paths": []}
    return {"blocked": paths == [], "unavailable": False, "paths": paths}


@router.get("/browse")
async def browse(path: str = "", settings: Settings = Depends(get_settings)):
    """页面内目录浏览器。

    流程对齐「先授权、再浏览」：path 为空时只列出飞牛已授权目录（授权通道不可用
    时退回存储卷根）；之后逐级列子目录，且只允许在授权目录范围内浏览。
    """
    auth = await _authorized(settings)

    if not path:
        items = []
        if auth is None:
            for v in VOLUMES:
                c = os.path.join(settings.media_prefix, v)
                if os.path.isdir(c):
                    items.append({"name": v, "host_path": "/" + v, "has_sub": _has_sub_dir(c)})
        else:
            for p in auth:
                try:
                    c = host_to_container(settings, p)
                except ValueError:
                    continue
                if os.path.isdir(c):
                    items.append({"name": p, "host_path": p, "has_sub": _has_sub_dir(c)})
        return {"current": "", "items": items}

    if auth is not None and not within_any(path, auth):
        raise HTTPException(403, "目录未授权")

    cpath = _safe_container_dir(settings, path)
    if cpath is None or not os.path.isdir(cpath):
        raise HTTPException(400, "路径无效或不存在")
    items = []
    try:
        for name in os.listdir(cpath):
            if name.startswith(".") or name in HIDDEN_DIRS:
                continue
            cchild = os.path.join(cpath, name)
            if os.path.isdir(cchild):
                items.append({
                    "name": name,
                    "host_path": container_to_host(settings, cchild),
                    "has_sub": _has_sub_dir(cchild),
                })
    except OSError as exc:
        raise HTTPException(400, f"无法读取目录：{exc}")
    items.sort(key=lambda x: x["name"].lower())
    return {"current": path, "items": items}


@router.get("")
async def list_folders(db: aiosqlite.Connection = Depends(get_db), settings: Settings = Depends(get_settings)):
    cur = await db.execute(
        "SELECT f.id, f.host_path, f.name, f.added_at, f.last_scan_at, f.last_scan_error,"
        " f.last_found, f.last_added, f.last_updated, f.last_removed,"
        " (SELECT COUNT(*) FROM videos v WHERE v.folder_id=f.id AND v.missing=0) AS count"
        " FROM folders f ORDER BY f.id"
    )
    rows = [dict(r) for r in await cur.fetchall()]
    for r in rows:
        r["mounted"] = os.path.isdir(host_to_container(settings, r["host_path"]))
        r["scan"] = scan_status(r["id"])
        # 该目录被另一个更上层的已添加目录覆盖（视频归属上级目录，本目录只会是 0 条）
        p = r["host_path"].rstrip("/")
        r["shadowed_by"] = next(
            (x["name"] for x in rows
             if x["id"] != r["id"] and p.startswith(x["host_path"].rstrip("/") + "/")),
            None,
        )
    return rows


@router.post("")
async def add_folder(body: FolderBody, background: BackgroundTasks,
                     db: aiosqlite.Connection = Depends(get_db), settings: Settings = Depends(get_settings)):
    path = os.path.normpath(body.path.strip())
    if not path.startswith("/") or path.startswith("/.."):
        raise HTTPException(400, "路径无效")
    if not settings.allow_local_paths and not is_safe_vol_path(path):
        raise HTTPException(400, "只支持 /volN 开头的存储卷目录")
    if len([p for p in path.split("/") if p]) == 1:
        raise HTTPException(400, "请选择存储卷内的具体子目录，不能直接添加整个存储卷")
    if not settings.allow_local_paths:
        auth_paths = await _authorized(settings)
        # 只有明确拿到非空授权清单时才做前缀校验；接口不可用或暂未取到清单时放行，
        # 避免在 open API 未完全打通时把所有目录都挡在外面。
        if auth_paths:
            try:
                resolve_authorized(settings, path, auth_paths)
            except ValueError as exc:
                raise HTTPException(403, str(exc)) from exc
    cpath = host_to_container(settings, path)
    if not os.path.isdir(cpath):
        raise HTTPException(400, "目录不存在（请确认该存储卷已挂载到容器）")
    path = path.rstrip("/") or path
    cur = await db.execute("SELECT id, name, host_path FROM folders")
    existing = [dict(r) for r in await cur.fetchall()]
    for e in existing:
        ep = e["host_path"].rstrip("/")
        if ep == path:
            raise HTTPException(409, "该目录已添加")
        if path.startswith(ep + "/"):
            raise HTTPException(409, f"该目录已被「{e['name']}」包含，无需重复添加")
        if ep.startswith(path + "/"):
            raise HTTPException(409, f"其子目录「{e['name']}」已添加，请先删除该子目录")
    cur = await db.execute(
        "INSERT INTO folders (host_path, name, added_at) VALUES (?,?,?)",
        (path, os.path.basename(path) or path, time.time()),
    )
    folder_id = cur.lastrowid
    await db.commit()
    background.add_task(scan_folder, settings, folder_id, path)
    return {"id": folder_id, "host_path": path}


@router.post("/{folder_id}/scan")
async def rescan(folder_id: int, background: BackgroundTasks,
                 db: aiosqlite.Connection = Depends(get_db), settings: Settings = Depends(get_settings)):
    cur = await db.execute("SELECT host_path FROM folders WHERE id=?", (folder_id,))
    row = await cur.fetchone()
    if not row:
        raise HTTPException(404, "目录不存在")
    background.add_task(scan_folder, settings, folder_id, row["host_path"])
    return {"ok": True}


@router.get("/{folder_id}/scan-status")
async def status(folder_id: int):
    return scan_status(folder_id)


@router.delete("/{folder_id}")
async def delete_folder(folder_id: int, db: aiosqlite.Connection = Depends(get_db)):
    await db.execute("DELETE FROM folders WHERE id=?", (folder_id,))
    await db.commit()
    return {"ok": True}
