"""Run the workshop server.

    python -m workshop serve [--host 127.0.0.1] [--port 8767]

XDP_HOST / XDP_PORT override the defaults. Use XDP_HOST=0.0.0.0 on a server together with
XDP_PASSWORD (see workshop/auth.py) or reach it only through an SSH tunnel.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys

from lib.paths import REPO_ROOT


def configure_runtime() -> None:
    runtime = REPO_ROOT / ".runtime"
    ffmpeg_bin = runtime / "ffmpeg-9.1-essentials_build" / "bin"
    bundled = [
        ffmpeg_bin,
        runtime / "bin",
        REPO_ROOT / "node_modules" / ".bin",
    ]
    original = os.environ.get("PATH", "").split(os.pathsep)
    priority = [str(path) for path in bundled if path.is_dir()]
    os.environ["PATH"] = os.pathsep.join(dict.fromkeys([*priority, *original]))
    for program in ("ffmpeg", "ffprobe"):
        for name in (program, f"{program}.exe"):
            if (binary := ffmpeg_bin / name).is_file():
                os.environ.setdefault(f"HYPERFRAMES_{program.upper()}_PATH", str(binary))
    if node := shutil.which("node"):
        os.environ["XDP_NODE_EXE"] = node
    os.environ["XDP_PYTHON_EXE"] = sys.executable
    for modules in (runtime / "hyperframes" / "node_modules", REPO_ROOT / "node_modules"):
        local_hyperframes = modules / "hyperframes" / "bin" / "hyperframes.mjs"
        if local_hyperframes.is_file():
            os.environ.setdefault("XDP_HYPERFRAMES_CLI", str(local_hyperframes))
            break
    if browser := app_browser():
        os.environ.setdefault("HYPERFRAMES_BROWSER_PATH", browser)
    os.environ.setdefault("HYPERFRAMES_CHROME_SANDBOX", "1")
    if (runtime / "npm" / "package").is_dir():
        os.environ.setdefault("NPM_CONFIG_CACHE", str(runtime / "npm-cache"))


def app_browser() -> str | None:
    """Chrome/Edge path handed to Remotion on Windows (full_tools uses it for video_compose).

    On Linux this returns None and Remotion uses its own headless browser, as before.
    """
    if os.name != "nt":
        return None
    from pathlib import Path
    candidates = []
    for env in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if root := os.environ.get(env):
            candidates.append(Path(root) / "Google" / "Chrome" / "Application" / "chrome.exe")
            candidates.append(Path(root) / "Microsoft" / "Edge" / "Application" / "msedge.exe")
    return shutil.which("chrome") or shutil.which("msedge") or next((str(p) for p in candidates if p.is_file()), None)


def main() -> int:
    parser = argparse.ArgumentParser(prog="workshop")
    parser.add_argument("command", nargs="?", choices=["serve"], default="serve")
    parser.add_argument("--host", default=os.environ.get("XDP_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("XDP_PORT", "8767")))
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"} and not os.environ.get("XDP_PASSWORD"):
        print("Cảnh báo: đang mở ra mạng mà chưa đặt XDP_PASSWORD. Ai vào được địa chỉ này đều dùng được key của bạn.",
              file=sys.stderr)
    configure_runtime()
    import uvicorn
    from workshop.application import create_app
    uvicorn.run(create_app(), host=args.host, port=args.port, access_log=False, log_config=None,
                proxy_headers=True, forwarded_allow_ips="127.0.0.1")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
