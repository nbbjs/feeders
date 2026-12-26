from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. All env vars use FEEDERS_ prefix."""

    model_config = SettingsConfigDict(env_prefix="FEEDERS_", extra="ignore")

    data_dir: Path = Path("/data")
    media_prefix: str = "/media"          # host /vol1/x -> container /media/vol1/x
    port: int = 8388
    host: str = "0.0.0.0"

    # fnOS integration
    gateway_socket: str = "/app/target/app.sock"
    gateway_prefix: str = "/app/feeders"
    api_token: str | None = None          # TRIM_API_TOKEN (never persisted)
    api_socket: str = "/var/run/trim_open_gateway_apiscope.socket"
    app_name: str = "feeders"

    # dev switch: skip fnOS authorization whitelist, allow any local dir
    allow_local_paths: bool = False

    # media
    thumb_quality: int = 4                # ffmpeg -q:v
    probe_timeout: int = 30
    thumb_timeout: int = 30
    max_scan_files: int = 500000

    # 雪碧图「批量预热」只在夜间 + 系统负载低时跑（前端点名的按需生成不受限制）
    sprite_warm_start: int = 1            # 开始小时（本地时间 0-23）
    sprite_warm_end: int = 7              # 结束小时（不含）
    sprite_warm_load: float = 1.5         # 1 分钟平均负载高于此值就不预热

    @property
    def db_path(self) -> Path:
        return self.data_dir / "feeders.db"

    @property
    def auth_path(self) -> Path:
        return self.data_dir / "auth.json"

    @property
    def thumb_dir(self) -> Path:
        return self.data_dir / "thumb"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def sprite_dir(self) -> Path:
        return self.data_dir / "sprites"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.thumb_dir, self.cache_dir, self.sprite_dir):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
