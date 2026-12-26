#!/usr/bin/env python3
"""Pack the BASIC-only IKP copy test without invoking an assembler."""

# Written with the help of Kimi.

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
BUILD = HERE / "build"
REPO_ROOT = HERE.parents[1]
CONVERTER = REPO_ROOT / "apple2_conv.py"
DEFAULT_BASE = Path(os.environ.get("SUPERDOS_IMAGE",
    "C:/Retro/comps/agat/Software/ya_sd/Collections/Frolov/superdos.NIC"))
sys.path.insert(0, str(REPO_ROOT))
import apple2_conv as ac


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE,
        help="SuperDOS disk with DOS and BASIC interpreter")
    options = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="work-", dir=BUILD) as work_name:
        work = Path(work_name)
        source = work / ("source" + options.base.suffix)
        base = work / "base.dsk"
        folder = Path(str(base) + ".files")
        shutil.copyfile(options.base, source)
        subprocess.run([sys.executable, CONVERTER, source, base], check=True)
        subprocess.run([sys.executable, CONVERTER, "unpack", base], check=True)

        raw = bytearray(base.read_bytes())
        dos = ac.read_dos(raw, 35)
        deleted = set()
        for entry in dos.entries:
            if entry.name == "AUTOEXEC" or "BASIC INTERPRETER" in entry.name:
                continue
            deleted.update(entry.lists)
            deleted.update(position for position in entry.positions if position is not None)
            track, sector, index = entry.where
            at = ac.dos_offset(track, sector) + ac.DOS_ENTRIES_AT + index * ac.DOS_ENTRY_BYTES
            raw[at] = 0xff
        dos = ac.read_dos(raw, 35)
        for track in range(35):
            for sector in range(16):
                position = (track, sector)
                start = (track * 16 + sector) * 256
                blank = not any(raw[start:start + 256])
                free = track >= 3 and position not in dos.role and (blank or position in deleted)
                ac.set_sector_free(dos, position, free)
        (folder / "catalog.hex").write_bytes(ac.catalog_dump(dos))

        metadata = json.loads((folder / "disk.json").read_text(encoding="utf-8"))
        metadata["files"] = [record for record in metadata["files"]
            if record.get("_name") == "AUTOEXEC"
            or "BASIC INTERPRETER" in record.get("_name", "")]
        (folder / "disk.json").write_text(json.dumps(metadata, ensure_ascii=True, indent=1) + "\n",
            encoding="ascii")
        shutil.copyfile(HERE / "IKP1.A.txt", folder / "files/AUTOEXEC.A.txt")
        packed = work / "IKP1.DSK"
        subprocess.run([sys.executable, CONVERTER, "pack", "-t", folder, packed], check=True)
        shutil.copyfile(packed, BUILD / "IKP1.DSK")
    print(f"Built {BUILD / 'IKP1.DSK'}")


if __name__ == "__main__":
    main()
