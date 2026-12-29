# Minimal 6502 executor contract

Status: proposed interface, not an implemented executor. `fdc_to_idc34.py` converts an existing bus trace but does not execute `IKP1.bin`. No external package is required or assumed.

## Interface

The executor calls the host on every 6502 bus cycle, including dummy and internal accesses:

```c
struct agat6502_bus {
    void *context;
    void (*before_cycle)(void *context, uint64_t time_ns);
    uint8_t (*read)(void *context, uint16_t address, uint64_t time_ns);
    void (*write)(void *context, uint16_t address, uint8_t value, uint64_t time_ns);
};
```

The executor owns the program counter, registers, flags, stack pointer and cycle time. Host memory and devices are reached only through `read()` and `write()`. The callback time is the current bus cycle, not the instruction start or end.

A cycle has this order:

1. `before_cycle(time_ns)` advances the stand and applies every pending RDATA/WPR event whose timestamp is at most `time_ns`.
2. The executor performs the bus access and calls `read()` or `write()` with that same `time_ns`.
3. The next cycle starts at `time_ns + 1000` for the Agat-7's 1 MHz CPU.

`before_cycle()` must also run on cycles without a controller access. Otherwise virtual USB delays and firmware IRQs cannot advance while the CPU executes unrelated code.

The implementation must preserve NMOS 6502 bus behavior that can reach the controller: indexed dummy reads, read-modify-write dummy writes, page-crossing cycles and branch timing. An instruction-level callback carrying only the final address is not sufficient. This test does not need IRQ/NMI delivery; unsupported instructions and BRK must produce a fault instead of being skipped.

## Start and completion

Load `program.path` from the manifest at `program.load_address`. Start directly at `program.entry`; do not run a reset sequence or a BASIC loader. Initial registers are A=X=Y=0, S=`$FF`, P=`$24`. The test executes SEI itself.

Run until the instruction boundary where PC equals `completion.terminal_address`. At that point the done byte at `completion.done_address` must be 1 for PASS or 2 for FAIL. Any other value is an error. The terminal point follows motor shutdown, zero-page restoration and the done-byte write; it precedes the final CLI/RTS. A runner may stop there without needing a synthetic return address.

A timeout uses `completion.timeout_ns`. A result of 2 is a completed test failure; timeout, unsupported opcode, invalid bus behavior or terminal PC with a zero done byte are runner failures.

## RD/WPR and the Agat controller

RDATA/WPR events are inputs to the Agat controller model, not CPU-visible bytes by themselves. The host bus adapter must model the Agat read latch and return the byte that the real controller places on the 6502 bus. In particular, RDATA is not returned as a bare 0 or 1 from `$C0BC`.

The controller model must handle the 4 us read cells, synchronization bytes and byte-ready behavior expected by IKP. A read of the write-protect switch returns the protected state in bit 7. The writable test image has WPR low.

## Trace output

A noninteractive debugging run can emit JSONL directly from `read()` and `write()`:

```json
{"time_ns":2000,"op":"write","address":"0xC0BF","value":0}
{"time_ns":3000,"op":"read","address":"0xC0BC","value":0}
```

`value` in a read record is the byte returned to the CPU. Add an `end` record at normal completion or timeout. `fdc_to_idc34.py` can then produce the queued ffemu stream without any manual emulator actions.

An interactive integration should bypass JSONL and translate controller accesses directly into the same IDC-34 state changes. The recorded trace remains useful for replay and comparison, but is not a substitute for live RD/WPR feedback.
