from __future__ import annotations

import asyncio
import json
import logging

log = logging.getLogger("feeders.probe")


async def ffprobe(path: str, timeout: int = 30) -> dict | None:
    cmd = [
        "ffprobe", "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", path,
    ]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except (asyncio.TimeoutError, FileNotFoundError) as exc:
        log.warning("ffprobe failed for %s: %s", path, exc)
        return None
    if proc.returncode != 0:
        log.warning("ffprobe rc=%s %s: %s", proc.returncode, path, err.decode("utf-8", "replace")[:300])
        return None
    try:
        data = json.loads(out.decode("utf-8", "replace"))
    except Exception:
        return None
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    duration = None
    for cand in (fmt.get("duration"), (v or {}).get("duration")):
        try:
            duration = float(cand)
            break
        except (TypeError, ValueError):
            continue
    return {
        "duration": duration,
        "width": (v or {}).get("width"),
        "height": (v or {}).get("height"),
        "vcodec": (v or {}).get("codec_name"),
        "acodec": (a or {}).get("codec_name"),
        "container": fmt.get("format_name"),
    }
