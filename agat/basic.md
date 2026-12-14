# Agat-7 BASIC and monitor findings

This file records behavior established by running small programs, not guesses or undocumented workarounds. The interrupt probe sources and test scripts are in `C:/Retro/comps/agat/_work_int/`.

## Monitor NMI and IRQ entry conventions

The Agat-7 monitor uses different entry conventions for NMI and IRQ. Its ROM NMI vector points to `$03FB`, where the CPU executes a three-byte `JMP` instruction. For IRQ, the monitor executes `JMP ($03FE)`, so `$03FE-$03FF` is a two-byte destination pointer and must not contain a `JMP` opcode.

Before the indirect IRQ jump, the monitor saves the original A register at `$45`, pops and pushes the processor status, and shifts A left three times to distinguish BRK from IRQ. Consequently, an IRQ handler entered through `$03FE` receives the shifted status in A, not the interrupted program's A. It must restore A from `$45` before `RTI`. Using `PHA` and `PLA` in that handler preserves the shifted value instead.

An incorrect three-byte IRQ `JMP` installation made the CPU jump to an unrelated address. Correcting the pointer made the IRQ counter run.

## IRQ return to BASIC and the ROM-card port

A machine-code probe called from SuperDOS BASIC produced `?BYTE UNCOMPL ERROR` at the BASIC `CALL` line after real IRQ activity when the custom `$03FE` handler ended with `RTI`. Restoring the ROM-card port `$C200` inside the IRQ handler before `RTI` makes the same probe return cleanly and print `INTLOG SAVED`.

The hardware IRQ vector `$FFFE/$FFFF` points to `$E53D` in the SuperDOS ROM card. In the active bank `$A0` (`$C200 = $A0`), `$E53D` executes `PHA; LDA $C200; STA $C260; JMP $D87F`. The `port-address` write to `$C260` changes `$C200` from `$A0` to `$E0`, switching the `$D000-$DFFF` window from ROM-card segment 0 to segment 1. The stock epilogue at `$E547` restores the saved port value through `STA $C200,X` before `RTI`. A custom handler that returns directly with `RTI` skips that restore and leaves the BASIC interpreter executing the other bank at `$D000-$DFFF`.

When enabling interrupts with `$C040`, `$03FB` must also point to a valid NMI handler. In the tested SuperDOS boot state `$03FB` contains `JMP $FF59`, and `$FF59` in the monitor ROM is `RTS`, which is not a valid NMI return.

This behavior is confirmed in eCat; a real-hardware run of the combined NMI+IRQ probe is still pending.

## DOS commands and the text page

`PRINT CHR$(4);"BSAVE ..."` can scroll the 32-line text page because of its final newline. The probe sets `VTAB 1: HTAB 1` before `BSAVE`, so the newline occurs at the top and the result table remains visible. This is normal cursor management, not a memory workaround.

## BSAVE length and backup memory

The INT4 real-hardware run left an empty `INTLOG.T` and no `INTLOG.B` after the user saw two minutes on green text. This does not prove a BSAVE length defect or an emulator difference: the run may have been interrupted, and later user input could have created the empty entry. Earlier 256-byte BSAVE operations succeeded on the same SuperDOS disk. INT5 therefore writes `INTLOG`, `INTLO` and `INTHI` separately with that proven length and treats the empty entry as unresolved evidence, not as a completed test.

INT4 also moved the zero-page backup to `$5500-$57FF`, unlike earlier working probes. INT5 keeps the backup at `$3200-$34FF`, above the BASIC `HIMEM: $3000` limit and away from the timestamp arrays at `$5100-$52FF`. A collision with a DOS work area is a hypothesis to check, not an established cause. The timestamp loop now accepts any key as an explicit abort; no multi-minute watchdog is needed.

The real INT5 run subsequently produced all three files with valid counters and 256 timestamps, proving that the split 256-byte BSAVE sequence works on the real machine. It does not identify what caused INT4's empty `INTLOG.T`; that failure remains unresolved.

## 32-column text colors and Cyrillic font codes

In Agat-7 32-column text mode (`$C73E`, base `$7800`), each character cell is two bytes: character code, then attribute. The attribute encodes the color index as `(attr & $07) | ((attr & $10) >> 1)` (`BGRY`), with bit 5 (`$20`) selecting normal (non-inverted) glyphs. Bright white is `$37` (color 15), bright yellow is `$33` (color 11), and bright red is `$31` (color 9). The earlier probe's `$2A` was dark green (color 2).

The character generator maps Russian capital letters in KOI-7 order (`ЮАБЦДЕФГХИЙКЛМНОПЯРСТУЖВЬЫЗШЭЩЧЪ`) to codes `$E0-$FD`, and small letters to `$60-$7F`. ASCII letters and digits use `$A0-$DF` (`ord(c) | $80`). A 32-character row is exactly 64 bytes.

## Saving a text file from SuperDOS

In SuperDOS, `PRINT CHR$(4);"OPEN NAME.T"` followed by `WRITE NAME.T` redirects character output into a DOS text file (`T`), terminated by `CLOSE`. The fast and ROM-independent way from a machine-code `CALL` after `WRITE NAME.T` is to output each buffered byte through `CSW`: `JSR` to a `JMP ($0036)` stub for every character (high-bit `$A0-$DF` for ASCII, `$E0-$FD` for KOI-7 Cyrillic capitals, `$8D` line endings, buffer ending in `$00`), then `RTS` to BASIC for `PRINT CHR$(4);"CLOSE"`. SuperDOS points `$36/$37` at its `$B6E8` hook, which routes bytes through `$9EBD` to the file-buffer writer `$A60E` and preserves `A`, `X` and `Y`; only `$9D` (high-bit Ctrl-D) is intercepted as a DOS command prefix. Do every `BLOAD` before `OPEN`/`WRITE`, because `BLOAD` reinstalls the DOS hooks and drops the active `WRITE` state. A `FOR` loop of `PRINT CHR$(PEEK(...));` in BASIC takes tens of seconds and can emit doubled `$8D` line endings. Never call internal Applesoft ROM addresses such as `$DB83`: the interpreter is loaded into banked ROM-card RAM and differs between builds - one build has `COUT` at `$DB83`, while another has `LDA ($A0),Y` inside the `FOR`/`NEXT` handler, which aborted the file write on a real Agat-7 and left the file at 0 bytes even though a later `BSAVE` succeeded (verified 2026-12-14).

Do not use `$3000` for program flags while SuperDOS is active: during `OPEN`/`WRITE`/`BSAVE` SuperDOS loads transient code there, overwriting the flag and making the probe report a write error even when the files were saved intact. Keep probe state above `HIMEM: $3000`, such as `$3210` and up. Also, SuperDOS `PRINT` into a `WRITE` file inserts an extra `$8D` when the 32-column screen line wraps; to write a `.T` report with single `$8D` line endings, return to BASIC after each row and emit the 32 characters plus `$8D` through `CSW` (`JMP ($0036)`) one row per `CALL`. Deleting the old output files first (`DELETE`, ignoring `FILE NOT FOUND`) guarantees a clean replacement on every run.

A separate assembly source file (such as `NMISRC.T`) can be placed on the disk image at build time as a catalog entry of type `T` with those same byte conventions, so recipients can read the exact source of the machine-code part on the Agat or after unpacking the image.

## Inline assembler tokenization

`apple2-conv pack --tokenize agat7` follows the Agat-7 ROM line tokenizer (disassembled from the interpreter's bank 1: `$D0E2` for expressions, `$D81B` for the mode after `!`, `$D800` for mnemonic recognition). Spaces are ignored outside strings, `REM`, `DATA` and `;` assembler comments; keyword matching is greedy (`ORANGE=1` becomes `OR` + `ANGE`); every identifier of 2 or more letters/digits (including `A1` and the `AB` of `AB$`) goes into the program's name table as `01`/`02` + index, with a trailing `$` or `%` kept inline. After `!`, a 3-letter 6502 mnemonic is emitted as raw ASCII and its operand is tokenized until `:` or `!` (with `;` starting a verbatim comment), so `LOOP:LDA#0!BNELOOP` stores `LOOP` as a name-table reference and `BNE` as ASCII. Verified byte for byte against programs typed into SuperDOS in eCat3, and a program with a `LOOP` label assembles and runs on the emulated Agat-7.
