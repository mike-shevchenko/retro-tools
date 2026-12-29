#!/usr/bin/env python3
"""Verify the assembled one-track IKP data-copy test in eCat3."""

# Written with the help of Kimi.

import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

SOURCE = Path(__file__).resolve().parent
HERE = SOURCE / "build"
sys.path.insert(0, str(SOURCE.parents[1]))

from ecat3_mcp import Client, DEPLOY, print_response
import apple2_conv as ac


def run(client, commands):
    response = client.tool("ecat_run", {
        "commands": commands,
        "timeout_ms": 180000,
    })
    if "error" in response:
        print_response(response)
        raise RuntimeError(response["error"])
    return "\n".join(item.get("text", "")
        for item in response.get("result", {}).get("content", [])
        if item.get("type") == "text")


def stop_at_breakpoint(client, wait_ms=120000):
    run(client, f"WAIT {wait_ms}")
    print_response(client.tool("ecat_cancel"))
    return run(client, "LOG cpu.registers")


def reference():
    result = {}
    source = SOURCE / "ikp-copy-disasm.txt"
    for line in source.read_text(encoding="ascii").splitlines():
        match = re.match(r"^([0-9A-F]{4}): (.*)$", line)
        if not match:
            continue
        address = int(match.group(1), 16)
        data = []
        for token in match.group(2).split():
            if not re.fullmatch(r"[0-9a-f]{2}", token):
                break
            data.append(int(token, 16))
        if not 0x1456 <= address < 0x1496 and len(data) == 3:
            operand = data[1] | data[2] << 8
            if 0x1000 <= operand < 0x2000:
                operand += 0x6000
                data[1] = operand & 0xff
                data[2] = operand >> 8
        result[address] = data
    result.setdefault(0x1500, [0xa2, 0x00])
    return result


ZP_OPCODES = {
    0x0d: 0x05, 0x0e: 0x06, 0x2c: 0x24, 0x2d: 0x25, 0x2e: 0x26,
    0x4d: 0x45, 0x4e: 0x46, 0x6d: 0x65, 0x6e: 0x66, 0x8c: 0x84,
    0x8d: 0x85, 0x8e: 0x86, 0xac: 0xa4, 0xad: 0xa5, 0xae: 0xa6,
    0xcc: 0xc4, 0xcd: 0xc5, 0xce: 0xc6, 0xec: 0xe4, 0xed: 0xe5,
    0xee: 0xe6,
}

BRANCH_OPCODES = {0x10, 0x30, 0x50, 0x70, 0x90, 0xb0, 0xd0, 0xf0}


INLINE_EXCEPTIONS = {
    0x15e5: [0xcc, 0x24, 0xea],
    0x15ed: [0xcd, 0xbc, 0xc0],
}


def check_assembly():
    expected = reference()
    ranges = ((0x10ed, 0x10f9), (0x1293, 0x12d2), (0x12d2, 0x1314),
              (0x1319, 0x1380), (0x1380, 0x13a7), (0x1456, 0x1496),
              (0x1500, 0x1540), (0x1540, 0x15f1))
    actual = (HERE / "assembled-ram0.bin").read_bytes()
    addresses = {}
    lengths = {}
    mismatches = []
    for first, last in ranges:
        position = first + 0x6000
        for address in range(first, last):
            if address not in expected:
                continue
            wanted = expected[address]
            variant = INLINE_EXCEPTIONS.get(address, wanted)
            if list(actual[position:position + len(variant)]) == variant:
                size = len(variant)
            elif len(wanted) == 3 and wanted[0] in (0x20, 0x4c) \
                    and actual[position] == wanted[0] \
                    and 0x7000 <= (wanted[1] | wanted[2] << 8) < 0x8000:
                size = 3
            elif len(wanted) == 3 and actual[position] == ZP_OPCODES.get(wanted[0]) \
                    and actual[position + 1] == wanted[1]:
                size = 2
            elif len(wanted) == 2 and wanted[0] in BRANCH_OPCODES \
                    and actual[position] == wanted[0]:
                size = 2
            else:
                mismatches.append((address, position, wanted, actual[position]))
                size = len(wanted)
            addresses[address] = position
            lengths[address] = size
            if size == len(wanted):
                for offset in range(size):
                    addresses[address + offset] = position + offset
            position += size
    targets = []
    for address, wanted in expected.items():
        if address not in lengths:
            continue
        position = addresses[address]
        wanted_target = None
        actual_target = None
        if wanted[0] in BRANCH_OPCODES:
            wanted_target = address + 2 + (wanted[1] - 256 if wanted[1] >= 128 else wanted[1])
            offset = actual[position + 1]
            actual_target = position + 2 + (offset - 256 if offset >= 128 else offset)
        elif wanted[0] in (0x20, 0x4c) and len(wanted) == 3:
            operand = wanted[1] | wanted[2] << 8
            if 0x7000 <= operand < 0x8000:
                wanted_target = operand - 0x6000
                actual_target = actual[position + 1] | actual[position + 2] << 8
        if wanted_target in addresses and actual_target != addresses[wanted_target]:
            targets.append((address, position, addresses[wanted_target], actual_target))
    if mismatches or targets:
        for address, position, wanted, got in mismatches[:30]:
            print(f"{address:04x} (actual {position:04x}): "
                f"expected {bytes(wanted).hex()}, got {got:02x}")
        for address, position, wanted, got in targets[:30]:
            print(f"{address:04x} (actual {position:04x}): "
                f"target should be {wanted:04x}, got {got:04x}")
        raise ValueError(f"Assembled code has {len(mismatches)} code and "
            f"{len(targets)} target mismatches")
    print("PASS: assembled code matches IKP and all relocated branch targets")


def template_sector(sector):
    return bytes((0x40 + sector) ^ index ^ 0xa5 for index in range(256))


def image_sector(image, track, sector):
    start = ac.dos_offset(track, ac.DOS_ORDER[sector])
    return image[start:start + 256]


def prepare_source(image):
    data = bytearray(image.read_bytes())
    for sector in range(16):
        start = ac.dos_offset(10, ac.DOS_ORDER[sector])
        data[start:start + 256] = template_sector(sector)
    prepared = HERE / "IKP1-prepared.DSK"
    prepared.write_bytes(data)
    return prepared


def check_disk(source_image, before, readings, initialized):
    before_data = before.read_bytes()
    after_data = bytearray(before_data)
    for track in (10, 11):
        reading = readings[track]
        if not reading.is_standard():
            raise ValueError(f"Track {track} is malformed: {reading.faults}")
        for sector in range(16):
            data = reading.sectors[sector].data
            if data != template_sector(sector):
                raise ValueError(f"Wrong template data on track {track}, sector {sector}")
            if reading.sectors[sector].volume != 254:
                raise ValueError(f"Wrong volume on track {track}, sector {sector}")
            start = ac.dos_offset(track, ac.DOS_ORDER[sector])
            after_data[start:start + 256] = data
    if source_image.read_bytes() != before_data:
        raise ValueError("The emulator modified its input file")
    for track in range(35):
        for sector in range(16):
            before_sector = image_sector(before_data, track, sector)
            if track == 11 or (track == 10 and initialized):
                expected = template_sector(sector)
            else:
                expected = before_sector
            if image_sector(after_data, track, sector) != expected:
                raise ValueError(f"Unexpected result on track {track}, sector {sector}")
    (HERE / "IKP1-after.DSK").write_bytes(after_data)
    print("PASS: raw tracks match both templates; every other sector is unchanged")


def check_manifest(readings, initialized, prepared_source):
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="ascii"))
    code = (HERE / manifest["program"]["path"]).read_bytes()
    if hashlib.sha256(code).hexdigest() != manifest["program"]["sha256"]:
        raise ValueError("The program hash does not match the manifest")
    if not prepared_source:
        image = (HERE / manifest["disk_image"]["path"]).read_bytes()
        if hashlib.sha256(image).hexdigest() != manifest["disk_image"]["sha256"]:
            raise ValueError("The disk hash does not match the manifest")
        if initialized != manifest["expected"]["source_initialized"]:
            raise ValueError("The manifest predicts the wrong initialization result")
    sector_map = json.loads((HERE / manifest["expected"]["sector_map"])
        .read_text(encoding="ascii"))
    for track in sector_map["expected_tracks"]:
        number = track["track"]
        payloads = []
        for sector in track["sectors"]:
            physical = sector["physical"]
            data = readings[number].sectors[physical].data
            payloads.append(data)
            if hashlib.sha256(data).hexdigest() != sector["sha256"]:
                raise ValueError(f"Manifest hash mismatch on track {number}, sector {physical}")
        combined = hashlib.sha256(b"".join(payloads)).hexdigest()
        if combined != track["payload_sha256"]:
            raise ValueError(f"Manifest track hash mismatch on track {number}")
    print("PASS: code, image and physical-sector hashes match the manifest")


def register(text, name):
    match = re.search(rf"\b{name}=([0-9A-F]+)", text)
    if not match:
        raise ValueError(f"Register {name} is missing from: {text}")
    return int(match.group(1), 16)


def symbol(name):
    prefix = name + " = $"
    for line in (HERE / "IKP1.sym").read_text(encoding="ascii").splitlines():
        if line.startswith(prefix):
            return int(line[len(prefix):], 16)
    raise ValueError(f"Symbol {name} is missing")


def logged_number(text, name):
    match = re.search(rf"\[{re.escape(name)}\]\s+\$?([0-9A-Fa-f]+)", text)
    if not match:
        raise ValueError(f"Value {name} is missing from: {text}")
    return int(match.group(1), 16)


def memory_byte(text, address):
    for line in text.splitlines():
        pattern = r"\[ram0\.value\] \$([0-9A-F]{4}):((?: \$[0-9A-F]{2})+)"
        match = re.fullmatch(pattern, line)
        if not match:
            continue
        first = int(match.group(1), 16)
        values = [int(value[1:], 16) for value in match.group(2).split()]
        if first <= address < first + len(values):
            return values[address - first]
    raise ValueError(f"Memory at {address:04x} is missing from: {text}")


def raw_track(text):
    values = []
    for line in text.splitlines():
        match = re.fullmatch(r"\[fdd0\.raw\] \$[0-9A-F]+:((?: \$[0-9A-F]{2})+)", line)
        if match:
            values.extend(int(value[1:], 16) for value in match.group(1).split())
    if not values or len(values) % 16:
        raise ValueError(f"Invalid raw track length: {len(values)}")
    return bytes(values)


def capture_track(client, track):
    text = run(client, "LOG fdd0.track\nLOG fdd0.raw(0,9999)")
    if logged_number(text, "fdd0.track") != track:
        raise ValueError(f"Head is not on track {track}")
    raw = raw_track(text)
    (HERE / f"track{track}-after.nib").write_bytes(raw)
    reading = ac.read_track(raw, track)
    print(f"Track {track}: {len(raw)} raw bytes, faults: {reading.faults}")
    return reading


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepared-source", action="store_true",
        help="start with the template already present on track 10")
    options = parser.parse_args()
    HERE.mkdir(parents=True, exist_ok=True)
    machine = DEPLOY / "computers/agat/Agat-7.cfg"
    image = HERE / "IKP1.DSK"
    if options.prepared_source:
        image = prepare_source(image)
    (HERE / "ikp1.ext").write_text(
        f"@extends {machine.as_posix()}\n"
        "@version IKP assembled one-track data-copy test\n"
        f"fdd0:image = {image.as_posix()}\n"
        "fdc140:speed_mode = syncro\n", encoding="ascii")
    before = HERE / "IKP1-before.DSK"
    shutil.copyfile(image, before)
    terminal = symbol("FINISHED")
    client = Client()
    try:
        print_response(client.initialize())
        print_response(client.tool("ecat_machine", {"config": str(HERE / "ikp1.ext")}))
        print(run(client, "LOG fdd0.protected\nCOMMAND fdd0.protect(0)\n"
            "LOG fdd0.protected"))
        run(client, "SPEED MAX\n"
            "COMMAND cpu.breakpoint($6000)\n"
            f"COMMAND cpu.breakpoint(${terminal:04x})\n"
            "COMMAND cpu.breakpoint($75f1)\n"
            "COMMAND cpu.breakpoint($759f)")
        text = stop_at_breakpoint(client)
        print(text)
        if "PC=6000" not in text:
            run(client, f"SCREEN {HERE / 'assembler-error.png'}")
            raise ValueError("The BASIC program did not reach the machine-code entry")
        entry_stack = register(text, "S")
        print(run(client, "LOG mapper.map\n"
            "LOG cpu.disasm($6000,$6020)\nLOG cpu.disasm($70ed,$7100)"))
        run(client, f"COMMAND ram0.save(\"{HERE / 'assembled-ram0.bin'}\")")
        check_assembly()
        readings = {}
        run(client, "COMMAND cpu.run()")
        for _ in range(3):
            text = stop_at_breakpoint(client, 300000)
            print(text)
            if "PC=75F1" in text:
                if register(text, "A") == 0x0b:
                    readings[10] = capture_track(client, 10)
                run(client, "COMMAND cpu.run()")
                continue
            break
        if register(text, "PC") != terminal:
            print(run(client, "LOG ram0.value($7900,$790f)\n"
                "LOG ram0.value($0027,$003f)\nLOG ram0.value($5d02,$5d05)\n"
                "LOG ram0.value($6400,$640f)\n"
                "LOG fdd0.track\nLOG fdd0.motor\nLOG fdd0.modified\n"
                "LOG fdd0.protected\nLOG fdc140.data\nLOG fdc140.write\n"
                "LOG ram0.value($c0be,$c0bf)\n"
                "LOG cpu.disasm($75cf,$75f1)\n"
                f"COMMAND ram0.save(\"{HERE / 'crashed-ram0.bin'}\")\n"
                f"COMMAND fdd0.save(\"{HERE / 'IKP1-crashed.DSK'}\")"))
            run(client, f"SCREEN {HERE / 'copy-error.png'}")
            raise ValueError("The copy test did not reach its finish routine")
        result = run(client, "LOG ram0.value($5d00,$5d04)")
        print(result)
        done = memory_byte(result, 0x5d00)
        initialized = memory_byte(result, 0x5d01)
        error = memory_byte(result, 0x5d02)
        expected_initialization = 0 if options.prepared_source else 1
        if initialized != expected_initialization:
            raise ValueError(f"Unexpected source initialization flag: {initialized}")
        for _ in range(3):
            run(client, "COMMAND cpu.step()")
        finished = run(client, "LOG cpu.registers\nLOG fdd0.track\n"
            "LOG fdd0.motor\nLOG fdd0.modified\nLOG fdd0.protected")
        print(finished)
        readings[11] = capture_track(client, 11)
        run(client, "COMMAND cpu.run()\nWAIT 1000")
        run(client, f"SCREEN {HERE / 'copy-result.png'}")
        if done != 1:
            raise ValueError(f"Copy test returned status {done}, stage {error}")
        if error:
            raise ValueError(f"Copy test reported stage {error}")
        if register(finished, "S") != ((entry_stack + 2) & 0xff):
            raise ValueError("Stack pointer was not restored after the BASIC CALL")
        if logged_number(finished, "fdd0.motor") != 0:
            raise ValueError("Drive motor is still on")
        if logged_number(finished, "fdd0.modified") != 1:
            raise ValueError("Drive image was not modified")
        if logged_number(finished, "fdd0.protected") != 0:
            raise ValueError("Drive unexpectedly became write-protected")
    finally:
        client.close()
    check_disk(image, before, readings, initialized)
    check_manifest(readings, initialized, options.prepared_source)
    print("PASS: assembled one-track IKP test completed in eCat3 syncro mode")


if __name__ == "__main__":
    main()
