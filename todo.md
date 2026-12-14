# Preserve Agat BASIC inline assembler in `--tokenize` (fixed 2026-12-14)

Fixed in `apple2_conv.py` by mirroring the Agat-7 ROM line tokenizer (`$D0E2` and `$D81B` in interpreter bank 1, mnemonic check `$D800`): raw 3-letter 6502 mnemonics after `!`, labels of any length via the program's name table, skipped spaces outside strings/`REM`/`DATA`/`;` comments, and BASIC expressions (`+`, `PEEK()`) kept tokenized inside operands. Covered by `BasicTokenizerTest` in `tests/test_apple2_conv.py` and verified byte for byte against SuperDOS in eCat3 plus a live `RUN` of a `LOOP` program.

---

## Symptom

`apple2-conv pack --tokenize agat7` does not produce runnable Agat BASIC inline-assembler source. A minimal program assembled by the BASIC `!` statement fails with `LABEL ERROR` at its first label:

```basic
10 *$6000:
20 !LP:LDA#0
30 !BNELP
40 !RTS
50 !:
60 END
```

A version with the label `LOOP`, matching working collection software, fails as well. The working collection contains normal inline assembler with labels in `SHAMUS.DSK` (`HELLO.A`) and in the SuperDOS `POS`, `SEDIT` and `ASSM` programs. The desired result is support for ordinary labels, not a workaround using numeric branch addresses or two-character names only.

## Likely cause

`basic_tokenize()` has no inline-assembler lexical mode. After encoding the `!` token it applies BASIC keyword recognition, uppercasing and long-variable encoding to assembler text. Byte inspection confirmed three concrete corruptions:

- A mnemonic such as `LDA` becomes a two-byte long-variable reference, while working collection software stores the three ASCII letters.
- `BNELOOP` becomes one long variable named `BNELOOP`; working software stores the ASCII mnemonic `BNE` followed by the separately encoded label `LOOP`.
- Mnemonics that overlap BASIC tokens are stored as BASIC tokens: `AND` becomes `$CD` and `ORA` becomes `$CE` followed by `A`, rather than their ASCII assembler spellings.

Short labels are not the underlying limitation. A local post-processing experiment that restored raw mnemonics and split combined mnemonic/label names made the normal `LOOP` test assemble and return to BASIC successfully. That experiment is only reproduction evidence, not the requested tokenizer fix.

Relevant code is in `apple2_conv.py`: `basic_tokenize()`, `basic_listing()`, `basic_byte()`, `basic_name_byte()` and the Agat token table containing `!`.

## Investigation

- Compare raw tokenized bytes of working collection assembler lines with the output of `basic_tokenize()` for the same text.
- Cover label definitions, branch references and mnemonics that overlap BASIC tokens, such as `AND`, `OR`/`ORA`, `WAIT` and `DRAW`.
- Preserve assembler support for hexadecimal addresses, the `*$6000:` origin directive, the terminating `!:` line and literal-byte constructs such as `!$2C`.
- Handle BASIC expressions inside operands, for example `!STA$C089+PEEK($B7E9)` from `POS.A`. Do not blindly disable all tokenization if the assembler expects those expressions to remain BASIC expressions.
- Check how `basic_listing()` should render the stored assembler source so that listing -> tokenizing -> listing is stable.

## Tests

Add focused tests beside the existing tokenizer tests in `tests/test_apple2_conv.py`:

- A short label and a normal label such as `LOOP`, including forward and backward branches.
- Multiple labels and instructions separated by `!` on one BASIC line.
- Mnemonics that collide with BASIC keywords.
- Origins, hexadecimal operands, indirect addressing and literal bytes.
- A `PEEK()` expression in an assembler operand.
- Byte-for-byte comparison with known-good assembler line encodings, plus a listing round trip.

Where possible, boot a generated test disk in eCat3 and run the assembled routine. A text round trip alone will not catch an encoding that the real built-in assembler rejects.

## Acceptance criteria

- The minimal program above assembles without `LABEL ERROR` and returns to BASIC.
- Normal-length labels such as `LOOP` work without numeric-address or short-label workarounds.
- Existing BASIC strings, DATA, long variable names and Apple2 tokenization remain unchanged.
- Existing converter tests pass, and a generated inline-assembler demo runs on Agat-7 in eCat3.
