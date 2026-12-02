"""Compile the small Windows launcher and make its app icon."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from lib.paths import REPO_ROOT


def create_icon(path: Path) -> None:
    image = Image.new("RGBA", (256, 256))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8, 8, 248, 248), radius=47, fill="#d8fb79")
    draw.polygon(((65, 105), (184, 74), (194, 110), (72, 141)), fill="#172211")
    draw.line((94, 97, 112, 127), fill="#d8fb79", width=12)
    draw.line((138, 87, 156, 115), fill="#d8fb79", width=12)
    draw.rounded_rectangle((64, 131, 195, 198), radius=11, fill="#172211")
    draw.line((104, 165, 154, 165), fill="#d8fb79", width=9)
    image.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def build() -> None:
    sources = Path(__file__).resolve().parent
    icon = sources / "ui" / "workshop.ico"
    create_icon(icon)
    framework = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Microsoft.NET" / "Framework64" / "v4.0.30319"
    subprocess.run([
        str(framework / "csc.exe"), "/nologo", "/target:winexe", "/optimize+",
        "/codepage:65001", "/reference:System.Windows.Forms.dll", f"/win32icon:{icon}",
        f"/out:{REPO_ROOT / 'Xuong Dung Phim.exe'}", str(sources / "Launcher.cs"),
    ], check=True, cwd=REPO_ROOT)


if __name__ == "__main__":
    build()
