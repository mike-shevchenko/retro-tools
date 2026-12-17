#!/usr/bin/env python3
"""Build an autoboot monitor loader and a patterned target for FDDTEST."""
# Written with the help of Kimi Code.

from pathlib import Path
import sys

import build_fddtest

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parents[1]
sys.path.insert(0, str(REPO_ROOT))
import apple2_conv as tool

BUILD = ROOT / "build"
TRACKS = 35
VOLUME = 254
MONITOR = 0xFF65


def patterned_sector(track, sector):
    return bytes((track * 0x31 + sector * 0x11 + offset) & 0xFF
                 for offset in range(256))


def make_sector(track, sector, first_sector=None):
    data = patterned_sector(track, sector)
    if track == 0 and sector == 0 and first_sector is not None:
        data = first_sector + data[len(first_sector):]
    return tool.Sector(VOLUME, data)


def make_disk(first_sector=None):
    return tool.SectorDisk([
        [make_sector(track, sector, first_sector) for sector in range(tool.SECTORS)]
        for track in range(TRACKS)
    ])


def loader_sectors(code):
    source = f"""
.org $0801
    LDX #{len(code) - 1}
copy:
    LDA test_data,X
    STA $0300,X
    DEX
    CPX #$FF
    BNE copy
    LDA $C0B8
    LDA $C0BE
    JMP ${MONITOR:04X}
test_data:
""".splitlines()
    origin, stub, labels, _ = build_fddtest.assemble(source)
    assert origin == 0x0801
    size = 1 + len(stub) + len(code)
    count = 1 if size <= 256 else 2
    assert size <= count * 256
    blob = bytes((count,)) + stub + code
    assert labels["TEST_DATA"] == 0x800 + 1 + len(stub)
    assert blob[1 + len(stub):1 + len(stub) + len(code)] == code
    if count == 1:
        return [blob]
    blob = blob.ljust(count * 256, b"\0")
    return [blob[offset:offset + 256] for offset in range(0, len(blob), 256)]


def write_disk(name, disk):
    image = tool.hfe_bytes(tool.tracks_of_sector_disk(disk), tool.DEFAULT_RATE_KBPS)
    readback, notes = tool.read_hfe(image, name)
    assert not notes, notes
    readings = tool.read_tracks(readback)
    for track, reading in enumerate(readings):
        assert reading.is_standard(), (track, reading.faults)
        for sector in range(tool.SECTORS):
            assert reading.sectors[sector][:2] == disk.sectors[track][sector][:2]
    (BUILD / (name + ".hfe")).write_bytes(image)
    (BUILD / (name + ".dsk")).write_bytes(tool.sector_image_bytes(disk, "dsk"))
    print("%s.hfe: %d standard tracks verified" % (name, len(readings)))


def main():
    code = (BUILD / "FDDTEST.bin").read_bytes()
    sectors = loader_sectors(code)
    (BUILD / "FDDLOAD.bin").write_bytes(b"".join(sectors))
    disk = make_disk(sectors[0])
    if len(sectors) == 2:
        disk.sectors[0][1] = tool.Sector(VOLUME, sectors[1])
    write_disk("FDDLOAD", disk)
    write_disk("FDDTARGET", make_disk(bytes((1, 0))))
    assert code in b"".join(sectors)
    print("Loader copies %d unchanged test bytes from %d sector(s) to $0300 and enters $%04X"
          % (len(code), len(sectors), MONITOR))


if __name__ == "__main__":
    main()
