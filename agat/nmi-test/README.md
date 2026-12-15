# Agat-7 NMI frequency test (NMIFREQ)

An automatic probe that measures the Agat-7 NMI frequency against the hardware IRQ timer, with no stopwatch, sound signals or graphics needed. On the author's Agat-7 it measures about 400 NMI/s (8 NMI pulses per 20 ms video frame), while SuperDOS documentation and eCat3 assume 50 NMI/s (1 per frame).

## Source files

- `nmifreq.asm` - the 6502 machine-code probe loaded at `$6000`. It runs four measurement phases, draws the 32x32 text report (green text, white numbers, cyan saving indicator, yellow or red write status) and copies the 32-line report text into a buffer at `$5400`. `AUTOEXEC` then writes `REPORT.T` one 33-byte row per `CALL 24585` through the `CSW` vector (`$36/$37`), returning to BASIC between rows.
- `asm6502.py` - a small two-pass 6502 assembler used by the build script.
- `build_nmifreq.py` - assembles `nmifreq.asm`, patches `ASSM.BIN` and tokenizes `AUTOEXEC` on an unpacked SuperDOS folder, then adds `NMISRC.T`, `README.T` and an empty `REPORT.T` to the packed `.dsk`.
- `build.sh` - builds `NMIFREQ.dsk`, `NMIFREQ.hfe` (for FlashFloppy A2) and `NMIFREQ.nic` (for SDISK//) into `build/` (or a directory given as the second argument).

## Building

Requires Python 3, `apple2_conv.py` from the repository root, and a SuperDOS boot image containing `ASSM.BIN`. The base image is not part of this repository.

```bash
./build.sh /path/to/SUPERDOS.hfe
```

If no image is given, `build.sh` uses `$SUPERDOS_IMAGE`, or `/c/Retro/comps/agat/selected/SUPERDOS.hfe` when present. On Windows run it from MSYS2 Bash or Git Bash.

## Disk images

- `NMIFREQ.hfe` - HxC HFE image with the raw Agat-7 140K GCR bitstream (250 kbit/s, 35 tracks x 16 sectors). For the official FlashFloppy 3.44 Apple II firmware and newer builds, with write-back into the image.
- `NMIFREQ.nic` - SDISK// nibble image (35 tracks x 16 sectors). For SDISK// (which does not read HFE) and newer FlashFloppy Apple II builds.

## Running on the Agat-7

Boot the disk on an Agat-7 with SuperDOS and leave the disk writable. The measurement runs automatically in about 5-6 seconds, followed by about 20-30 seconds of saving the report files. The final 32x32 screen then remains static indefinitely; reset the machine to leave the test.

The test measures:

1. 128 NMI events and counts exact IRQ low-pulse edges using `CLI; NOP; SEI` polling.
2. 400 IRQ pulses and counts NMI events in that window.
3. NMI events during a calibrated ~1 second CPU delay with a minimal `INC`+`RTI` handler; this gives the NMI frequency in Hz.
4. 16 consecutive NMI timestamps in a free-running 16-bit counter (one tick = 18 CPU cycles). The first NMI edge arms the counter and zeroes it, so every recorded delta is a full inter-NMI interval.

The final screen shows the main text in green and the numeric results in bright white:

- NMI frequency in Hz (50 Hz is standard; ~400 Hz means 8 NMI pulses per video frame).
- Average NMI/IRQ ratio (0.100 is standard for a 50 Hz NMI against a 500 Hz timer).
- NMI events per 10 IRQ pulses.
- The `SNAP`/`DELTA` table (rows 16-31): raw 16-bit tick timestamps at each NMI and the elapsed ticks since the previous NMI. Uniform deltas indicate a steady clock; short deltas with one longer gap per eight events indicate a burst inside each 20 ms frame.

While saving, row 10 shows `ИДЕТ ЗАПИСЬ РЕЗУЛЬТАТОВ` in cyan. `AUTOEXEC` deletes any previous `REPORT.T` and `LOG.B` before saving the new ones, then replaces the cyan line with the final status:

- Yellow `ЗАПИСАНЫ LOG.B И REPORT.T`: both result files were saved.
- Red `ОШИБКА ЗАПИСИ LOG.B!`: write error (for example, a write-protected or full disk).

Files on the diskette:

- `REPORT.T` (text, 1056 bytes): the exact 32-line text of the results screen, with a single `$8D` line ending per row.
- `LOG.B` (binary, 256 bytes): raw counters, vectors and the 16 NMI timestamps, laid out as below.
- `NMISRC.T` (text): the full assembly source of the machine-code probe.
- `README.T` (text): a brief Russian guide to the files and the boot chain.

## `LOG.B` layout

- `$00-$0F`: original `$03F0-$03FF`
- `$10-$15`: original `$FFFA-$FFFF`
- `$16`: initial processor status
- `$20-$21`: NMI/IRQ ratio x1000 (phase 1)
- `$22-$23`: NMI/IRQ ratio x1000 (phase 2)
- `$24-$25`: average NMI/IRQ ratio x1000
- `$26`: NMI per 10 IRQ pulses x10
- `$28-$29`: polling-loop iterations per 128 NMIs, scaled to cycles per NMI
- `$2A-$2B`: measured NMI frequency in Hz
- `$43`: initial stack pointer
- `$4E`: initial `$45` value
- `$50`: original `$C200` ROM-card port value
- `$7F`: `$A5` completion marker
- `$80-$8F`: low bytes of the 16 NMI timestamps
- `$90-$9F`: high bytes of the 16 NMI timestamps
