"""Container entrypoint.

Runs as root (if available) long enough to:
  1. prepare /data ownership and the gateway unix-socket proxy (needs write on /app/target)
  2. compute supplementary groups for /dev/dri (render) and the fnOS open-api socket
  3. drop privileges to the fnOS package user (TRIM_UID/TRIM_GID)
Then starts uvicorn.
"""
from __future__ import annotations

import os
import struct
import subprocess
import sys
import time

# posix_acl tag（linux/posix_acl.h：位掩码，ACL_GROUP = 0x08 而不是序号）
_ACL_GROUP = 0x08


def _gid_of(path: str) -> int | None:
    try:
        return os.stat(path).st_gid
    except OSError:
        return None


def _acl_gids(path: str) -> list[int]:
    """Read system.posix_acl_access and return named-group ACL gids.

    fnOS 给 open-api socket 放行用的是 ACL（如 group:TrimApiUsers:rw-，gid 968），
    文件本身的 st_gid 可能是 root。只按 st_gid 收集附加组会漏掉 ACL 里的组，
    降权后的进程因此连不上 socket（Permission denied）。
    """
    try:
        data = os.getxattr(path, "system.posix_acl_access")
    except OSError:
        return []
    if len(data) < 4:
        return []
    gids: list[int] = []
    # 4 字节版本头（0x0002）之后，每个条目 8 字节：le16 tag + le16 perm + le32 id
    i = 4
    while i + 8 <= len(data):
        tag, _perm, ident = struct.unpack_from("<HHI", data, i)
        if tag == _ACL_GROUP and ident != 0xFFFFFFFF:  # named group entry
            gids.append(ident)
        i += 8
    return gids


def _uid_of_var(name: str, default: int = 1000) -> int:
    try:
        return int(os.environ.get(name, "") or default)
    except ValueError:
        return default


def main() -> None:
    data_dir = os.environ.get("FEEDERS_DATA_DIR", "/data")
    port = int(os.environ.get("FEEDERS_PORT", "8388"))
    gsocket = os.environ.get("FEEDERS_GATEWAY_SOCKET", "/app/target/app.sock")

    uid = _uid_of_var("TRIM_UID", 1000)
    gid = _uid_of_var("TRIM_GID", 1000)

    if os.geteuid() == 0:
        # 1. data dir must belong to the app user
        try:
            os.makedirs(data_dir, exist_ok=True)
            os.chown(data_dir, uid, gid)
            for entry in os.listdir(data_dir):
                p = os.path.join(data_dir, entry)
                try:
                    os.chown(p, uid, gid)
                except OSError:
                    pass
        except OSError as exc:
            print(f"[entrypoint] chown data failed: {exc}", flush=True)

        # 2. gateway socket proxy (root owns /app/target, app user cannot bind there)
        if gsocket:
            target_dir = os.path.dirname(gsocket)
            try:
                os.makedirs(target_dir, exist_ok=True)
                if os.path.exists(gsocket):
                    os.unlink(gsocket)
            except OSError as exc:
                print(f"[entrypoint] prepare {gsocket} failed: {exc}", flush=True)
            env = dict(os.environ)
            env["FEEDERS_GATEWAY_SOCKET"] = gsocket
            env["FEEDERS_PORT"] = str(port)
            try:
                subprocess.Popen(
                    [sys.executable, "/app/gateway_proxy.py"],
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=sys.stdout,
                    stderr=sys.stderr,
                    start_new_session=True,
                )
            except OSError as exc:
                print(f"[entrypoint] start gateway proxy failed: {exc}", flush=True)
            # wait for socket file
            for _ in range(50):
                if os.path.exists(gsocket):
                    break
                time.sleep(0.1)

        # 3. supplementary groups + drop privileges
        groups = {gid}
        for p in ("/dev/dri/renderD128", "/dev/dri/card0",
                  os.environ.get("FEEDERS_API_SOCKET", "/var/run/trim_open_gateway_apiscope.socket")):
            g = _gid_of(p)
            if g is not None:
                groups.add(g)
            for g in _acl_gids(p):
                groups.add(g)
        try:
            os.setgroups(sorted(groups))
            os.setgid(gid)
            os.setuid(uid)
            print(f"[entrypoint] dropped to uid={uid} gid={gid} groups={sorted(groups)}", flush=True)
        except OSError as exc:
            print(f"[entrypoint] drop privileges failed: {exc}", flush=True)
    else:
        print(f"[entrypoint] already uid={os.geteuid()}, skip privilege drop", flush=True)

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=port,
        proxy_headers=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
