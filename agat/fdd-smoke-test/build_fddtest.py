#!/usr/bin/env python3
"""Assemble fddtest.asm and verify its sector data and exact write timing."""
# Written with the help of Kimi Code.

import argparse
import json
import math
from pathlib import Path
import re
import sys

import asm6502

ROOT = Path(__file__).resolve().parent
ORIGIN = 0x0300
MAX_SIZE = 240
PAYLOAD = bytes((0x01, 0xCE, 0x1D, 0x78))

README_TEXT = """ДИСКЕТА FDDTEST - ПРОВЕРКА ДИСКОВОДА 140К НА АГАТЕ-7

Назначение:
Записывает загрузочный сектор 0 на дорожку 0 чистой дискеты в первом
приводе (контроллер в разъёме X3). При последующей перезагрузке с этой
дискеты последняя буква Т в надписи ** АГАТ ** становится невидимой:
получается ** АГА ** - ага, работает!

ВНИМАНИЕ: программа пишет в первый привод без проверки защиты от записи
и затрёт часть дорожки 0 той дискеты, которая в нём стоит. Для проверки
вставьте чистую дискету. Загружать SuperDOS с этой дискеты можно
только в эмуляторе (с последующей подменой образа на чистый).

Файлы на дискете:
- AUTOEXEC   - бейсик-загрузчик (BLOAD ASSM.BIN и CALL 768).
- ASSM.BIN   - машинный код теста по адресу $0300.
- FDDTEST.S  - исходник ассемблера (собирается на ПК скриптом build.sh).
- README.T   - этот путеводитель.
"""

AUTOEXEC = """10 POKE 34,0
20 PRINT CHR$ (4);"BLOAD ASSM.BIN"
30 CALL 768
"""

KOI7_CAPITALS = (
    "\u042e\u0410\u0411\u0426\u0414\u0415\u0424\u0413\u0425\u0418\u0419\u041a\u041b\u041c"
    "\u041d\u041e\u041f\u042f\u0420\u0421\u0422\u0423\u0416\u0412\u042c\u042b\u0417\u0428"
    "\u042d\u0429\u0427\u042a"
)
KOI7_SMALL = KOI7_CAPITALS.lower()


def koi7_text_bytes(text):
    text = text.replace("\u0451", "\u0435").replace("\u0401", "\u0415")
    data = bytearray()
    for char in text:
        if char == "\n":
            data.append(0x8D)
        elif char in KOI7_CAPITALS:
            data.append(0xE0 + KOI7_CAPITALS.index(char))
        elif char in KOI7_SMALL:
            data.append(0x60 + KOI7_SMALL.index(char))
        elif "a" <= char <= "z":
            data.append(ord(char) - 0x20)
        elif 0x20 <= ord(char) <= 0x5F:
            data.append(ord(char) | 0x80)
        elif char == "\r":
            continue
        else:
            raise ValueError("unsupported character " + repr(char))
    data.append(0)
    return bytes(data)


def directive_data(directive, argument, labels, pass_number):
    if directive == ".byte":
        return bytes(asm6502.expression(part.strip(), labels, pass_number) & 0xFF
                     for part in argument.split(","))
    if directive == ".word":
        words = []
        for part in argument.split(","):
            value = asm6502.expression(part.strip(), labels, pass_number)
            words.extend((value & 0xFF, value >> 8))
        return bytes(words)
    raise ValueError("unknown directive " + directive)


def load_source(path, build_dir):
    lines = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        match = re.match(r'^\s*\.include\s+"([^"]+)"', raw)
        if match:
            lines.extend(load_source(build_dir / match.group(1), build_dir))
        else:
            lines.append(raw)
    return lines


def assemble(lines):
    labels = {}
    pc = 0
    origin = None
    prepared = []
    for number, raw in enumerate(lines, 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        inline = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s+(.+)$", line)
        if inline:
            labels[inline.group(1).upper()] = pc
            prepared.append((number, inline.group(1) + ":", pc, None))
            line = inline.group(2).strip()
        if line.startswith(".include"):
            continue
        if line.startswith("."):
            parts = line.split(None, 1)
            directive = parts[0]
            argument = parts[1] if len(parts) > 1 else ""
            if directive == ".org":
                pc = asm6502.expression(argument, labels, 1)
                if origin is None:
                    origin = pc
                prepared.append((number, line, pc, None))
                continue
            if directive in (".byte", ".word"):
                data = directive_data(directive, argument, labels, 1)
            else:
                raise ValueError("unknown directive " + directive)
        elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*:$", line):
            labels[line[:-1].upper()] = pc
            prepared.append((number, line, pc, None))
            continue
        elif re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", line):
            name, value = line.split("=", 1)
            labels[name.strip().upper()] = asm6502.expression(value, labels, 1)
            prepared.append((number, line, pc, None))
            continue
        else:
            data = asm6502.instruction(line.upper(), labels, 1)
        prepared.append((number, line, pc, data))
        pc += len(data)
    if origin is None:
        raise ValueError("no origin")

    labels["*"] = pc
    output = bytearray()
    listing = []
    for number, line, address, ignored in prepared:
        labels["*"] = address
        if (line.startswith(".org") or line.endswith(":") or
                re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", line)):
            listing.append("%04X %s" % (address, line))
            continue
        if line.startswith((".byte", ".word")):
            directive, argument = line.split(None, 1)
            data = directive_data(directive, argument, labels, 2)
        else:
            data = asm6502.instruction(line.upper(), labels, 2)
        if len(data) != len(ignored):
            raise ValueError("instruction size changed at line %d" % number)
        if address != origin + len(output):
            raise ValueError("discontinuous output at line %d" % number)
        output += data
        listing.append("%04X %-12s %s" % (address, data.hex(" ").upper(), line))
    return origin, bytes(output), labels, listing


def reference_gcr62(data):
    flip1 = (0, 2, 1, 3)
    flip2 = (0, 8, 4, 12)
    flip3 = (0, 32, 16, 48)
    gcr = (
        0x96, 0x97, 0x9A, 0x9B, 0x9D, 0x9E, 0x9F, 0xA6,
        0xA7, 0xAB, 0xAC, 0xAD, 0xAE, 0xAF, 0xB2, 0xB3,
        0xB4, 0xB5, 0xB6, 0xB7, 0xB9, 0xBA, 0xBB, 0xBC,
        0xBD, 0xBE, 0xBF, 0xCB, 0xCD, 0xCE, 0xCF, 0xD3,
        0xD6, 0xD7, 0xD9, 0xDA, 0xDB, 0xDC, 0xDD, 0xDE,
        0xDF, 0xE5, 0xE6, 0xE7, 0xE9, 0xEA, 0xEB, 0xEC,
        0xED, 0xEE, 0xEF, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6,
        0xF7, 0xF9, 0xFA, 0xFB, 0xFC, 0xFD, 0xFE, 0xFF,
    )
    raw = [flip1[data[i] & 3] | flip2[data[i + 86] & 3]
           | flip3[data[(i + 172) & 0xFF] & 3] for i in range(86)]
    raw += [data[i] >> 2 for i in range(256)]
    encoded = []
    crc = 0
    for value in raw:
        encoded.append(gcr[value ^ crc])
        crc = value
    encoded.append(gcr[crc])
    return bytes(encoded)


PREAMBLE = bytes.fromhex(
    "D5 AA 96 "
    "AA AA AA AA AA AA AA AA "
    "DE AA EB "
    "FF FF FF FF FF "
    "D5 AA AD"
)
POST = bytes.fromhex("DE AA EB")
RECORD_DATA_BYTES = 512


def sector_segments():
    encoded = reference_gcr62(PAYLOAD + bytes(256 - len(PAYLOAD)))
    z1_count = 84 - 4
    z2_count = len(encoded) - 91
    if encoded[4:84] != b"\x96" * z1_count or encoded[91:] != b"\x96" * z2_count:
        raise ValueError("payload no longer fits the sparse zero-run layout")
    hdr = PREAMBLE + encoded[:4]
    seg2 = encoded[84:91]
    stream = hdr + b"\x96" * z1_count + seg2 + b"\x96" * z2_count + POST
    return hdr, seg2, stream


def expected_record():
    stream = sector_segments()[2]
    if len(stream) > RECORD_DATA_BYTES:
        raise ValueError("sector and gaps no longer fit the record buffer")
    return stream.ljust(RECORD_DATA_BYTES, b"\xFF")


def generate_tables(build_dir):
    hdr, seg2, stream = sector_segments()
    tail_count = RECORD_DATA_BYTES - len(stream)

    def byte_lines(label, data):
        rows = ["%s:" % label]
        for offset in range(0, len(data), 16):
            chunk = data[offset:offset + 16]
            rows.append("    .byte " + ",".join("$%02X" % b for b in chunk))
        rows.append("%s_END:" % label)
        return rows

    lines = ["; Generated by build_fddtest.py from PAYLOAD."]
    lines += byte_lines("HDR", hdr)
    lines += byte_lines("SEG2", seg2)
    lines += byte_lines("POST", POST)
    lines += ["Z1_COUNT = %d" % (84 - 4), "Z2_COUNT = %d" % (343 - 91)]
    lines += ["TAIL_COUNT = %d" % tail_count]
    build_dir.mkdir(parents=True, exist_ok=True)
    (build_dir / "fddtest_gen.inc").write_text("\n".join(lines) + "\n", encoding="ascii")


def verify_sector(code, labels):
    def table(name, size):
        start = labels[name] - ORIGIN
        return code[start:start + size]

    hdr = table("HDR", labels["SEG2"] - labels["HDR"])
    seg2 = table("SEG2", labels["POST"] - labels["SEG2"])
    post = table("POST", labels["POST_END"] - labels["POST"])
    stream = hdr + b"\x96" * labels["Z1_COUNT"]
    stream += seg2 + b"\x96" * labels["Z2_COUNT"] + post
    expected = expected_record()
    if stream != expected[:len(stream)]:
        raise ValueError("assembled segments do not match the complete sector and gaps")
    if labels["TAIL_COUNT"] != len(expected) - len(stream):
        raise ValueError("the generated tail does not fill the record buffer")


def verify_write_timing(code, labels):
    memory = bytearray(0x10000)
    memory[ORIGIN:ORIGIN + len(code)] = code
    buffer = labels["BUFFER"]
    record = expected_record()
    memory[buffer:buffer + len(record)] = record
    pointer = labels["DATA_PTR"]
    memory[pointer] = (buffer + 256) & 0xFF
    memory[pointer + 1] = (buffer + 256) >> 8
    memory[labels["RECORD_COUNT"]] = 2

    a = x = y = 0
    pc = labels["RECORD"]
    cycles = 0
    stack = []
    status_stack = []
    writes = []
    zero = negative = False

    def set_flags(value):
        nonlocal zero, negative
        zero = value == 0
        negative = bool(value & 0x80)

    def word(at):
        return memory[at] | (memory[at + 1] << 8)

    for _ in range(200000):
        opcode = memory[pc]
        if opcode == 0xA9:
            a = memory[pc + 1]
            set_flags(a)
            pc += 2
            cycles += 2
        elif opcode in (0xA2, 0xA0):
            value = memory[pc + 1]
            if opcode == 0xA2:
                x = value
            else:
                y = value
            set_flags(value)
            pc += 2
            cycles += 2
        elif opcode in (0xBD, 0xB1):
            if opcode == 0xBD:
                base = word(pc + 1)
                index = x
                pc += 3
                cycles = cycles + 4
            else:
                base = word(memory[pc + 1])
                index = y
                pc += 2
                cycles = cycles + 5
            address = (base + index) & 0xFFFF
            cycles += (base & 0xFF00) != (address & 0xFF00)
            a = memory[address]
            set_flags(a)
        elif opcode == 0x4C:
            pc = word(pc + 1)
            cycles += 3
        elif opcode == 0x20:
            target = word(pc + 1)
            if target == labels["ROM_DELAY"]:
                pc += 3
                cycles += 2000
            else:
                stack.append(pc + 2)
                pc = target
                cycles += 6
        elif opcode == 0x60:
            pc = stack.pop() + 1
            cycles += 6
        elif opcode == 0x8D:
            address = word(pc + 1)
            if address == labels["FDC_WRITE_LATCH"]:
                writes.append(cycles + 4)
            memory[address] = a
            pc += 3
            cycles += 4
        elif opcode == 0x0D:
            a |= memory[word(pc + 1)]
            set_flags(a)
            pc += 3
            cycles += 4
        elif opcode == 0xEA:
            pc += 1
            cycles += 2
        elif opcode == 0x24:
            value = memory[memory[pc + 1]]
            zero = not (a & value)
            negative = bool(value & 0x80)
            pc += 2
            cycles += 3
        elif opcode in (0xE8, 0xCA):
            if opcode == 0xE8:
                x = (x + 1) & 0xFF
                set_flags(x)
            else:
                x = (x - 1) & 0xFF
                set_flags(x)
            pc += 1
            cycles += 2
        elif opcode == 0x08:
            status_stack.append(zero)
            pc += 1
            cycles += 3
        elif opcode == 0x28:
            zero = status_stack.pop()
            pc += 1
            cycles += 4
        elif opcode in (0xD0, 0xF0):
            offset = memory[pc + 1]
            offset = offset - 256 if offset & 0x80 else offset
            pc += 2
            cycles += 2
            taken = not zero if opcode == 0xD0 else zero
            if taken:
                target = (pc + offset) & 0xFFFF
                cycles += 1 + ((target & 0xFF00) != (pc & 0xFF00))
                pc = target
        elif opcode == 0xCE:
            address = word(pc + 1)
            value = (memory[address] - 1) & 0xFF
            memory[address] = value
            set_flags(value)
            pc += 3
            cycles += 6
        elif opcode == 0xAD:
            address = word(pc + 1)
            pc += 3
            cycles += 4
            if (address == labels["FDC_READ_MODE"]
                    and memory[labels["RECORD_COUNT"]] == 0):
                break
            a = memory[address]
            set_flags(a)
        else:
            raise ValueError("write timing simulator met opcode %02X at $%04X" % (opcode, pc))
    else:
        raise ValueError("write timing simulator did not reach read mode")

    per_record = 16 + RECORD_DATA_BYTES
    expected_count = 2 * per_record
    if len(writes) != expected_count:
        raise ValueError("wrong write count: %d instead of %d" % (len(writes), expected_count))
    for index, (before, after) in enumerate(zip(writes, writes[1:])):
        within = index % per_record
        actual = after - before
        if within == per_record - 1:
            if actual < 40:
                raise ValueError("record %d resumes after only %d cycles" % (index, actual))
            continue
        expected = 40 if within < 15 else 32
        if actual != expected:
            raise ValueError("write %d has a %d-cycle interval instead of %d"
                             % (index, actual, expected))
    if cycles - writes[-1] < 32:
        raise ValueError("write mode ends before the last byte has shifted out")


def monitor_cheat_sheet(origin, code):
    lines = []
    for offset in range(0, len(code), 8):
        chunk = code[offset:offset + 8]
        hex_bytes = " ".join("%02X" % b for b in chunk)
        lines.append("%04X: %s" % (origin + offset, hex_bytes))
    template_path = ROOT / "FDDTEST.template.txt"
    template = template_path.read_text(encoding="utf-8")
    marker = "@CODE_TABLE@"
    if template.count(marker) != 1:
        raise ValueError("monitor template must contain exactly one " + marker)
    return template.replace(marker, "\n".join(lines))


def prepare_folder(base_folder, out_folder, build_dir):
    import shutil
    if out_folder.exists():
        shutil.rmtree(out_folder)
    shutil.copytree(base_folder, out_folder)
    generate_tables(build_dir)
    origin, code, labels, listing = assemble(load_source(ROOT / "fddtest.asm", build_dir))
    if origin != ORIGIN or len(code) > MAX_SIZE:
        raise ValueError("unexpected code range")
    verify_sector(code, labels)
    verify_write_timing(code, labels)
    (build_dir / "FDDTEST.bin").write_bytes(code)
    (build_dir / "FDDTEST.lst").write_text("\n".join(listing) + "\n", encoding="utf-8")
    (build_dir / "FDDTEST.sym").write_text("".join(
        "%s = $%04X\n" % (name, value) for name, value in sorted(labels.items())),
        encoding="ascii")
    (build_dir / "FDDTEST.txt").write_text(
        monitor_cheat_sheet(origin, code), encoding="utf-8")

    metadata_path = out_folder / "disk.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    record = next(item for item in metadata["files"] if item["_name"] == "ASSM.BIN")
    (out_folder / record["path"]).write_bytes(code)
    record["header"] = (origin.to_bytes(2, "little")
                        + len(code).to_bytes(2, "little")).hex()
    record["_address"] = "$%04X" % origin
    metadata_path.write_text(json.dumps(metadata, indent=1) + "\n", encoding="utf-8")
    (out_folder / "files/AUTOEXEC.A.txt").write_text(AUTOEXEC, encoding="ascii")
    print("assembled %d bytes at $%04X-$%04X; record and write timing verified"
          % (len(code), origin, origin + len(code) - 1))


def add_files(dsk_path, build_dir, converter_dir):
    sys.path.insert(0, str(converter_dir))
    import apple2_conv as tool

    image = bytearray(dsk_path.read_bytes())
    label = b""
    if len(image) % tool.TRACK_BYTES:
        label = bytes(image[-tool.AGAT_LABEL_BYTES:])
        del image[-tool.AGAT_LABEL_BYTES:]
    source = (ROOT / "fddtest.asm").read_text(encoding="utf-8")
    add_text_file(tool, image, "FDDTEST.S", source.encode("ascii"))
    add_text_file(tool, image, "README.T", koi7_text_bytes(README_TEXT))
    dsk_path.write_bytes(bytes(image) + label)
    print("added FDDTEST.S and README.T to " + str(dsk_path))


def add_text_file(tool, image, name, data):
    tracks = len(image) // tool.TRACK_BYTES
    dos = tool.read_dos(image, tracks)
    if dos is None:
        raise ValueError("the base image has no DOS 3.3 catalog")
    if any(entry.name == name for entry in dos.entries):
        raise ValueError("base image already has " + name)

    slot = None
    for (track, sector), role in sorted(dos.role.items()):
        if not role.startswith("a sector of the catalog"):
            continue
        block = tool.dos_sector(image, track, sector)
        for index in range(tool.DOS_ENTRIES):
            at = tool.DOS_ENTRIES_AT + index * tool.DOS_ENTRY_BYTES
            if block[at] == 0:
                slot = (track, sector, at)
                break
        if slot is not None:
            break
    if slot is None:
        raise ValueError("no free catalog entry for " + name)

    padded = data.ljust(max(tool.SECTOR_BYTES, math.ceil(len(data) / 256) * 256), b"\0")
    positions = tool.allocate_sectors(dos, len(padded) // 256 + 1)
    list_track, list_number = positions[0]
    list_block = bytearray(256)
    for pair, (track, sector) in enumerate(positions[1:]):
        list_block[tool.DOS_PAIRS_AT + 2 * pair:tool.DOS_PAIRS_AT + 2 * pair + 2] = bytes(
            (track, sector))
    at = tool.dos_offset(list_track, list_number)
    image[at:at + 256] = list_block
    for index, (track, sector) in enumerate(positions[1:]):
        at = tool.dos_offset(track, sector)
        image[at:at + 256] = padded[index * 256:(index + 1) * 256]

    catalog_track, catalog_sector, entry_at = slot
    catalog_name = bytes(char | 0x80 for char in name.encode("ascii")).ljust(30, b"\xA0")
    entry = (bytes((list_track, list_number, 0x00)) + catalog_name
             + len(positions).to_bytes(2, "little"))
    at = tool.dos_offset(catalog_track, catalog_sector) + entry_at
    image[at:at + len(entry)] = entry


def build_standalone(build_dir):
    generate_tables(build_dir)
    origin, code, labels, listing = assemble(load_source(ROOT / "fddtest.asm", build_dir))
    if origin != ORIGIN or len(code) > MAX_SIZE:
        raise ValueError("unexpected code range")
    verify_sector(code, labels)
    verify_write_timing(code, labels)
    (build_dir / "FDDTEST.bin").write_bytes(code)
    (build_dir / "FDDTEST.lst").write_text("\n".join(listing) + "\n", encoding="utf-8")
    (build_dir / "FDDTEST.sym").write_text("".join(
        "%s = $%04X\n" % (name, value) for name, value in sorted(labels.items())),
        encoding="ascii")
    (build_dir / "FDDTEST.txt").write_text(
        monitor_cheat_sheet(origin, code), encoding="utf-8")
    print("assembled %d bytes at $%04X-$%04X; record and write timing verified"
          % (len(code), origin, origin + len(code) - 1))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    standalone = sub.add_parser("build")
    standalone.add_argument("--build-dir", type=Path, default=ROOT / "build")
    prep = sub.add_parser("prepare")
    prep.add_argument("--base", type=Path, required=True)
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--build-dir", type=Path, required=True)
    add = sub.add_parser("add-files")
    add.add_argument("--dsk", type=Path, required=True)
    add.add_argument("--build-dir", type=Path, required=True)
    add.add_argument("--converter-dir", type=Path, required=True)
    options = parser.parse_args()
    if options.command == "build":
        build_standalone(options.build_dir)
    elif options.command == "prepare":
        prepare_folder(options.base, options.out, options.build_dir)
    else:
        add_files(options.dsk, options.build_dir, options.converter_dir)


if __name__ == "__main__":
    main()
