from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import time
from pathlib import Path

ITERATIONS = 310_000
SESSION_TTL = 12 * 3600
MIN_PASSWORD_LEN = 6

# in-memory sessions only: token -> expiry. Restart or refresh => login again.
_sessions: dict[str, float] = {}
_attempts: dict[str, list[float]] = {}
RATE_WINDOW = 300.0
RATE_MAX = 5


def _read_auth(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text("utf-8"))
    except Exception:
        return None
    if not isinstance(data, dict) or not data.get("hash") or not data.get("salt"):
        return None
    return data


def is_configured(path: Path) -> bool:
    return _read_auth(path) is not None


def hash_password(password: str, salt: bytes | None = None) -> dict:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)
    return {"algo": "pbkdf2_sha256", "iterations": ITERATIONS, "salt": salt.hex(), "hash": digest.hex()}


def apply_pending_password(auth_path: Path) -> bool:
    """Consume one-shot password files written by fnOS lifecycle scripts.

    Lifecycle scripts run on the host without our python deps, so they drop the
    wizard password into the data dir; the container hashes it on first read.
    """
    applied = False
    for name in ("bootstrap_password", "pending_password"):
        f = auth_path.parent / name
        if not f.is_file():
            continue
        try:
            pw = f.read_text("utf-8").strip()
            if len(pw) >= MIN_PASSWORD_LEN:
                set_password(auth_path, pw)
                applied = True
        except Exception:
            pass
        finally:
            try:
                f.unlink()
            except OSError:
                pass
    return applied


def set_password(path: Path, password: str) -> None:
    if len(password) < MIN_PASSWORD_LEN:
        raise ValueError(f"密码至少 {MIN_PASSWORD_LEN} 位")
    record = hash_password(password)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record), encoding="utf-8")
    os.chmod(tmp, 0o600)
    tmp.replace(path)
    revoke_all()


def verify_password(path: Path, password: str) -> bool:
    rec = _read_auth(path)
    if not rec:
        return False
    try:
        salt = bytes.fromhex(rec["salt"])
        iterations = int(rec.get("iterations") or ITERATIONS)
        expect = str(rec["hash"])
    except Exception:
        return False
    got = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()
    return hmac.compare_digest(got, expect)


def login_allowed(ip: str) -> bool:
    now = time.time()
    bucket = [t for t in _attempts.get(ip, []) if now - t < RATE_WINDOW]
    _attempts[ip] = bucket
    return len(bucket) < RATE_MAX


def note_failed_login(ip: str) -> None:
    _attempts.setdefault(ip, []).append(time.time())


def clear_failed_login(ip: str) -> None:
    _attempts.pop(ip, None)


def create_session() -> str:
    token = secrets.token_urlsafe(32)
    _sessions[token] = time.time() + SESSION_TTL
    return token


def check_token(token: str | None) -> bool:
    if not token:
        return False
    exp = _sessions.get(token)
    if not exp:
        return False
    if exp < time.time():
        _sessions.pop(token, None)
        return False
    return True


def revoke_token(token: str | None) -> None:
    if token:
        _sessions.pop(token, None)


def revoke_all() -> None:
    _sessions.clear()
