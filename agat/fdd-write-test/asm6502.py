#!/usr/bin/env python3
"""A small two-pass 6502 assembler for the Agat test programs."""

# Written with the help of Kimi Code.

import re


OPCODES = {
    "ADC": {"imm": 0x69, "zp": 0x65, "abs": 0x6D, "absx": 0x7D},
    "AND": {"imm": 0x29, "zp": 0x25, "abs": 0x2D, "absx": 0x3D},
    "ASL": {"acc": 0x0A, "zp": 0x06, "abs": 0x0E},
    "BCC": {"rel": 0x90},
    "BCS": {"rel": 0xB0},
    "BEQ": {"rel": 0xF0},
    "BIT": {"zp": 0x24, "abs": 0x2C},
    "BMI": {"rel": 0x30},
    "BNE": {"rel": 0xD0},
    "BPL": {"rel": 0x10},
    "CLC": {"imp": 0x18},
    "CLD": {"imp": 0xD8},
    "CLI": {"imp": 0x58},
    "CLV": {"imp": 0xB8},
    "CMP": {"imm": 0xC9, "zp": 0xC5, "abs": 0xCD, "absx": 0xDD, "absy": 0xD9,
        "indy": 0xD1},
    "CPX": {"imm": 0xE0, "zp": 0xE4, "abs": 0xEC},
    "CPY": {"imm": 0xC0, "zp": 0xC4, "abs": 0xCC},
    "DEC": {"zp": 0xC6, "abs": 0xCE},
    "DEX": {"imp": 0xCA},
    "DEY": {"imp": 0x88},
    "EOR": {"imm": 0x49, "zp": 0x45, "abs": 0x4D, "absx": 0x5D, "absy": 0x59},
    "INC": {"zp": 0xE6, "abs": 0xEE},
    "INX": {"imp": 0xE8},
    "INY": {"imp": 0xC8},
    "JMP": {"abs": 0x4C, "ind": 0x6C},
    "JSR": {"abs": 0x20},
    "LDA": {"imm": 0xA9, "zp": 0xA5, "zpx": 0xB5, "abs": 0xAD, "absx": 0xBD,
        "absy": 0xB9, "indy": 0xB1},
    "LDX": {"imm": 0xA2, "zp": 0xA6, "abs": 0xAE},
    "LDY": {"imm": 0xA0, "zp": 0xA4, "abs": 0xAC, "zpx": 0xB4, "absx": 0xBC},
    "LSR": {"acc": 0x4A, "zp": 0x46, "abs": 0x4E, "absx": 0x5E},
    "NOP": {"imp": 0xEA},
    "ORA": {"imm": 0x09, "zp": 0x05, "abs": 0x0D, "absx": 0x1D},
    "PHA": {"imp": 0x48},
    "PHP": {"imp": 0x08},
    "PLA": {"imp": 0x68},
    "PLP": {"imp": 0x28},
    "ROL": {"acc": 0x2A, "zp": 0x26, "abs": 0x2E, "absx": 0x3E},
    "ROR": {"acc": 0x6A, "zp": 0x66, "abs": 0x6E, "absx": 0x7E},
    "RTI": {"imp": 0x40},
    "RTS": {"imp": 0x60},
    "SBC": {"imm": 0xE9, "zp": 0xE5, "abs": 0xED, "absx": 0xFD},
    "SEC": {"imp": 0x38},
    "SEI": {"imp": 0x78},
    "STA": {"zp": 0x85, "zpx": 0x95, "abs": 0x8D, "absx": 0x9D,
        "absy": 0x99, "indy": 0x91},
    "STX": {"zp": 0x86, "abs": 0x8E},
    "STY": {"zp": 0x84, "abs": 0x8C, "zpx": 0x94},
    "TAX": {"imp": 0xAA},
    "TAY": {"imp": 0xA8},
    "TSX": {"imp": 0xBA},
    "TXA": {"imp": 0x8A},
    "TXS": {"imp": 0x9A},
    "TYA": {"imp": 0x98},
}

SIZES = {"imp": 1, "acc": 1, "imm": 2, "zp": 2, "zpx": 2, "zpy": 2,
    "abs": 3, "absx": 3, "absy": 3, "ind": 3, "indx": 2, "indy": 2, "rel": 2}


def expression(text, labels, pass_number):
    text = text.strip()
    unary = ""
    if text.startswith(("<", ">", "^")):
        unary, text = text[0], text[1:].strip()

    def replace(match):
        name = match.group(0).upper()
        if name in labels:
            return str(labels[name])
        if pass_number == 2:
            raise ValueError("undefined symbol " + name)
        return "0x8000"

    replaced = re.sub(r"(?<!\$)\b[A-Za-z_][A-Za-z0-9_]*\b", replace, text)
    replaced = re.sub(r"\$([0-9A-Fa-f]+)", r"0x\1", replaced)
    if not re.fullmatch(r"[0-9A-Fa-fxX+\-*/%() &|]+", replaced):
        raise ValueError("bad expression " + text)
    value = eval(replaced, {"__builtins__": {}}, {})
    if unary == "<":
        value &= 0xFF
    elif unary == ">":
        value = (value >> 8) & 0xFF
    elif unary == "^":
        value = (value >> 16) & 0xFF
    return value


def instruction(line, labels, pass_number):
    match = re.match(r"([A-Z]{3})(?:\s+(.*))?$", line)
    if not match or match.group(1) not in OPCODES:
        raise ValueError("unknown instruction " + line)
    mnemonic, operand = match.group(1), (match.group(2) or "").strip()
    modes = OPCODES[mnemonic]
    if not operand:
        mode, target = "imp", None
    elif operand == "A" and "acc" in modes:
        mode, target = "acc", None
    elif operand.startswith("#"):
        mode, target = "imm", operand[1:]
    elif re.fullmatch(r"\([^()]+,\s*X\)", operand, re.I):
        mode, target = "indx", operand[1:-3]
    elif re.fullmatch(r"\([^()]+\),\s*Y", operand, re.I):
        mode, target = "indy", operand[1:-3]
    elif re.fullmatch(r"\([^()]+\)", operand):
        mode, target = "ind", operand[1:-1]
    elif re.search(r",\s*X$", operand, re.I):
        target = operand[:operand.rfind(",")]
        value = expression(target, labels, pass_number)
        mode = "zpx" if value < 0x100 and "zpx" in modes else "absx"
    elif re.search(r",\s*Y$", operand, re.I):
        target = operand[:operand.rfind(",")]
        value = expression(target, labels, pass_number)
        mode = "zpy" if value < 0x100 and "zpy" in modes else "absy"
    elif "rel" in modes:
        mode, target = "rel", operand
    else:
        value = expression(operand, labels, pass_number)
        mode = "zp" if value < 0x100 and "zp" in modes else "abs"
        target = operand
    if mode not in modes:
        raise ValueError("bad addressing mode " + line)
    size = SIZES[mode]
    if pass_number == 1:
        return bytes(size)
    opcode = modes[mode]
    if mode in ("imp", "acc"):
        return bytes((opcode,))
    value = expression(target, labels, pass_number)
    if mode == "rel":
        value -= labels["*"] + 2
        if not -128 <= value <= 127:
            raise ValueError("branch out of range " + line)
        value &= 0xFF
    if size == 2:
        if not 0 <= value <= 0xFF:
            raise ValueError("byte out of range " + line)
        return bytes((opcode, value))
    if not 0 <= value <= 0xFFFF:
        raise ValueError("word out of range " + line)
    return bytes((opcode, value & 0xFF, value >> 8))


def data_bytes(directive, argument, labels, pass_number):
    values = [part.strip() for part in argument.split(",")]
    if directive == ".byte":
        data = bytes(expression(part, labels, pass_number) for part in values)
    elif directive == ".word":
        data = b"".join(expression(part, labels, pass_number).to_bytes(2, "little")
            for part in values)
    else:
        raise ValueError("unknown directive " + directive)
    return data


def assemble(source):
    labels = {}
    prepared = []
    pc = None
    origin = None
    for number, raw in enumerate(source.splitlines(), 1):
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        inline = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", line)
        if inline:
            if pc is None:
                raise ValueError("label before .org at line %d" % number)
            labels[inline.group(1).upper()] = pc
            prepared.append((number, inline.group(1) + ":", pc, "label", None, 0))
            line = inline.group(2).strip()
            if not line:
                continue
        constant = re.match(r"^([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)$", line)
        if constant:
            labels[constant.group(1).upper()] = expression(constant.group(2), labels, 1)
            prepared.append((number, line, pc, "constant", None, 0))
            continue
        if line.startswith(".org"):
            argument = line.split(None, 1)[1]
            pc = expression(argument, labels, 1)
            if origin is None:
                origin = pc
            prepared.append((number, line, pc, "org", argument, 0))
            continue
        if pc is None:
            raise ValueError("code before .org at line %d" % number)
        labels["*"] = pc
        if line.startswith("."):
            parts = line.split(None, 1)
            directive = parts[0]
            argument = parts[1] if len(parts) > 1 else ""
            data = data_bytes(directive, argument, labels, 1)
            kind = directive
        else:
            data = instruction(line.upper(), labels, 1)
            kind = "code"
        prepared.append((number, line, pc, kind, line, len(data)))
        pc += len(data)
    if origin is None:
        raise ValueError("no origin")

    output = bytearray()
    listing = []
    for number, line, address, kind, argument, size in prepared:
        labels["*"] = address
        if kind in ("label", "constant"):
            listing.append("%04X %s" % (address, line))
            continue
        if kind == "org":
            address = expression(argument, labels, 2)
            current = origin + len(output)
            if address < current:
                raise ValueError("backward .org at line %d" % number)
            output.extend(bytes(address - current))
            listing.append("%04X %s" % (address, line))
            continue
        if kind in (".byte", ".word"):
            directive, argument = line.split(None, 1)
            data = data_bytes(directive, argument, labels, 2)
        else:
            data = instruction(line.upper(), labels, 2)
        if len(data) != size:
            raise ValueError("instruction size changed at line %d" % number)
        if address != origin + len(output):
            raise ValueError("discontinuous output at line %d" % number)
        output.extend(data)
        listing.append("%04X %s %s" % (address, data.hex(" ").upper(), line))
    return origin, bytes(output), labels, listing
