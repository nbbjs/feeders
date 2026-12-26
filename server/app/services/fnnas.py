"""fnOS open API bridge: query folders authorized to this app.

Calls POST http://localhost/api/v1/trimapp through the host unix socket with
the per-process TRIM_API_TOKEN.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

from ..config import Settings

log = logging.getLogger("feeders.fnnas")


def _load_token(settings: Settings) -> str | None:
    token = settings.api_token or os.environ.get("TRIM_API_TOKEN")
    if token:
        return token
    try:
        return (settings.data_dir / "trim_api_token").read_text("utf-8").strip() or None
    except OSError:
        return None


async def _call(settings: Settings, req: str, data: dict) -> dict | None:
    token = _load_token(settings)
    if not token:
        log.warning("trim api %s: 缺少 TRIM_API_TOKEN（未注入到后端进程）", req)
        return None
    if not os.path.exists(settings.api_socket):
        log.warning("trim api %s: 授权 socket 不存在 %s", req, settings.api_socket)
        return None
    body = json.dumps(
        {"reqId": str(int(asyncio.get_event_loop().time() * 1000)), "req": req, "appName": settings.app_name, "data": data}
    ).encode()
    request = (
        b"POST /api/v1/trimapp HTTP/1.1\r\n"
        b"Host: localhost\r\n"
        b"Content-Type: application/json\r\n"
        b"Connection: close\r\n"
        + f"Content-Length: {len(body)}\r\n".encode()
        + f"Authorization: Bearer {token}\r\n\r\n".encode()
        + body
    )
    try:
        reader, writer = await asyncio.open_unix_connection(settings.api_socket, limit=1 << 20)
        writer.write(request)
        await writer.drain()
        raw = await asyncio.wait_for(reader.read(), timeout=10)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
    except Exception as exc:  # noqa: BLE001
        log.warning("trim api %s failed: %s", req, exc)
        return None
    try:
        head, _, payload = raw.partition(b"\r\n\r\n")
        text = payload.decode("utf-8", "replace")
        if "transfer-encoding: chunked" in head.decode("latin-1").lower():
            text = _dechunk(text)
        return json.loads(text)
    except Exception as exc:  # noqa: BLE001
        log.warning("trim api %s bad response: %s", req, exc)
        return None


def _dechunk(text: str) -> str:
    out = []
    while text:
        line, _, rest = text.partition("\r\n")
        try:
            size = int(line.split(";")[0], 16)
        except ValueError:
            break
        if size == 0:
            break
        out.append(rest[:size])
        text = rest[size + 2:]
    return "".join(out)


async def shared_accessible_folders(settings: Settings) -> list[str] | None:
    """Return admin-authorized folder list.

    None  := 接口不可用（无 token / socket 缺失 / 调用异常 / code!=0），上层放行
    list  := 接口可用，元素为已授权目录前缀（可能为空列表）
    """
    resp = await _call(settings, "trim.file.getSharedAccessibleFolders", {})
    if not resp:
        return None
    if resp.get("code") != 0:
        log.warning("shared accessible folders: code=%s msg=%s", resp.get("code"), resp.get("msg"))
        return None
    paths = (resp.get("data") or {}).get("paths")
    if isinstance(paths, list):
        result = [str(p) for p in paths]
        log.info("shared accessible folders: %d", len(result))
        return result
    log.warning("shared accessible folders: unexpected payload shape: %s", resp)
    return []
