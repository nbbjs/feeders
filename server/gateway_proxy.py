"""Tiny root-owned UDS -> TCP proxy for the fnOS unified gateway.

fnOS forwards /app/feeders/* to /app/target/app.sock. The app process itself
runs as the unprivileged package user and cannot bind in /app/target, so this
small proxy (started by entrypoint as root) owns the socket and pipes bytes to
the app listening on 127.0.0.1:FEEDERS_PORT.
"""
from __future__ import annotations

import asyncio
import os
import signal
import sys


async def pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            data = await reader.read(65536)
            if not data:
                break
            writer.write(data)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


async def handle(client_reader, client_writer, host: str, port: int) -> None:
    try:
        up_reader, up_writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout=5)
    except Exception:
        try:
            client_writer.close()
        except Exception:
            pass
        return
    await asyncio.gather(
        pipe(client_reader, up_writer),
        pipe(up_reader, client_writer),
        return_exceptions=True,
    )


async def main() -> None:
    sock_path = os.environ.get("FEEDERS_GATEWAY_SOCKET", "/app/target/app.sock")
    host = "127.0.0.1"
    port = int(os.environ.get("FEEDERS_PORT", "8388"))

    try:
        os.unlink(sock_path)
    except FileNotFoundError:
        pass
    server = await asyncio.start_unix_server(
        lambda r, w: handle(r, w, host, port), path=sock_path, limit=1 << 20
    )
    try:
        os.chmod(sock_path, 0o666)
    except OSError:
        pass
    print(f"[gateway_proxy] listening on {sock_path} -> {host}:{port}", flush=True)

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        try:
            loop.add_signal_handler(sig, stop.set)
        except NotImplementedError:
            pass
    await stop.wait()
    server.close()
    await server.wait_closed()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sys.exit(0)
