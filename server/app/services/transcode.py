"""On-demand transcode to a browser-compatible H.264/AAC mp4, cached on disk.

策略：转码结果落到 cache_dir/<vid>.mp4，附带 meta 记录源文件 size/mtime，
源文件变更后自动重转。并发上限 1，避免把 CPU/磁盘打满。缓存超 5G 或超 7 天清理。
编码器：优先 h264_vaapi（核显硬编），不可用或编码失败自动回退 libx264（CPU）。
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path

from ..config import Settings

log = logging.getLogger("feeders.transcode")

_semaphore = asyncio.Semaphore(1)
# vid -> {state: pending|done|failed, progress: 0..1, updated: float, reason: str}
_state: dict[int, dict] = {}

MAX_CACHE_BYTES = 5 * 1024 * 1024 * 1024
MAX_CACHE_AGE = 7 * 86400
# 各画质目标宽度
QUALITY_WIDTH = {"1080p": 1920, "720p": 1280, "480p": 854}

# GPU 自检结果：None=未检测，True/False=已验证。J4125/UHD600 走 h264_vaapi。
_gpu_available: bool | None = None


def _vaapi_device() -> str | None:
    """找可用的 VAAPI 渲染节点（/dev/dri/renderD*），找不到返回 None。"""
    try:
        nodes = sorted(Path("/dev/dri").glob("renderD*"))
    except OSError:
        return None
    return str(nodes[0]) if nodes else None


async def _probe(cmd: list[str], timeout: float) -> tuple[int, bytes]:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
    )
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, b"timeout"
    return proc.returncode, err


async def detect_gpu() -> bool:
    """实际编码 1 秒测试源，验证 h264_vaapi 可用；不通过则标记禁用 GPU。"""
    global _gpu_available
    if _gpu_available is not None:
        return _gpu_available
    dev = _vaapi_device()
    if dev is None:
        _gpu_available = False
        log.warning("未找到 /dev/dri/renderD*，GPU vaapi 不可用，转码回退 CPU libx264")
        return False
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error",
        "-vaapi_device", dev,
        "-f", "lavfi", "-i", "testsrc=duration=1:size=640x480:rate=30",
        "-vf", "format=nv12,hwupload", "-c:v", "h264_vaapi", "-f", "null", "-",
    ]
    err = b""
    try:
        rc, err = await _probe(cmd, timeout=15)
        _gpu_available = rc == 0
    except FileNotFoundError:
        _gpu_available = False
    if _gpu_available:
        log.info("GPU vaapi 自检通过（%s），转码优先使用 h264_vaapi", dev)
    else:
        log.warning("GPU vaapi 自检不可用，转码回退 CPU libx264: %s",
                    err.decode("utf-8", "replace")[:200])
    return _gpu_available


def gpu_status() -> dict:
    """GPU 自检状态：detected=是否已跑过自检，available=vaapi 是否可用。"""
    return {"detected": _gpu_available is not None, "available": bool(_gpu_available)}


def _out_mp4(settings: Settings, vid: int) -> Path:
    return settings.cache_dir / f"{vid}.mp4"


def _meta_path(settings: Settings, vid: int) -> Path:
    return settings.cache_dir / f"{vid}.json"


def _cached_matches(row, meta: dict) -> bool:
    return meta.get("size") == row["size"] and abs(meta.get("mtime", 0) - row["mtime"]) < 1e-6


async def ensure(settings: Settings, row, quality: str = "720p", encoder: str = "auto") -> dict:
    """Ensure a transcoded mp4 exists. Starts a background job when needed.

    Returns {state: done|pending|failed, ready: bool, mp4: Path|None}.
    """
    vid = row["id"]
    out = _out_mp4(settings, vid)
    meta_p = _meta_path(settings, vid)

    if out.exists() and meta_p.exists():
        try:
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            if _cached_matches(row, meta):
                _state[vid] = {"state": "done", "progress": 1, "updated": time.time()}
                return {"state": "done", "ready": True, "mp4": out}
        except (OSError, json.JSONDecodeError):
            pass

    cur = _state.get(vid)
    if cur and cur["state"] == "pending":
        return {"state": "pending", "ready": False, "mp4": None}

    # 懒加载 GPU 自检（首次需要转码时再跑，不阻塞应用启动）
    if _gpu_available is None:
        await detect_gpu()

    # 后台启动转码，不阻塞请求
    _state[vid] = {"state": "pending", "progress": 0, "updated": time.time()}
    asyncio.create_task(_run(settings, row, out, meta_p, quality, encoder))
    return {"state": "pending", "ready": False, "mp4": None}


def _encode_cmd(src: str, out: str, width: int, codec: str) -> list[str]:
    if codec == "h264_vaapi":
        dev = _vaapi_device()
        return [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            *(["-vaapi_device", dev] if dev else []),
            "-i", src,
            "-vf", f"scale='min({width},iw)':-2,format=nv12,hwupload",
            "-c:v", "h264_vaapi", "-b:v", "5M",
            "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out,
        ]
    return [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", src,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
        "-vf", f"scale='min({width},iw)':-2",
        "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out,
    ]


async def _run(settings: Settings, row, out: Path, meta_p: Path, quality: str, encoder: str) -> None:
    vid = row["id"]
    # host_path 是 /volN/...，经 host_to_container 映射到容器内可读路径
    from ..paths import host_to_container
    src = host_to_container(settings, row["host_path"])

    async with _semaphore:
        try:
            if not os.path.isfile(src):
                _state[vid] = {"state": "failed", "progress": 0, "updated": time.time(), "reason": "源文件不存在"}
                return
            width = QUALITY_WIDTH.get(quality, 1280)
            # 编码器档位：auto/gpu 优先核显；GPU 不可用或 cpu 档 → 仅 CPU。
            # vaapi 单路编码失败时，候选列表内再回退 x264。
            want_gpu = encoder != "cpu"
            if want_gpu and not _gpu_available:
                log.info("encoder=%s 但 GPU 不可用，降级 CPU 转码", encoder)
            use_gpu = want_gpu and _gpu_available is True and _vaapi_device() is not None
            codecs = ["h264_vaapi", "libx264"] if use_gpu else ["libx264"]
            ok = False
            for codec in codecs:
                if out.exists():
                    out.unlink(missing_ok=True)
                log.info("transcode start vid=%s codec=%s", vid, codec)
                rc, err = await _probe(_encode_cmd(src, str(out), width, codec), timeout=60 * 20)
                if rc == 0 and out.exists() and out.stat().st_size > 0:
                    log.info("transcode done vid=%s codec=%s size=%d", vid, codec, out.stat().st_size)
                    ok = True
                    break
                log.warning("transcode codec=%s failed vid=%s rc=%s: %s", codec, vid, rc,
                            err.decode("utf-8", "replace")[:200])
            if not ok:
                _state[vid] = {"state": "failed", "progress": 0, "updated": time.time(),
                               "reason": "ffmpeg 转码失败"}
                return
            meta_p.write_text(json.dumps({"size": row["size"], "mtime": row["mtime"]}), encoding="utf-8")
            _state[vid] = {"state": "done", "progress": 1, "updated": time.time()}
            await cleanup_cache(settings)
        except asyncio.TimeoutError:
            _state[vid] = {"state": "failed", "progress": 0, "updated": time.time(), "reason": "转码超时"}
        except Exception as exc:  # noqa: BLE001
            log.warning("transcode error vid=%s: %s", vid, exc)
            _state[vid] = {"state": "failed", "progress": 0, "updated": time.time(), "reason": str(exc)}


async def cleanup_cache(settings: Settings) -> None:
    """Drop oldest/expired cached transcodes when over quota or age."""
    d = settings.cache_dir
    if not d.is_dir():
        return
    files = [p for p in d.iterdir() if p.is_file() and p.suffix == ".mp4"]
    now = time.time()
    # 先删过期
    kept = []
    total = 0
    for p in files:
        age = now - p.stat().st_mtime
        if age > MAX_CACHE_AGE:
            p.unlink(missing_ok=True)
            meta = p.with_suffix(".json")
            meta.unlink(missing_ok=True)
        else:
            kept.append(p)
            total += p.stat().st_size
    # 超容量按最旧删除
    kept.sort(key=lambda p: p.stat().st_atime)
    while total > MAX_CACHE_BYTES and kept:
        old = kept.pop(0)
        total -= old.stat().st_size
        old.unlink(missing_ok=True)
        old.with_suffix(".json").unlink(missing_ok=True)
