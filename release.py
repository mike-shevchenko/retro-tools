#!/usr/bin/env python3
"""Run tests, rebuild the fonts and the NMIFREQ disk images and collect a release."""

# Written with the help of Kimi.

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "fonts"
BACKUPS = FONTS / "BAK"
DEFAULT_SUPERDOS = Path("C:/Retro/comps/agat/selected/SUPERDOS.hfe")

# Source paths relative to the repository root, and their names in the release.
FILES = (
    ("agat_font_converter.py", "agat_font_converter.py"),
    ("apple2_disk_converter.py", "apple2_disk_converter.py"),
    ("pxfont.py", "pxfont.py"),
    ("fonts/ZX Spectrum 8x8px.ttf", "ZX.Spectrum.8x8px.ttf"),
    ("fonts/ZX Spectrum 8x8px.ttf.files/ZX Spectrum 8x8px.svg",
        "ZX.Spectrum.8x8px.svg"),
    ("fonts/ZX Cyr 6x8px.ttf", "ZX.Cyr.6x8px.ttf"),
    ("fonts/ZX Cyr 6x8px.ttf.files/ZX Cyr 6x8px.svg", "ZX.Cyr.6x8px.svg"),
    ("fonts/ZX Cyr 8x8px.ttf", "ZX.Cyr.8x8px.ttf"),
    ("fonts/ZX Cyr 8x8px.ttf.files/ZX Cyr 8x8px.svg", "ZX.Cyr.8x8px.svg"),
    ("fonts/ZX Cyr 8x8px Bold.ttf", "ZX.Cyr.8x8px.Bold.ttf"),
    ("fonts/ZX Cyr 8x8px Bold.ttf.files/ZX Cyr 8x8px Bold.svg",
        "ZX.Cyr.8x8px.Bold.svg"),
    ("fonts/ZX Cyr 8x8px Italic.ttf", "ZX.Cyr.8x8px.Italic.ttf"),
    ("fonts/ZX Cyr 8x8px Italic.ttf.files/ZX Cyr 8x8px Italic.svg",
        "ZX.Cyr.8x8px.Italic.svg"),
    ("fonts/Agat/Agat-7-128 7x8px.ttf", "Agat-7-128.7x8px.ttf"),
    ("fonts/Agat/Agat-7-128 7x8px.ttf.files/Agat-7-128 7x8px.svg",
        "Agat-7-128.7x8px.svg"),
    ("fonts/Agat/Agat-7-256 7x8px.ttf", "Agat-7-256.7x8px.ttf"),
    ("fonts/Agat/Agat-7-256 7x8px.ttf.files/Agat-7-256 7x8px.svg",
        "Agat-7-256.7x8px.svg"),
    ("fonts/Agat/Agat-9 7x8px.ttf", "Agat-9.7x8px.ttf"),
    ("fonts/Agat/Agat-9 7x8px.ttf.files/Agat-9 7x8px.svg", "Agat-9.7x8px.svg"),
    ("fonts/Agat/Agat 7x8px.ttf", "Agat.7x8px.ttf"),
    ("fonts/Agat/Agat 7x8px.ttf.files/Agat 7x8px.svg", "Agat.7x8px.svg"),
)


def run(script, *args):
    subprocess.run([sys.executable, str(ROOT / script), *args], cwd=ROOT, check=True)


def move_backups():
    if BACKUPS.exists():
        shutil.rmtree(BACKUPS)
    BACKUPS.mkdir()

    backups = sorted(FONTS.rglob("*.BAK"), key=lambda path: len(path.parts))
    for backup in backups:
        destination = BACKUPS / backup.relative_to(FONTS)
        destination.parent.mkdir(parents=True, exist_ok=True)
        print(f"Moving {os.fspath(backup.relative_to(ROOT))} to "
              f"{os.fspath(destination.relative_to(ROOT))}", flush=True)
        shutil.move(os.fspath(backup), os.fspath(destination))


def find_bash():
    for candidate in (Path("C:/msys64/usr/bin/bash.exe"), shutil.which("bash")):
        if candidate and Path(candidate).is_file():
            return str(candidate)
    sys.exit("release.py: bash not found (install MSYS2 or Git for Windows)")


def build_disks(superdos_image, target):
    script = ROOT / "agat" / "nmi-test" / "build.sh"
    subprocess.run([find_bash(), os.fspath(script), os.fspath(superdos_image),
        os.fspath(target)], cwd=ROOT, check=True)


def make_release(version, superdos_image):
    release = ROOT / "release" / version
    if release.exists():
        sys.exit(f"release.py: {os.fspath(release)} already exists")

    missing = [source for source, _ in FILES if not (ROOT / source).is_file()]
    if missing:
        sys.exit("release.py: missing files: " + ", ".join(missing))

    with tempfile.TemporaryDirectory() as temporary:
        disks = Path(temporary)
        build_disks(superdos_image, disks)
        release.mkdir(parents=True)
        for source, name in FILES:
            shutil.copy2(ROOT / source, release / name)
        for name in ("NMIFREQ.hfe", "NMIFREQ.nic"):
            shutil.copy2(disks / name, release / name)
        shutil.copy2(ROOT / "agat" / "nmi-test" / "README.md", release / "NMITEST-README.md")
    print(f"Created {os.fspath(release)} with {len(FILES) + 3} files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version", help="release version, for example 2.0")
    parser.add_argument("--superdos-image", type=Path,
        default=os.environ.get("SUPERDOS_IMAGE") or DEFAULT_SUPERDOS,
        help="SuperDOS boot image used to build NMIFREQ.hfe and NMIFREQ.nic")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", args.version):
        parser.error("version must consist of numbers separated by dots")
    if not args.superdos_image.is_file():
        parser.error(f"SuperDOS image not found: {args.superdos_image}")

    subprocess.run([sys.executable, "-m", "unittest", "discover", "tests"],
        cwd=ROOT, check=True)
    run("fonts/make_fonts.py")
    move_backups()
    make_release(args.version, args.superdos_image)


if __name__ == "__main__":
    main()
