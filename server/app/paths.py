from __future__ import annotations

import os

from .config import Settings

# 浏览器原生（Chromium WebView）大概率可解码的容器，纳入扫描收录
VIDEO_EXTS = {".mp4", ".m4v", ".webm", ".ogv", ".ogg", ".mov", ".mkv"}
# 浏览器基本无法解码的容器，扫描阶段直接跳过，避免产生黑屏/无法播放的条目
SKIP_EXTS = {
    ".avi", ".ts", ".flv", ".wmv", ".mpg", ".mpeg", ".m2ts", ".mts",
    ".rm", ".rmvb", ".3gp", ".3g2", ".vob", ".divx", ".asf", ".f4v",
}


def host_to_container(settings: Settings, host_path: str) -> str:
    """Translate fnOS storage path (/vol1/x) to the container mount (/media/vol1/x)."""
    p = os.path.normpath(host_path)
    if p.startswith("/media/"):
        return p
    if p == "/vol" or p.startswith("/vol") and p[4:5].isdigit():
        vol, _, rest = p.partition("/")
        # /vol1 -> vol="", handled below
        parts = p.split("/")
        vol_name = parts[1]  # e.g. vol1
        if not vol_name.startswith("vol") or not vol_name[3:].isdigit():
            raise ValueError("非法路径")
        return os.path.join(settings.media_prefix, vol_name, *parts[2:])
    if settings.allow_local_paths:
        return p
    raise ValueError("仅支持 /volN 存储卷路径")


def container_to_host(settings: Settings, cpath: str) -> str:
    p = os.path.normpath(cpath)
    prefix = settings.media_prefix.rstrip("/") + "/"
    if p.startswith(prefix):
        return "/" + p[len(prefix):]
    return p


def is_safe_vol_path(path: str) -> bool:
    """Syntax check: /vol<digits>/... with no parent refs."""
    if not isinstance(path, str) or not path.startswith("/"):
        return False
    if "\x00" in path or ".." in path.split("/"):
        return False
    parts = path.split("/")
    if len(parts) < 2:
        return False
    vol = parts[1]
    return vol.startswith("vol") and vol[3:].isdigit() and path == os.path.normpath(path)


def within_any(path: str, roots: list[str]) -> bool:
    """Directory-boundary check after realpath resolution."""
    real = os.path.realpath(path)
    for root in roots:
        rr = os.path.realpath(root)
        if real == rr or real.startswith(rr.rstrip("/") + "/"):
            return True
    return False


def resolve_authorized(settings: Settings, host_path: str, authorized: list[str] | None) -> str:
    """Return container path for a user supplied host path, or raise ValueError."""
    if not is_safe_vol_path(host_path) and not settings.allow_local_paths:
        raise ValueError("非法路径")
    if authorized is not None:
        if not within_any(host_path, authorized):
            raise ValueError("目录未授权")
    cpath = host_to_container(settings, host_path)
    # symlink escape check
    if os.path.exists(cpath):
        real_host = container_to_host(settings, os.path.realpath(cpath))
        if authorized is not None and not within_any(real_host, authorized):
            raise ValueError("目录未授权")
    return cpath


def video_container_path(settings: Settings, host_path: str) -> str:
    return host_to_container(settings, host_path)


def video_host_path(settings: Settings, container_path: str) -> str:
    return container_to_host(settings, container_path)


def is_video_file(name: str) -> bool:
    # 只跳过点开头的隐藏文件；@ 开头的视频（如 @supjohnny1994=xxx.mp4）是正常视频，
    # 之前一并过滤掉导致整个目录扫出 0 条。
    if name.startswith("."):
        return False
    ext = os.path.splitext(name)[1].lower()
    if ext in SKIP_EXTS:
        return False
    return ext in VIDEO_EXTS


def clean_title(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    return stem.strip() or filename
