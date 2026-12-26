from __future__ import annotations

from typing import AsyncIterator

import aiosqlite
from fastapi import Depends, HTTPException, Request

from . import auth
from .config import Settings, get_settings
from .db import open_db


def _token_from(request: Request, query: bool = False) -> str | None:
    hdr = request.headers.get("authorization") or ""
    if hdr.lower().startswith("bearer "):
        return hdr[7:].strip()
    if query:
        return request.query_params.get("t")
    return None


async def require_auth(request: Request) -> None:
    token = _token_from(request, query=True)  # allow ?t= for <video>/<img> requests
    if not auth.check_token(token):
        raise HTTPException(status_code=401, detail="未登录")


async def get_db(settings: Settings = Depends(get_settings)) -> AsyncIterator[aiosqlite.Connection]:
    async for db in open_db(settings.db_path):
        yield db
