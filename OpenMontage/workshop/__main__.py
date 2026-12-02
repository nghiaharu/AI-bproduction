"""Run the local Windows workshop or open it as an app window."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from lib.paths import REPO_ROOT
from workshop.media import CREATE_FLAGS
from workshop.vertex import home


def configure_runtime() -> None:
    runtime = REPO_ROOT / ".runtime"
    ffmpeg_bin = runtime / "ffmpeg-9.1-essentials_build" / "bin"
    bundled = [
        ffmpeg_bin,
        runtime / "bin",
        REPO_ROOT / "node_modules" / ".bin",
    ]
    if not shutil.which("node"):
        bundled.append(Path.home() / ".cache" / "codex-runtimes" / "codex-primary-runtime" / "dependencies" / "node" / "bin")
    original = os.environ.get("PATH", "").split(os.pathsep)
    priority = [str(path) for path in bundled if path.is_dir()]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([*priority, *original]))
    for program in ("ffmpeg", "ffprobe"):
        if (binary := ffmpeg_bin / f"{program}.exe").is_file():
            os.environ.setdefault(f"HYPERFRAMES_{program.upper()}_PATH", str(binary))
    if node := shutil.which("node"):
        os.environ["XDP_NODE_EXE"] = node
    os.environ["XDP_PYTHON_EXE"] = sys.executable
    if (runtime / "npm" / "package").is_dir():
        os.environ.setdefault("NPM_CONFIG_CACHE", str(runtime / "npm-cache"))


def health(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/workshop/api/health", timeout=.6) as response:
            return json.load(response).get("app") == "xuong-dung-phim"
    except (OSError, ValueError, urllib.error.URLError):
        return False


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def installation_dir() -> Path:
    identifier = hashlib.sha256(str(REPO_ROOT).lower().encode("utf-8")).hexdigest()[:16]
    dest = home() / "installations" / identifier
    dest.mkdir(parents=True, exist_ok=True)
    return dest


def existing_port(installation: Path) -> int | None:
    try:
        port = int((installation / "port").read_text(encoding="ascii"))
        if 1024 <= port <= 65535 and health(port):
            return port
    except (OSError, ValueError, OverflowError):
        pass
    return None


def ensure_server(installation: Path) -> int:
    # Keep one writer per local installation even when the launcher is double-clicked twice.
    from contextlib import contextmanager

    @contextmanager
    def instance_lock():
        with (installation / "launch.lock").open("a+b") as handle:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_LOCK, 1)
                try:
                    yield
                finally:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
                yield

    with instance_lock():
        if port := existing_port(installation):
            return port
        port = free_port()
        python = Path(sys.executable)
        console_python = python.with_name("python.exe")
        if os.name == "nt" and console_python.is_file():
            python = console_python
        logfile = installation / "server.log"
        with logfile.open("w", encoding="utf-8") as output:
            process = subprocess.Popen(
                [str(python), "-m", "workshop", "serve", "--port", str(port)],
                cwd=REPO_ROOT, stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                creationflags=CREATE_FLAGS,
            )
        for _ in range(60):
            if health(port):
                (installation / "port").write_text(str(port), encoding="ascii")
                return port
            if process.poll() is not None:
                break
            time.sleep(.2)
        raise RuntimeError(f"Không mở được Xưởng Dựng. Xem nhật ký {logfile}")


def app_browser() -> str | None:
    if os.name != "nt":
        return None
    candidates = []
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if root := os.environ.get(env):
            candidates.append(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
            candidates.append(Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    return shutil.which("chrome") or shutil.which("msedge") or next((str(p) for p in candidates if p.is_file()), None)


def open_app() -> None:
    install = installation_dir()
    port = ensure_server(install)
    url = f"http://127.0.0.1:{port}/workshop"
    browser = app_browser()
    if browser:
        subprocess.Popen(
            [browser, f"--app={url}", f"--user-data-dir={install / 'browser'}", "--no-first-run",
             "--no-default-browser-check"],
            creationflags=CREATE_FLAGS,
        )
    else:
        webbrowser.open(url)


def main() -> int:
    parser = argparse.ArgumentParser(prog="workshop")
    parser.add_argument("command", nargs="?", choices=["open", "serve"], default="open")
    parser.add_argument("--port", type=int, default=8767)
    args = parser.parse_args()
    configure_runtime()
    if args.command == "serve":
        import uvicorn
        from workshop.application import create_app
        uvicorn.run(create_app(), host="127.0.0.1", port=args.port, access_log=False, log_config=None)
        return 0
    try:
        open_app()
        return 0
    except (RuntimeError, OSError) as exc:
        if os.name == "nt" and sys.stderr is None:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(exc), "Xưởng Dựng Phim", 0x10)
        else:
            print(exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
