#!/usr/bin/env python3
"""Assemble and pack the Agat one-track IKP data-copy test."""

# Written with the help of Kimi.

import argparse
import hashlib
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
import asm6502


AUTOEXEC = """5 LOMEM: $2000: HIMEM: $3000
10 HOME: PRINT "IKP ONE-TRACK TEST"
15 PRINT CHR$ (4);"BLOAD ASSM.BIN"
20 CALL $6000
30 D=PEEK($5D00): E=PEEK($5D02): S=PEEK($5D04)
40 IF D<>1 THEN GOTO 70
45 PRINT "PASS: TRACK 10 TO 11"
47 IF PEEK($5D01)=1 THEN PRINT "SOURCE TRACK INITIALIZED"
50 END
70 PRINT "FAIL: STAGE ";E;" SECTOR ";S
80 END
"""


def template_sector(sector):
    return bytes((0x40 + sector) ^ index ^ 0xA5 for index in range(256))


def image_sector(image, track, sector):
    start = ac.dos_offset(track, ac.DOS_ORDER[sector])
    return image[start:start + 256]


def track_report(track, sectors):
    payloads = [bytes(sector) for sector in sectors]
    return {
        "track": track,
        "payload_sha256": hashlib.sha256(b"".join(payloads)).hexdigest(),
        "sectors": [{
            "physical": sector,
            "address_field": {"volume": 254, "track": track, "sector": sector},
            "sha256": hashlib.sha256(data).hexdigest(),
        } for sector, data in enumerate(payloads)],
    }


def read_track_report(image, track):
    return track_report(track, [image_sector(image, track, sector) for sector in range(16)])


def template_track_report(track):
    return track_report(track, [template_sector(sector) for sector in range(16)])


def write_manifest(image_path, origin, code, labels):
    image = image_path.read_bytes()
    source_initialized = any(image_sector(image, 10, sector) != template_sector(sector)
        for sector in range(16))
    sector_map = {
        "sector_numbering": "physical",
        "sector_bytes": 256,
        "template": "data[i] = (0x40 + physical_sector) XOR i XOR 0xA5",
        "input_tracks": [read_track_report(image, track) for track in (10, 11)],
        "expected_tracks": [template_track_report(track) for track in (10, 11)],
    }
    (BUILD / "expected-map.json").write_text(json.dumps(sector_map, indent=1) + "\n",
        encoding="ascii")
    manifest = {
        "schema_version": 1,
        "program": {
            "path": "IKP1.bin",
            "format": "raw-6502",
            "load_address": "$6000",
            "entry": "$6000",
            "size": len(code),
            "sha256": hashlib.sha256(code).hexdigest(),
        },
        "disk_image": {
            "path": image_path.name,
            "format": "dsk",
            "tracks": 35,
            "sha256": hashlib.sha256(image).hexdigest(),
        },
        "usb_image": None,
        "event_stream": None,
        "source_track": 10,
        "target_track": 11,
        "initialization": "if-needed",
        "completion": {
            "done_address": "$5D00",
            "terminal_address": "$%04X" % labels["FINISHED"],
            "pass_value": 1,
            "fail_value": 2,
            "initialized_address": "$5D01",
            "stage_address": "$5D02",
            "sector_address": "$5D04",
            "timeout_ns": 180000000000,
        },
        "interface": {
            "initial_mask": "0x001",
            "initial_wdata": 1,
            "wdata_idle": 1,
            "time_unit": "ns",
            "event_command": "fdd-event",
            "max_events_per_packet": 1000,
        },
        "expected": {
            "source_initialized": 1 if source_initialized else 0,
            "sector_map": "expected-map.json",
            "result_image": "IKP1-result.hfe",
        },
    }
    (BUILD / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n",
        encoding="ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=DEFAULT_BASE,
        help="SuperDOS disk with DOS and BASIC interpreter")
    options = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    origin, code, labels, listing = asm6502.assemble(
        (HERE / "ikp1.asm").read_text(encoding="ascii"))
    if origin != 0x6000 or origin + len(code) > 0x7800:
        raise ValueError("unexpected code range")
    (BUILD / "IKP1.bin").write_bytes(code)
    (BUILD / "IKP1.lst").write_text("\n".join(listing) + "\n", encoding="ascii")
    (BUILD / "IKP1.sym").write_text("".join(
        "%s = $%04X\n" % (name, value) for name, value in sorted(labels.items())),
        encoding="ascii")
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
            if (entry.name in ("AUTOEXEC", "ASSM.BIN")
                    or "BASIC INTERPRETER" in entry.name):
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
            if record.get("_name") in ("AUTOEXEC", "ASSM.BIN")
            or "BASIC INTERPRETER" in record.get("_name", "")]
        binary = next(record for record in metadata["files"]
            if record.get("_name") == "ASSM.BIN")
        (folder / binary["path"]).write_bytes(code)
        binary["header"] = (origin.to_bytes(2, "little")
            + len(code).to_bytes(2, "little")).hex()
        binary["_address"] = "$%04X" % origin
        (folder / "disk.json").write_text(json.dumps(metadata, ensure_ascii=True, indent=1) + "\n",
            encoding="ascii")
        (folder / "files/AUTOEXEC.A.txt").write_text(AUTOEXEC, encoding="ascii")
        packed = work / "IKP1.DSK"
        subprocess.run([sys.executable, CONVERTER, "pack", "-t", folder, packed], check=True)
        shutil.copyfile(packed, BUILD / "IKP1.DSK")
        write_manifest(BUILD / "IKP1.DSK", origin, code, labels)
    print(f"Built {BUILD / 'IKP1.DSK'} and {BUILD / 'manifest.json'}")


if __name__ == "__main__":
    main()
