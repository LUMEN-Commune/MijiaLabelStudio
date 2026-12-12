"""Build a portable Windows folder; leaves source and dependencies replaceable."""
from __future__ import annotations

import importlib.metadata
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent


def create_icon():
    path = ROOT / "assets"
    path.mkdir(exist_ok=True)
    image = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((0, 0, 255, 255), radius=61, fill="#12776d")
    draw.rounded_rectangle((56, 51, 200, 205), radius=14, fill="white")
    for y, end in ((100, 166), (130, 166), (161, 133)):
        draw.rounded_rectangle((90, y-5, end, y+5), radius=5, fill="#12776d")
    image.save(path/"app.ico", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])


def copy_licenses(destination):
    destination.mkdir(parents=True, exist_ok=True)
    inventory = []
    for dist in importlib.metadata.distributions():
        name = dist.metadata.get("Name", "unknown")
        if name.lower() in {"pip", "pytest", "iniconfig", "pluggy", "pygments"}:
            continue
        inventory.append(f"{name}=={dist.version}")
        for file in dist.files or []:
            # Package-relative names only; no filesystem traversal outside the
            # installed distributions' explicitly declared files.
            base = file.name.casefold()
            if (".." in file.parts or file.is_absolute() or
                    not base.startswith(("license", "copying", "notice")) or
                    file.suffix.casefold() in {".py", ".pyc"}):
                continue
            source = Path(dist.locate_file(file))
            if source.is_file() and source.stat().st_size < 5_000_000:
                target = destination/name/Path(*file.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    (destination/"DEPENDENCIES.txt").write_text("\n".join(sorted(inventory))+"\n", encoding="utf-8")


if __name__ == "__main__":
    create_icon()
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--distpath", str(ROOT/"dist"),
                    "--workpath", str(ROOT/"build"), str(ROOT/"MijiaLabelStudio.spec")], cwd=ROOT, check=True)
    release = ROOT/"dist"/"MijiaLabelStudio"
    for name in ("README.md", "SOURCE_NOTICE.txt"):
        shutil.copy2(ROOT/name, release/name)
    copy_licenses(release/"licenses")
    shutil.copytree(ROOT/"third_party", release/"licenses"/"third_party", dirs_exist_ok=True)
    shutil.copytree(ROOT/"examples", release/"示例模板", dirs_exist_ok=True)
    shutil.copytree(ROOT/"docs", release/"docs", dirs_exist_ok=True)
    print(f"Portable release: {release}")
