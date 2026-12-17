# Agat-7 140K floppy smoke test (FDDTEST)

A 237-byte 6502 machine-code routine that checks whether an Agat-7 floppy drive, its read/write head and the controller-to-drive cabling work, using a disposable 140K floppy and the built-in system monitor. No boot disk, Gotek or BASIC is required for the manual test.

The routine is designed for a specific real-hardware scenario: power on with no floppy inserted (drive latch open), let the stock boot ROM park the head on track 0 and drop to the `*` system monitor, insert a disposable floppy and run the test. It writes two copies of a complete boot sector 0 onto track 0 of drive 1 and returns to the `*` prompt. After a power cycle, the stock `$C300` boot ROM loads the sector, hides the final T in the power-on AGAT banner so that it reads AGA, and drops back into the monitor through the `BRK` byte that follows the payload.

## How it works

- Controller registers are for a 140K controller (`agat-fdc140`, an Apple Disk II 16-sector functional clone) in slot **X3** (`$C0B0-$C0BF`). Neither a track seek nor a drive-1 select (`$C0BA`) is needed: the failed boot attempt has already selected drive 1 and parked the head at track 0.
- Before enabling the drive, the routine builds a 512-byte record in `$1000-$11FF`. The record contains a complete address field with checksum and epilogue, five normal `$FF` gap bytes, a complete 6-and-2 data field with checksum and epilogue, and a normal `$FF` tail. `build_fddtest.py` generates the sparse tables and checks that the assembled generator reproduces all 512 bytes.
- The motor is enabled with write mode off. Twelve passes through the monitor ROM delay with `A = $FF` give about 2.0 seconds of spin-up. Write mode is then enabled, and a delay with `A = 6` provides more than 100 us before the first byte.
- Sixteen 10-bit sync bytes precede each record. Data bytes are written exactly every 32 CPU cycles and sync bytes every 40 cycles, including all loop exits, page transitions and the record boundary. An instruction-level simulator in `build_fddtest.py` executes two records on every build and checks every interval and the final write-mode delay.
- Two records occupy about 34 ms. This short stream works on the tested Gotek, unlike continuous or chunked streams approaching a full revolution. This is a sector write test, not a formatter: use a magnetically blank disposable disk or the supplied diagnostic target. On an arbitrary used disk an older boot sector can survive and boot instead of the new payload.
- The sector contains `01 CE 1D 78 00` at `$0800`: one sector, `DEC $781D`, and `BRK`. The attribute of the final T changes from `$29` red to `$28` black, making it invisible. All other payload bytes are zero.
- After writing, the routine leaves write mode (`$C0BE`) and returns to the `*` prompt with `RTS`. The on-board motor timer stops the drive automatically.
- There is no self-diagnosis during writing: a dead drive or broken cable can still end with `*`. Write protection is not checked. The power-cycle boot and the change from AGAT to AGA are the actual go/no-go test.

## Source files

- `fddtest.asm` - the 6502 source of the smoke test at `$0300-$03EC`.
- `FDDTEST.template.txt` - Russian cheat sheet text; `@CODE_TABLE@` is replaced with the generated monitor lines.
- `fddtest_gen.inc` (generated into `build/`) - pre-encoded GCR segments and run lengths.
- `asm6502.py` - a small two-pass 6502 assembler.
- `build_fddtest.py` - generates and verifies the sector, assembles the code, checks exact write timing and prepares the SuperDOS disk folder.
- `build_debug.py` - builds an autoboot monitor loader and a patterned diagnostic target disk.
- `build.sh` - builds the binary artifacts and, when given a SuperDOS image, `FDDTEST.dsk`, `FDDTEST.hfe` and `FDDTEST.nic`.

## Building

Requires Python 3. Run from MSYS2 Bash or Git Bash:

```bash
./build.sh
```

This produces in `build/`:

- `FDDTEST.bin` - raw 237-byte machine code at `$0300`.
- `FDDTEST.lst` - assembly listing.
- `FDDTEST.sym` - symbol table.
- `FDDTEST.txt` - Russian step-by-step cheat sheet with 30 monitor lines and the `0300G` run command.

To build the debug images, run:

```bash
python build_debug.py
```

`FDDLOAD.hfe` boots through two stock boot-ROM sectors, copies the unchanged test to `$0300` and enters the monitor. Switch to `FDDTARGET.hfe` or another disposable image without resetting the Agat, then type `0300G`. The patterned target makes the written region unambiguous when the HFE is examined later.

To also build a bootable SuperDOS disk, pass a SuperDOS boot image:

```bash
./build.sh /path/to/SUPERDOS.hfe
```

If no image is given, `build.sh` uses `$SUPERDOS_IMAGE`, or `/c/Retro/comps/agat/selected/SUPERDOS.hfe` when present. The SuperDOS disk additionally contains `AUTOEXEC` (`BLOAD ASSM.BIN` + `CALL 768`), `ASSM.BIN`, the assembly source `FDDTEST.S` and `README.T`.

## Running on real hardware

1. Power on the Agat-7 with the drive latch **open** and wait for the ROM system monitor (`*`). The failed boot leaves the head parked on track 0.
2. Insert a blank disposable 140K floppy into drive 1 and close the latch. Two sector 0 copies and their gaps will be written regardless of the write-protect notch; nearby old data can be damaged at the write splice.
3. Type the 30 monitor lines from `build/FDDTEST.txt`, pressing Enter after each line.
4. Type `0300G` and press Enter. After about 2 seconds of spin-up and approximately 34 ms of writing, the routine returns to the `*` prompt.
5. Open the drive latch, power off the computer, wait 10 seconds, power on with the latch still open, and close the latch.
6. If the final T in the AGAT banner disappears within 10 seconds, leaving AGA, both writing and reading work. Otherwise the test has failed.

## Emulator notes

Use `fdc140:speed_mode = syncro` for low-level write tests in eCat3; `fast` does not model the continuous hardware write process. Use HFE images for the written result. The test writes two sector 0 copies without formatting the rest of the track. If a write splice damages neighboring old fields, strict sector-image export can require `--salvage`; this does not prevent the stock boot ROM from loading an intact new sector 0.
