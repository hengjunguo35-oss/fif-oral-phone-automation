"""Minimal ADB wire client for the already-running local ADB server.

This intentionally talks to the existing server on 127.0.0.1:5037 so it does
not start/restart the user's ADB service or require platform-tools binaries.
"""

from __future__ import annotations

import argparse
import base64
import os
import shlex
import socket
import sys
import time
from pathlib import Path


HOST = "127.0.0.1"
PORT = 5037
DEFAULT_SERIAL = ""


def _recv_exact(sock: socket.socket, count: int) -> bytes:
    chunks = []
    remaining = count
    while remaining:
        chunk = sock.recv(remaining)
        if not chunk:
            raise EOFError("ADB connection closed")
        chunks.append(chunk)
        remaining -= len(chunk)
    return b"".join(chunks)


def _request(sock: socket.socket, payload: str) -> None:
    encoded = payload.encode("utf-8")
    sock.sendall(f"{len(encoded):04x}".encode("ascii") + encoded)
    status = _recv_exact(sock, 4)
    if status != b"OKAY":
        detail = ""
        if status == b"FAIL":
            size = int(_recv_exact(sock, 4), 16)
            detail = _recv_exact(sock, size).decode("utf-8", "replace")
        raise RuntimeError(f"ADB request failed ({status!r}): {detail}")


def list_devices() -> list[tuple[str, str]]:
    with socket.create_connection((HOST, PORT), timeout=5) as sock:
        _request(sock, "host:devices")
        size = int(_recv_exact(sock, 4), 16)
        text = _recv_exact(sock, size).decode("utf-8", "replace")
    result = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 2:
            result.append((parts[0], parts[1]))
    return result


def _choose_serial() -> str:
    """Prefer FIF_SERIAL/ANDROID_SERIAL; otherwise auto-select one device."""
    explicit = os.environ.get("FIF_SERIAL") or os.environ.get("ANDROID_SERIAL")
    if explicit:
        return explicit
    try:
        online = [serial for serial, state in list_devices() if state == "device"]
    except OSError:
        return ""
    return online[0] if len(online) == 1 else ""


# Must be assigned after list_devices is defined.  With multiple phones online
# set FIF_SERIAL (or ANDROID_SERIAL) before importing this module.
DEFAULT_SERIAL = _choose_serial()


def service(serial: str, request: str, timeout: float = 30.0) -> bytes:
    if not serial:
        raise RuntimeError("No serial selected; set FIF_SERIAL to an online device from `devices`")
    with socket.create_connection((HOST, PORT), timeout=timeout) as sock:
        sock.settimeout(timeout)
        _request(sock, f"host:transport:{serial}")
        sock.sendall(f"{len(request):04x}".encode("ascii") + request.encode("utf-8"))
        status = _recv_exact(sock, 4)
        if status != b"OKAY":
            detail = ""
            if status == b"FAIL":
                size = int(_recv_exact(sock, 4), 16)
                detail = _recv_exact(sock, size).decode("utf-8", "replace")
            raise RuntimeError(f"ADB service failed ({status!r}): {detail}")
        chunks = []
        while True:
            chunk = sock.recv(1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        return b"".join(chunks)


def shell(serial: str, command: str, timeout: float = 30.0) -> bytes:
    return service(serial, "shell:" + command, timeout=timeout)


def shell_text(serial: str, command: str, timeout: float = 30.0) -> str:
    return shell(serial, command, timeout=timeout).decode("utf-8", "replace")


def screenshot(serial: str, destination: str | Path) -> Path:
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    data = service(serial, "exec:screencap -p", timeout=30)
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise RuntimeError(f"Unexpected screencap response: {data[:40]!r}")
    destination.write_bytes(data)
    return destination


def pull(serial: str, remote: str, destination: str | Path) -> Path:
    # base64 avoids PTY/CRLF and binary-stream framing concerns.
    text = shell_text(serial, f"base64 {shlex.quote(remote)}", timeout=60)
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(base64.b64decode("".join(text.split())))
    return destination


def push(serial: str, source: str | Path, remote: str) -> None:
    encoded = base64.b64encode(Path(source).read_bytes()).decode("ascii")
    # Keep each command well under typical Android binder/shell limits.
    step = 48000
    first = True
    for offset in range(0, len(encoded), step):
        chunk = encoded[offset : offset + step]
        op = ">" if first else ">>"
        code = shell_text(serial, f"printf %s {shlex.quote(chunk)} {op} {shlex.quote(remote)}")
        if code and "No such file" in code:
            raise RuntimeError(code)
        first = False
    shell_text(serial, f"base64 -d {shlex.quote(remote)} > {shlex.quote(remote + '.tmp')} && mv {shlex.quote(remote + '.tmp')} {shlex.quote(remote)}")


def dump_ui(serial: str, destination: str | Path | None = None) -> str:
    shell_text(serial, "uiautomator dump /sdcard/ui.xml >/dev/null 2>&1")
    xml = shell_text(serial, "cat /sdcard/ui.xml", timeout=20)
    if destination is not None:
        Path(destination).write_text(xml, encoding="utf-8")
    return xml


def tap(serial: str, x: int, y: int) -> None:
    shell(serial, f"input tap {int(x)} {int(y)}")


def swipe(serial: str, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 400) -> None:
    shell(serial, f"input swipe {int(x1)} {int(y1)} {int(x2)} {int(y2)} {int(duration_ms)}")


def key(serial: str, name: str) -> None:
    shell(serial, "input keyevent " + shlex.quote(str(name)))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--serial", default=DEFAULT_SERIAL)
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("devices")
    p = sub.add_parser("shell")
    p.add_argument("command")
    p = sub.add_parser("screenshot")
    p.add_argument("destination")
    p = sub.add_parser("pull")
    p.add_argument("remote")
    p.add_argument("destination")
    p = sub.add_parser("push")
    p.add_argument("source")
    p.add_argument("remote")
    p = sub.add_parser("dump-ui")
    p.add_argument("destination", nargs="?")
    p = sub.add_parser("tap")
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p = sub.add_parser("swipe")
    p.add_argument("x1", type=int)
    p.add_argument("y1", type=int)
    p.add_argument("x2", type=int)
    p.add_argument("y2", type=int)
    p.add_argument("--ms", type=int, default=400)
    p = sub.add_parser("key")
    p.add_argument("name")
    args = parser.parse_args()
    serial = args.serial

    if args.cmd == "devices":
        for item in list_devices():
            print(*item)
    elif args.cmd == "shell":
        sys.stdout.buffer.write(shell(serial, args.command))
    elif args.cmd == "screenshot":
        print(screenshot(serial, args.destination))
    elif args.cmd == "pull":
        print(pull(serial, args.remote, args.destination))
    elif args.cmd == "push":
        push(serial, args.source, args.remote)
        print("pushed", args.remote)
    elif args.cmd == "dump-ui":
        print(dump_ui(serial, args.destination))
    elif args.cmd == "tap":
        tap(serial, args.x, args.y)
    elif args.cmd == "swipe":
        swipe(serial, args.x1, args.y1, args.x2, args.y2, args.ms)
    elif args.cmd == "key":
        key(serial, args.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
