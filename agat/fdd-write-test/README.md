# Agat-7 IKP one-track write test

This test runs genuine relocated IKP 6502 routines. It reads track 10, initializes its deterministic template only if the data differ, reads it again, writes track 11, reads it back and verifies every byte. The same machine code is used for the AT415 and AT32F435 stands.

The current scenario rewrites data fields on formatted tracks. It does not format a virgin track: the extracted IKP sector writer looks for an existing address field before writing data.

## Build

Run from this directory:

```bash
python build_ikp1.py
```

The default SuperDOS source is `C:/Retro/comps/agat/Software/ya_sd/Collections/Frolov/superdos.NIC`. Override it with `--base PATH` or `SUPERDOS_IMAGE`.

Build products are written to `build/`:

- `IKP1.DSK` is the bootable real-machine and eCat3 image.
- `IKP1.bin` is the raw 6502 code loaded at `$6000`.
- `IKP1.lst` and `IKP1.sym` are the assembly listing and symbols.
- `manifest.json` describes the stand contract, completion state and expected initialization.
- `expected-map.json` contains input and expected SHA-256 hashes for each physical sector of tracks 10 and 11. Track hashes cover the sixteen decoded 256-byte payloads in physical order, not gaps or sync bytes.

`ikp1.asm` is the only program source. `asm6502.py` assembles it on the host; no BASIC `DATA` statements or opaque machine-code blocks are used. On the real machine, `AUTOEXEC` loads `ASSM.BIN`, calls `$6000` and reports the result.

## Completion state

The result bytes are `$5D00`: 0 while running, 1 for PASS, 2 for FAIL; `$5D01`: 1 if track 10 was initialized; `$5D02`: failing stage; `$5D04`: failing or current sector. Stage 5 is the initial source read, 1 is source initialization, 2 is the source verification pass, 3 is the target write and 4 is the target read/verification pass.

`PASS` is written only after the motor is off and the saved zero page is restored. `completion.terminal_address` in the manifest is the final `CLI/RTS` point. A runner should use it together with the done byte and timeout, not sample the initially zero status memory.

## Verify in eCat3

```bash
python verify_ikp1.py
python verify_ikp1.py --prepared-source
```

The first run must initialize the blank source template; the second must not. Both check all sixteen physical sectors on tracks 10 and 11, their address fields and hashes, normal BASIC return, stack balance and motor shutdown. All sectors outside the expected source initialization and target write must remain unchanged.

eCat3 currently cannot export this drive's in-memory result as NIC, and its DSK export rejects the test image. Verification therefore decodes the actual raw track dumps captured from eCat3 and compares every other sector with the unchanged input DSK. No saved eCat3 result is claimed.

## FDC bus trace to IDC-34 events

`fdc_to_idc34.py` converts a completed timestamped 6502 bus trace into the ffemu text command stream. It does not execute 6502 code and does not replace interactive RD/WPR feedback. `EXECUTOR.md` specifies the proposed cycle-accurate executor interface; that component is not implemented yet.

Input is ASCII JSONL, one access per line:

```json
{"time_ns":2000,"op":"write","address":"0xC0BF","value":0}
{"time_ns":3000,"op":"write","address":"0xC0BD","value":213}
{"type":"end","time_ns":40000}
```

`time_ns` is a nondecreasing integer. `op` is `read` or `write`; both can trigger controller switches. `address` and `value` accept JSON integers, `0x` hexadecimal strings or `$` hexadecimal strings. Accesses outside `$C0B0-$C0BF` are ignored. An optional `end` record determines the final `run-to` time.

Run from this directory:

```bash
python fdc_to_idc34.py bus.jsonl events.txt
```

Output uses the queued event protocol:

```text
fdd-set 0x001 1
fdd-event 2000 0x101 1
fdd-event 5000 0x101 0
run-to 40000
```

All changes with the same `time_ns` are coalesced into one final mask and WDATA level. The time-zero state is set by `fdd-set`; every later event is one `fdd-event <time_ns> <mask> <wdata>` with a strictly increasing time. There are no `run-to` commands between events. At most 1000 events are queued before `run-to <last_event_t>` drains them, and the final `run-to end_time_ns` terminates the stream.

The mask is logical: DE `0x001`, PH0..PH3 `0x010..0x080`, WRQ `0x100`. WDATA is a separate physical level, initially and idly 1. Each written data byte is serialized MSB first into 4000 ns cells; a 1 bit toggles WDATA at the end of its cell. Normal bytes start 32000 ns apart, while extra time before a sync byte leaves its two zero cells. Valid IKP code can load the next byte 31000 ns after the previous one, so overlapping schedules are retained and merged by timestamp without rounding to a 32000 ns grid. Simultaneous transitions cancel by parity; all other transitions survive. Removing WRQ or DE still discards future transitions of the active write. The one-drive test rejects drive 2 selection.

The runner must provide `event rdata <time_ns> <level>` and `event wpr <time_ns> <level>` for interactive execution. RDATA is physically idle high and pulses low; WPR is low for the writable Apple2 image.
