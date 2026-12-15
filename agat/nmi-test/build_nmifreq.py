#!/usr/bin/env python3
"""Prepare the NMIFREQ SuperDOS folder and add its report files to the packed disk."""
# Written with the help of Kimi Code.

import argparse
import json
import math
from pathlib import Path
import re
import shutil
import sys

import asm6502

ROOT = Path(__file__).resolve().parent
KOI7_CAPITALS = (
    "\u042e\u0410\u0411\u0426\u0414\u0415\u0424\u0413\u0425\u0418\u0419\u041a\u041b\u041c"
    "\u041d\u041e\u041f\u042f\u0420\u0421\u0422\u0423\u0416\u0412\u042c\u042b\u0417\u0428"
    "\u042d\u0429\u0427\u042a"
)
KOI7_SMALL = KOI7_CAPITALS.lower()

README_TEXT = """ПУТЕВОДИТЕЛЬ ПО ФАЙЛАМ ДИСКЕТЫ NMIFREQ

Назначение:
Автоматический замер частоты немаскируемых прерываний (NMI)
процессора Агата-7 по аппаратному таймеру IRQ. Секундомер не нужен.

Кто кого запускает:
1. SuperDOS при загрузке запускает программу AUTOEXEC (бейсик).
2. AUTOEXEC загружает машинный код ASSM.BIN по адресу $6000
   и вызывает его командой CALL 24576.
3. Машинный код измеряет NMI и IRQ, рисует отчёт на экране,
   копирует его текст (32 строки) в буфер $5400 и выводит голубую
   надпись ИДЕТ ЗАПИСЬ РЕЗУЛЬТАТОВ в строке 10 (в файлы она не попадает).
4. AUTOEXEC открывает REPORT.T на запись и в цикле 32 раза вызывает
   CALL 24585, выводящий по одной строке (32 символа + $8D) через $36.
5. AUTOEXEC записывает сырые счётчики и метки NMI в LOG.B (BSAVE)
   и вызывает CALL 24579, показывающий жёлтый или красный статус.

Файлы на дискете:
- AUTOEXEC - стартовая программа на бейсике SuperDOS.
- ASSM.BIN - скомпилированный машинный код (загружается в $6000).
- NMISRC.T - исходник ассемблера для ASSM.BIN (nmifreq.asm).
  Транслируется на ПК скриптом build_nmifreq.py, не на Агате.
- REPORT.T - текстовая копия итогового экрана (32 строки,
  заполняется при прогоне теста).
- LOG.B - двоичный журнал счётчиков, векторов и меток NMI (256 байт,
  создаётся при прогоне теста).
- README.T  - этот путеводитель.

Как прочитать текстовые файлы:
На ПК распакуйте образ командой:
  apple2-conv unpack NMIFREQ.hfe
Рядом с каждым файлом .T появится читаемый текстовый файл .txt.

Что означает результат:
- 50 ГЦ (отношение NMI/IRQ 0.100) - стандартная частота NMI.
- Около 400 ГЦ - восемь импульсов NMI на каждый кадр 20 мс.
- В таблице SNAP/DELTA (1 тик = 18 тактов) виден порядок прихода NMI:
  равномерные интервалы или пачка импульсов внутри одного кадра.
"""

AUTOEXEC = """5 LOMEM: $2000: HIMEM: $3000
10 POKE 34,0
15 ONERR GOTO 900
16 POKE 12817,1:PRINT CHR$ (4);"DELETE REPORT.T"
17 POKE 12817,2:PRINT CHR$ (4);"DELETE LOG"
18 POKE 12817,0
20 PRINT CHR$ (4);"BLOAD ASSM.BIN"
30 CALL 24576
35 PRINT CHR$ (4);"OPEN REPORT.T"
36 PRINT CHR$ (4);"WRITE REPORT.T"
37 FOR R=0 TO 31:POKE 12816,R:CALL 24585:NEXT R
38 PRINT CHR$ (4);"CLOSE"
45 PRINT CHR$ (4);"BSAVE LOG,A$5000,L$100"
50 CALL 24579
900 IF PEEK (12817)=1 THEN POKE 12817,0:PRINT CHR$ (4);"CLOSE":GOTO 17
902 IF PEEK (12817)=2 THEN POKE 12817,0:PRINT CHR$ (4);"CLOSE":GOTO 18
905 POKE 12820,1
910 CALL 24579
"""


def encode_char(char):
    if char in KOI7_CAPITALS:
        return 0xE0 + KOI7_CAPITALS.index(char)
    if char in KOI7_SMALL:
        return 0x60 + KOI7_SMALL.index(char)
    if char.isascii():
        return ord(char) | 0x80
    raise ValueError("unsupported character " + repr(char))


def row_bytes(text, attr):
    if len(text) > 32:
        raise ValueError("row longer than 32 chars: " + text)
    data = bytearray()
    for char in text:
        data.extend((encode_char(char), attr))
    data.extend((b"\xA0" + bytes((attr,))) * (32 - len(text)))
    return bytes(data)


def str_bytes(text):
    return bytes(encode_char(char) for char in text) + b"\x00"


def asm_source_bytes(text):
    text = text.replace("ё", "е").replace("Ё", "Е")
    data = bytearray()
    for char in text.replace("\t", "    "):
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
            raise ValueError("unsupported source character " + repr(char))
    data.append(0)
    return bytes(data)


def directive_data(directive, argument, labels, pass_number):
    if directive == ".row":
        text_arg, attr_arg = argument.rsplit(",", 1)
        return row_bytes(json.loads(text_arg.strip()),
                         asm6502.expression(attr_arg.strip(), labels, pass_number))
    if directive == ".str":
        return str_bytes(json.loads(argument.strip()))
    if directive == ".word":
        words = []
        for part in argument.split(","):
            value = asm6502.expression(part.strip(), labels, pass_number)
            words.extend((value & 0xFF, value >> 8))
        return bytes(words)
    raise ValueError("unknown directive " + directive)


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
            if directive in (".row", ".str", ".word"):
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
        if inline:
            listing.append("%04X %s" % (address, inline.group(1) + ":"))
        if line.startswith((".row", ".str", ".word")):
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


def prepare_folder(base_folder, out_folder, build_dir):
    if out_folder.exists():
        shutil.rmtree(out_folder)
    shutil.copytree(base_folder, out_folder)
    source = (ROOT / "nmifreq.asm").read_text(encoding="utf-8")
    origin, code, labels, listing = assemble(source.splitlines())
    if origin != 0x6000 or origin + len(code) > 0x7800:
        raise ValueError("unexpected code range")
    (build_dir / "NMIFREQ.bin").write_bytes(code)
    (build_dir / "NMIFREQ.lst").write_text("\n".join(listing) + "\n", encoding="utf-8")
    (build_dir / "NMIFREQ.sym").write_text("".join(
        "%s = $%04X\n" % (name, value) for name, value in sorted(labels.items())),
        encoding="ascii")

    metadata_path = out_folder / "disk.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    record = next(item for item in metadata["files"] if item["_name"] == "ASSM.BIN")
    (out_folder / record["path"]).write_bytes(code)
    record["header"] = (b"\x00\x60" + len(code).to_bytes(2, "little")).hex()
    record["_address"] = "$6000"
    metadata_path.write_text(json.dumps(metadata, indent=1) + "\n", encoding="utf-8")
    (out_folder / "files/AUTOEXEC.A.txt").write_text(AUTOEXEC, encoding="ascii")
    print("assembled %d bytes at $%04X-$%04X" % (len(code), origin, origin + len(code) - 1))


def add_text_file(tool, image, name, data):
    """Create or replace a DOS text file of up to 122 sectors in a 35-track DOS-order image."""
    tracks = len(image) // tool.TRACK_BYTES
    dos = tool.read_dos(image, tracks)
    if dos is None:
        raise ValueError("the base image has no DOS 3.3 catalog")
    existing = next((entry for entry in dos.entries if entry.name == name), None)
    if existing is not None:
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


def add_files(dsk_path, build_dir, converter_dir):
    sys.path.insert(0, str(converter_dir))
    import apple2_conv as tool

    image = bytearray(dsk_path.read_bytes())
    label = b""
    if len(image) % tool.TRACK_BYTES:
        label = bytes(image[-tool.AGAT_LABEL_BYTES:])
        del image[-tool.AGAT_LABEL_BYTES:]
    source = (ROOT / "nmifreq.asm").read_text(encoding="utf-8")
    _, _, _, listing = assemble(source.splitlines())
    add_text_file(tool, image, "NMISRC.T", asm_source_bytes(source))
    add_text_file(tool, image, "README.T", asm_source_bytes(README_TEXT))
    add_text_file(tool, image, "REPORT.T", b"")
    dsk_path.write_bytes(bytes(image) + label)
    (build_dir / "NMISRC.T").write_bytes(asm_source_bytes(source))
    (build_dir / "README.T").write_bytes(asm_source_bytes(README_TEXT))
    print("added NMISRC.T, README.T and empty REPORT.T to " + str(dsk_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--base", type=Path, required=True)
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--build-dir", type=Path, required=True)
    add = sub.add_parser("add-files")
    add.add_argument("--dsk", type=Path, required=True)
    add.add_argument("--build-dir", type=Path, required=True)
    add.add_argument("--converter-dir", type=Path, required=True)
    options = parser.parse_args()
    if options.command == "prepare":
        prepare_folder(options.base, options.out, options.build_dir)
    else:
        add_files(options.dsk, options.build_dir, options.converter_dir)


if __name__ == "__main__":
    main()
