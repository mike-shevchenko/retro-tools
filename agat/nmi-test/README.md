# Agat-7 NMI frequency test (NMIFREQ)

An automatic probe that measures the Agat-7 NMI frequency against the hardware IRQ timer, with no stopwatch, sound signals or graphics needed. On the author's Agat-7 it measures about 400 NMI/s (8 NMI pulses per 20 ms video frame), while SuperDOS documentation and eCat3 assume 50 NMI/s (1 per frame).

## Files

- `nmifreq.asm` - the 6502 machine-code probe loaded at `$6000`. It runs three measurement phases, draws the 32x32 text report (green text, white numbers, cyan saving indicator, yellow or red write status) and dumps the 25-line screen text through the `CSW` vector (`$36/$37`) after SuperDOS `WRITE FREQREP.T`.
- `asm6502.py` - a small two-pass 6502 assembler used by the build script.
- `build_nmifreq.py` - assembles `nmifreq.asm`, patches `ASSM.BIN` and tokenizes `AUTOEXEC` on an unpacked SuperDOS folder, then adds `NMISRC.T`, `README.T` and an empty `FREQREP.T` to the packed `.dsk`.
- `build.sh` - builds `NMIFREQ.dsk`, `NMIFREQ.hfe` (for FlashFloppy A2) and `NMIFREQ.nic` (for SDISK//) into `build/` (or a directory given as the second argument).
- `NMIFREQ-README.txt` - usage notes and the `FREQLOG.B` byte layout, copied next to the built images.

## Building

Requires Python 3, `apple2_disk_converter.py` from the repository root, and a SuperDOS boot image containing `ASSM.BIN`. The base image is not part of this repository.

```bash
./build.sh /path/to/SUPERDOS.hfe
```

If no image is given, `build.sh` uses `$SUPERDOS_IMAGE`, or `/c/Retro/comps/agat/selected/SUPERDOS.hfe` when present. On Windows run it from MSYS2 Bash or Git Bash.

## Running on the Agat-7

Boot `NMIFREQ.hfe` (FlashFloppy) or `NMIFREQ.nic` (SDISK//) and leave the disk writable. After about 5-6 seconds of measurement and 10-15 seconds of saving, the final report stays on screen. The disk receives `FREQREP.T` (825 bytes, the 25-line screen text), `FREQLOG.B` (256 bytes of raw counters and vectors), and keeps the `NMISRC.T` assembly source and `README.T` guide.
