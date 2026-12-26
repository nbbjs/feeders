"""Browser-native playback compatibility classification.

判定某视频是否需要后端转码兜底。规则保守：只认 Chromium WebView 原生
稳定可解码的音视频编码；其余交给 ffmpeg 转成 H.264/AAC mp4。
"""
from __future__ import annotations

# 原生可直出的视频编码
DIRECT_VIDEO = {"h264", "vp8", "vp9"}
# 原生可直出的音频编码
DIRECT_AUDIO = {"aac", "mp3", "opus", "vorbis", "flac", "alac"}

# 明确需要转码的容器（扫描阶段已跳过 avi/ts/flv/wmv 等，这里兜底）
TRANSCODE_CONTAINERS = {"avi", "flv", "wmv", "mpg", "mpeg", "m2ts", "mts", "rm", "rmvb"}


def classify(vcodec: str | None, acodec: str | None, container: str | None) -> str:
    """Return "direct" when the browser can play it natively, else "transcode"."""
    v = (vcodec or "").lower()
    a = (acodec or "").lower()
    c = (container or "").lower()

    if any(ext in c for ext in TRANSCODE_CONTAINERS):
        return "transcode"
    # 未知或不被原生支持的视频编码一律转码（保守，避免黑屏）
    if not v or v not in DIRECT_VIDEO:
        return "transcode"
    if a and a not in DIRECT_AUDIO:
        return "transcode"
    return "direct"
