#!/usr/bin/env python3
"""Apply the final NMI setup to the tokenized BASIC demo."""
# Written with the help of Kimi Code.

import json
from pathlib import Path
import struct
import sys


def asm(*instructions):
    return b"".join(b"\x8e" + instruction.encode("ascii") for instruction in instructions)


def patch(folder):
    path = folder / "files/AUTOEXEC.A"
    data = path.read_bytes()
    output = bytearray()
    at = 0
    replaced = set()
    while at + 4 <= len(data):
        link, number = struct.unpack_from("<HH", data, at)
        if link == 0:
            break
        end = data.index(0, at + 4)
        body = bytearray(data[at + 4:end])
        if number == 140:
            body = asm(
                "LDA#$FA", "STA$2A", "LDA#$FF", "STA$2B", "LDY#0",
                "LDA#0", "STA($2A),Y", "STA$3FC", "INY",
                "LDA#$60", "STA($2A),Y", "STA$3FD", "LDA#$4C", "STA$3FB",
                "LDA#$80", "STA$C220",
            )
            replaced.add(number)
        if number == 150:
            body = bytes.fromhex("8e4c444123308e5354412443303430")
            replaced.add(number)
        next_address = 0x801 + len(output) + 5 + len(body)
        output += struct.pack("<HH", next_address, number) + body + b"\0"
        at = end + 1
    if replaced != {140, 150}:
        raise ValueError("expected BASIC lines 140 and 150, got " + repr(replaced))
    output += data[at:]
    path.write_bytes(output)

    metadata_path = folder / "disk.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    entry = next(item for item in metadata["files"] if item["path"] == "files/AUTOEXEC.A")
    entry["header"] = (len(output) + 2).to_bytes(2, "little").hex()
    metadata_path.write_text(json.dumps(metadata, indent=1) + "\n", encoding="utf-8")
    (folder / "files/AUTOEXEC.A.txt").unlink(missing_ok=True)
    print("AUTOEXEC: %d -> %d bytes" % (len(data), len(output)))


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: build_demo.py UNPACKED_TOKENIZED_DISK")
    patch(Path(sys.argv[1]))


if __name__ == "__main__":
    main()
