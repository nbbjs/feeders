from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .config import get_settings
from .db import init_db
from .routers import auth as auth_router
from .routers import folders as folders_router
from .routers import settings as settings_router
from .routers import videos as videos_router
from .services.worker import probe_loop
from .services.thumbs import sprite_worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

settings = get_settings()
settings.ensure_dirs()


@asynccontextmanager
async def lifespan(_app):
    from . import auth as _auth
    _auth.apply_pending_password(settings.auth_path)
    await init_db(settings.db_path)
    probe_task = asyncio.create_task(probe_loop(settings, settings.db_path))
    sprite_task = asyncio.create_task(sprite_worker(settings, settings.db_path))
    try:
        yield
    finally:
        probe_task.cancel()
        sprite_task.cancel()


app = FastAPI(title="Feeders", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


class PrefixStripMiddleware:
    """Gateway forwards /app/feeders/... without stripping; normalize to /..."""

    def __init__(self, app, prefix: str):
        self.app = app
        self.prefix = prefix.rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] in ("http", "websocket") and self.prefix:
            path = scope.get("path") or ""
            if path == self.prefix or path.startswith(self.prefix + "/"):
                new_path = path[len(self.prefix):] or "/"
                scope = dict(scope)
                scope["path"] = new_path
                raw = scope.get("raw_path")
                if raw:
                    scope["raw_path"] = raw[len(self.prefix):]
        await self.app(scope, receive, send)


class HtmlNoCacheMiddleware:
    """index.html 一律不缓存：避免 WebView / 浏览器拿旧 HTML 跑已不存在的旧 JS。"""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path") or "/"
        if path.endswith("/") or path.endswith(".html"):
            async def send_wrapper(message):
                if message["type"] == "http.response.start":
                    headers = [(k, v) for k, v in message.get("headers", []) if k.lower() != b"cache-control"]
                    headers.append((b"cache-control", b"no-store, must-revalidate"))
                    headers.append((b"pragma", b"no-cache"))
                    message = {**message, "headers": headers}
                await send(message)
            return await self.app(scope, receive, send_wrapper)
        return await self.app(scope, receive, send)


class PrefixTrailingSlashMiddleware:
    """飞牛统一网关的入口是 /app/feeders（无尾斜杠），index.html 里是相对路径
    ./assets/... —— 浏览器会解析成 /app/assets/... → 404 白屏。
    所以无尾斜杠时 307 到 /app/feeders/。"""

    def __init__(self, app, prefix: str = ""):
        self.app = app
        self.prefix = prefix.rstrip("/")

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and self.prefix and (scope.get("path") or "") == self.prefix:
            qs = (scope.get("query_string") or b"").decode()
            loc = self.prefix + "/" + (("?" + qs) if qs else "")
            await send({"type": "http.response.start", "status": 307,
                        "headers": [(b"location", loc.encode()), (b"content-length", b"0")]})
            await send({"type": "http.response.body", "body": b""})
            return
        await self.app(scope, receive, send)


app.add_middleware(PrefixStripMiddleware, prefix=settings.gateway_prefix)
app.add_middleware(HtmlNoCacheMiddleware)
app.add_middleware(PrefixTrailingSlashMiddleware, prefix=settings.gateway_prefix)


@app.get("/api/health")
async def health():
    return {"ok": True, "version": "0.1.7"}


@app.get("/api/config")
async def config():
    return {
        "version": "0.1.7",
        "gateway_prefix": settings.gateway_prefix,
        "transcode_default": False,
        "media_prefix": settings.media_prefix,
    }


app.include_router(auth_router.router)
app.include_router(folders_router.router)
app.include_router(videos_router.router)
app.include_router(settings_router.router)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if STATIC_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
