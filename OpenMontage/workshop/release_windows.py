"""Create a clean portable release containing code, runtime, and the editable Ariyana example."""

from __future__ import annotations

import argparse
import hashlib
import zipfile
from pathlib import Path

from lib.paths import REPO_ROOT

COMPRESSED = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mp3", ".woff2", ".ico", ".zip", ".7z", ".pdf"}
FFMPEG = ".runtime/ffmpeg-9.1-essentials_build"
DEMO = "projects/ngon-den-ben-song-hoai/"


def files():
    excluded = {".git", ".runtime", ".backlot", ".venv", ".venv-wan", "projects", "node_modules", "__pycache__", ".pytest_cache"}
    for path in sorted(REPO_ROOT.iterdir()):
        if path.name in excluded or (path.name.startswith(".env") and path.name != ".env.example"):
            continue
        candidates = path.rglob("*") if path.is_dir() else (path,)
        for item in candidates:
            relative = item.relative_to(REPO_ROOT)
            if item.is_file() and not set(relative.parts) & excluded and item.suffix not in {".pyc", ".pem", ".key", ".p12"}:
                yield item
    runtime = REPO_ROOT / ".runtime" / "python"
    for item in runtime.rglob("*"):
        if item.is_file() and "__pycache__" not in item.parts and item.suffix != ".pyc":
            yield item
    for relative in ("bin/ffmpeg.exe", "bin/ffprobe.exe", "LICENSE", "README.txt"):
        yield REPO_ROOT / FFMPEG / relative
    for item in (REPO_ROOT / DEMO).rglob("*"):
        if item.is_file():
            name = item.relative_to(REPO_ROOT / DEMO).as_posix()
            if name.startswith(("assets/", "renders/")) or name in {
                "project.json", "workshop.json", "artifacts/scene_plan.json", "artifacts/asset_manifest.json",
                "artifacts/edit_decisions.json",
            }:
                yield item


def release(output: Path) -> str:
    if output.resolve().is_relative_to(REPO_ROOT):
        raise ValueError("Place the release ZIP outside the repository.")
    partial = output.with_suffix(".partial.zip")
    try:
        with zipfile.ZipFile(partial, "w", allowZip64=True) as bundle:
            for item in files():
                if not item.is_file():
                    raise FileNotFoundError(item)
                relative = item.relative_to(REPO_ROOT).as_posix()
                method = zipfile.ZIP_STORED if item.suffix.lower() in COMPRESSED else zipfile.ZIP_DEFLATED
                bundle.write(item, f"Xuong Dung Phim/{relative}", compress_type=method, compresslevel=5)
        with partial.open("rb") as archive:
            digest = hashlib.file_digest(archive, "sha256").hexdigest()
        partial.replace(output)
    finally:
        partial.unlink(missing_ok=True)
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    output_path = parser.parse_args().output
    print(release(output_path))
