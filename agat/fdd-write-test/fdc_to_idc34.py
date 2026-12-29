#!/usr/bin/env python3
"""Convert timestamped Agat FDC bus accesses to the ffemu IDC-34 event stream."""

# Written with the help of Kimi Code.

import argparse
import json
from pathlib import Path


PHASE_BITS = (0x010, 0x020, 0x040, 0x080)
DE = 0x001
WRQ = 0x100


def number(value):
    if isinstance(value, int):
        return value
    if value.startswith("$"):
        return int(value[1:], 16)
    return int(value, 0)


class Converter:
    def __init__(self, bit_cell_ns):
        if bit_cell_ns <= 0:
            raise ValueError("bit cell duration must be positive")
        self.bit_cell_ns = bit_cell_ns
        self.mask = DE
        self.wdata = 1
        self.controls = []
        self.bytes = []
        self.session = 0
        self.session_ends = {}
        self.data_end_ns = 0
        self.last_time_ns = 0
        self.end_time_ns = 0

    def enabled(self, mask=None):
        if mask is None:
            mask = self.mask
        return bool(mask & DE) and bool(mask & WRQ)

    def set_mask(self, time_ns, mask):
        if mask == self.mask:
            return
        was_enabled = self.enabled()
        enabled = self.enabled(mask)
        if was_enabled and not enabled:
            self.session_ends[self.session] = time_ns
            self.session += 1
            self.data_end_ns = 0
        elif enabled and not was_enabled:
            self.data_end_ns = 0
        self.mask = mask
        self.controls.append((time_ns, len(self.controls), mask))

    def write_byte(self, time_ns, value):
        if not self.enabled():
            return
        self.bytes.append((time_ns, value, self.session))
        self.data_end_ns = max(self.data_end_ns, time_ns + 8 * self.bit_cell_ns)

    def access(self, time_ns, operation, address, value):
        if not 0xC0B0 <= address <= 0xC0BF:
            return
        offset = address & 0x0F
        if offset < 8:
            phase = offset >> 1
            mask = self.mask
            if offset & 1:
                mask |= PHASE_BITS[phase]
            else:
                mask &= ~PHASE_BITS[phase]
            self.set_mask(time_ns, mask)
        elif offset in (8, 9):
            mask = self.mask | DE if offset == 9 else self.mask & ~DE
            self.set_mask(time_ns, mask)
        elif offset in (10, 11):
            if offset == 11:
                raise ValueError("the one-drive test cannot select drive 2")
        elif offset == 13:
            if operation == "write":
                self.write_byte(time_ns, value)
        elif offset == 14:
            self.set_mask(time_ns, self.mask & ~WRQ)
        elif offset == 15:
            self.set_mask(time_ns, self.mask | WRQ)

    def read(self, source):
        for line_number, raw in enumerate(source.splitlines(), 1):
            if not raw.strip():
                continue
            record = json.loads(raw)
            time_ns = number(record["time_ns"])
            if time_ns < self.last_time_ns:
                raise ValueError("time goes backward at line %d" % line_number)
            self.last_time_ns = time_ns
            if record.get("type") == "end":
                self.end_time_ns = time_ns
                continue
            operation = record["op"]
            if operation not in ("read", "write"):
                raise ValueError("unknown operation at line %d" % line_number)
            address = number(record["address"])
            value = number(record.get("value", 0))
            if not 0 <= value <= 0xFF:
                raise ValueError("value is not a byte at line %d" % line_number)
            self.access(time_ns, operation, address, value)
        self.end_time_ns = max(self.end_time_ns, self.last_time_ns, self.data_end_ns)

    def events(self):
        transition_parity = {}
        for start, value, session in self.bytes:
            end = self.session_ends.get(session, self.end_time_ns)
            for index in range(8):
                time_ns = start + (index + 1) * self.bit_cell_ns
                if time_ns > end:
                    break
                if value & (0x80 >> index):
                    transition_parity[time_ns] = not transition_parity.get(time_ns, False)
        # Overlapping schedules keep their cells; simultaneous reversals cancel.
        transitions = sorted(time_ns for time_ns, odd in transition_parity.items() if odd)
        events = [(time_ns, order, mask, False)
            for time_ns, order, mask in self.controls]
        events.extend((time_ns, len(self.controls) + index, None, True)
            for index, time_ns in enumerate(transitions))
        events.sort(key=lambda event: (event[0], event[1]))
        result = [(0, DE, 1)]
        wdata = self.wdata
        for time_ns, _, mask, transition in events:
            if transition:
                wdata ^= 1
            elif mask is not None:
                self.mask = mask
            result.append((time_ns, self.mask, wdata))
        return result

    def text(self):
        coalesced = {}
        for time_ns, mask, wdata in self.events():
            coalesced[time_ns] = (mask, wdata)
        initial = coalesced.pop(0, (DE, 1))
        lines = ["fdd-set 0x%03X %d" % initial]
        packet_size = 0
        for time_ns in sorted(coalesced):
            mask, wdata = coalesced[time_ns]
            lines.append("fdd-event %d 0x%03X %d" % (time_ns, mask, wdata))
            packet_size += 1
            if packet_size == 1000:
                lines.append("run-to %d" % time_ns)
                packet_size = 0
        lines.append("run-to %d" % self.end_time_ns)
        return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="timestamped FDC bus accesses as JSONL")
    parser.add_argument("output", type=Path, help="ffemu command stream")
    parser.add_argument("--bit-cell-ns", type=int, default=4000)
    options = parser.parse_args()
    converter = Converter(options.bit_cell_ns)
    converter.read(options.input.read_text(encoding="ascii"))
    options.output.write_text(converter.text(), encoding="ascii")


if __name__ == "__main__":
    main()
