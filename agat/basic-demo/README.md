# Agat-7 BASIC NMI demo (BASICNMI)

This SuperDOS disk prints a Russian greeting to the Cyber-museum and MWS Cloud, then moves it between the top and bottom of the 32-column text screen. BASIC performs the initial `PRINT`; the embedded 6502 assembler routine uses NMI to advance one text row per interrupt. `POKE 34,0` suppresses the SuperDOS startup text.

The original hardware-tested reference has SHA-256 `6ddb5ae1d33092ebce0b5f6db0d75e13874da21907a15510f95b77260f665bf6`. The canonical text-only build has SHA-256 `8d735c3543cce68005c30fb5d9f1d9c5fd118dde445934b1b19653fa92014384` and also runs smoothly on the 50 NMI/s Agat-7. Although their BASIC token streams differ, both produce exactly the same 512 bytes of assembled machine code at `$6000-$61FF`, with SHA-256 `1b8f9f0ba417c07fd19f0e6331f785ce49fbbbccc495a430fb10ab18103c1f78`.

## Hardware results

The original reference runs smoothly on the Agat-7 that NMIFREQ measured at 50 NMI/s with uniform 20 ms intervals; the canonical rebuild was confirmed there too. On the other Agat-7, which receives eight NMIs per video frame in a 2 ms/5.7 ms pattern, one run produced garbage after the text and another left the text stationary. Keep the software-delay `BASIC.hfe` variant for that machine; the NMI variant is not claimed to be compatible with both interrupt patterns.

## Source and build

- `demo.bas` is the original BASIC and embedded-assembler source, with the NMI setup replacements in tokenized lines 140 and 150 applied by `build_demo.py`.
- `build_demo.py` installs the NMI vector through `$FFFA`, selects the ROM-card bank with `$C220`, and enables interrupts with a direct write to `$C040`.
- `build.sh` tokenizes the text with `apple2_conv.py --tokenize agat7`, applies the final patch and builds `BASICNMI.dsk` and `BASICNMI.hfe` in `build/`. No tokenized binary is stored in the repository.

Requires Python 3 and a SuperDOS boot image. The base image is not part of this repository. The original image used for the tested build was `Software/ya_sd/Collections/Frolov/superdos.NIC` from the local Agat collection.

```bash
./build.sh /path/to/superdos.NIC
```

With no argument, the script uses `$SUPERDOS_IMAGE`, or the original local collection path when present. On Windows run it from MSYS2 Bash or Git Bash.

The historical reference contains 47 name-table entries, including 33 unused names left by the old mnemonic workaround, plus six insignificant spaces. The canonical build has only the 14 actual labels and intentionally does not reproduce those bytes. Its acceptance checks are identical assembled machine code, correct KOI-7 string case, and a real-hardware retest.
