# What's new in 1.2 vs 1.1

At a glance: **NMIFREQ.hfe / NMIFREQ.nic** - new automatic Agat-7 NMI frequency test disk (with `NMIFREQ-README.md`); **"ZX Cyr 6x8px.ttf"** - pipe (`|`) moved 1 pixel left to center it; **apple2_conv.py** (`apple2-conv`) - BASIC tokenizing and automatic file growth on `pack`, new `install` verb with Windows Explorer menu; **pxfont.py** - `diff` verb and `install`.

Commits since v1.1:
```
apple2-disk-converter: add BASIC tokenizing and catalog growth
apple2-conv: match the Agat-7 ROM tokenizer including inline assembler labels
apple2-conv: rename from apple2-disk-converter and clean up old install
pxfont: rename --win-install to install verb
apple2-disk-converter: don't repeat type extension already in catalog name
apple2-disk-converter: use installed command name in help
apple2-disk-converter: add install verb for launchers and Explorer menu
agat: add NMIFREQ interrupt frequency test and build script
agat/nmi-test: fix write status flag and rename outputs to REPORT.T and LOG.B
ZX Cyr 6x8px: fix pipe char position: move 1px left, to center it
pxfont: fix overly coarse pixel grid detection
pxfont: add Windows per-user font installation
pxfont: replace old backups
pxfont: add image diff verb
pxfont: add --open to image diff
```

# Contents

## apple2_conv.py (`apple2-conv`)

[apple2_conv.py](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/apple2_conv.py)

This tool converts various floppy disk image formats of 140K Apple2/Agat/Pravetz disks (also known as Disk II).

It supports such formats as .dsk, .do and .po, .nib, .nic and .hfe. It currently does not support a much more advanced .woz.

New in 1.2:
- `unpack IMAGE...` writes `IMAGE.files/` with the DOS 3.3 files under `files/`, readable text beside BASIC and text files (`NAME.txt`), and hex dumps of the boot, catalog, unused sectors and tails; `pack FOLDER [[TARGET].]EXT` packs the folder back, verifying the result sector by sector.
- `pack --tokenize agat7|apple2` (or `-t` for Agat-7) compiles an edited `NAME.A.txt` BASIC listing back into its tokenized `NAME.A` file, and automatically allocates free disk sectors when a file grows beyond its original size. For Agat-7 the tokenizer matches the machine's ROM byte for byte, including inline assembler lines (`!`) with ordinary labels, forward/backward branches, mnemonics that overlap BASIC keywords (`AND`, `ORA`, `ASL`), and expressions such as `PEEK()` in operands.
- Catalog names that already end in their DOS type extension (such as `README.T`) no longer get a doubled extension on unpack.
- `apple2-conv install DIRECTORY` writes the `apple2-conv` bash and `.cmd` launchers into `DIRECTORY` and, on Windows, adds `Unpack with apple2-conv` to the Explorer context menu of `.dsk`, `.do`, `.po`, `.nib`, `.nic` and `.hfe` files for the current user (no administrator rights required; on other systems it prints that the menu is Windows-only). Reinstalling removes the old `Unpack with apple2-disk-converter` menu entries and launchers. Use `-n` / `--dry-run` to preview.

## Agat-7 NMI frequency test (NMIFREQ)

[NMIFREQ.hfe](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/NMIFREQ.hfe) [NMIFREQ.nic](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/NMIFREQ.nic) [NMIFREQ-README.md](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/NMIFREQ-README.md)

An automatic Agat-7 probe that measures the CPU's NMI frequency against the hardware IRQ timer, with no stopwatch, sound signals or graphics needed. Boot the disk on an Agat-7 with a writable disk; in about half a minute the final 32x32 report stays on screen, and `REPORT.T` (the 25-line screen text) and `LOG.B` (raw counters and vectors) are saved back to the disk, replacing any previous run. `NMIFREQ.hfe` is for FlashFloppy in Apple II mode, and `NMIFREQ.nic` is for SDISK//. See `NMIFREQ-README.md` for details and the `LOG.B` layout.

## Retro fonts

Here are some fonts created by [pxfont.py](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/pxfont.py) from raster images.

### pxfont.py

[pxfont.py](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/pxfont.py)

This script unpacks .ttf, .fon or .bdf font into a folder containing the following:
- A .png image with all font glyphs.
- A .json file describing all metadata needed to reconstruct the font.
- A .svg image which shows all font glyphs with their Unicode codepoints and their standard Unicode look in Arial Unicode MS.

Such directories can be then packed back into the font.

The tool is useful to create new fonts from bitmap images (e.g. captured from retro computers), to convert fonts, and to patch existing font glyphs.

It only supports TrueType fonts which have glyphs consisting of rectangular pixels rather than regular curves. All fonts below are produced by this tool.

New in 1.2:
- `pxfont diff [--open] FIRST.png SECOND.png` writes `FIRST.diff.png` comparing two images of equal size: black for shared ink, red for ink only in the first, blue for ink only in the second; `--open` opens the result.
- `pxfont install` adds `Unpack with pxfont` to the Explorer context menu of `.ttf`, `.fon` and `.bdf` files for the current user (on other systems it prints that the menu is Windows-only).
- More accurate pixel-grid detection and replacement of old `.BAK` files.

### agat_font_converter.py

[agat_font_converter.py](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/agat_font_converter.py)

This script converts Agat character ROM .png images from agatcomp.ru to unpacked fonts (.png with .json) in the format accepted by pxfont.py for further .ttf generation.

### "ZX Spectrum" fonts

[ZX Spectrum 8x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Spectrum.8x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Spectrum.8x8px.svg)

The exact ZX Spectrum font, with all its 96 glyphs. Contains ASCII characters, with the following placement/glyph exceptions corresponding to the Spectrum usage:
- The Spectrum's "arrow up" is drawn in the place of the circumflex.
- The pound sign is drawn in the place of the grave (backtick).
- The copyright sign is placed in its natural codepoint U+00A9, and registered as a substitute glyph for undefined characters.

[ZX Cyr 8x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.8x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.8x8px.svg)

An extended version in the style of the classic ZX Spectrum font. Contains the following:
- Classic ZX Spectrum glyphs for all ASCII positions except the following:
  - Spectrum's "arrow up" is moved to its natural codepoint U+2191, while in its ASCII place the circumflex is drawn in the same style.
  - Spectrum's pound sign is moved to its natural codepoint U+00A3, while in its ASCII place the grave (backtick) is drawn.
- Cyrillic letters and all other characters from the Win-1251 encoding are drawn in the Spectrum style, and placed on their natural codepoints.

[ZX Cyr 8x8px Bold](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.8x8px.Bold.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.8x8px.Bold.svg)

A bold version of the "ZX Cyr 8x8px" font, created strictly by overlaying each glyph with itself shifted to the right by one pixel.

[ZX Cyr 8x8px Italic](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.8x8px.Italic.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.8x8px.Italic.svg)

An italic version of the "ZX Cyr 8x8px" font, created strictly by shifting the upper half of the characters to the right by one pixel.

[ZX Cyr 6x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.6x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/ZX.Cyr.6x8px.svg)

A 6-pixel-wide condensed version of the "ZX Cyr 8x8px" font, with typical letters drawn in 5 pixels with the 6th as an interval. In 1.2 the pipe (`|`) glyph is moved 1 pixel left to center it.

### Agat fonts

[Agat-7-128 7x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat-7-128.7x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat-7-128.7x8px.svg)

The exact Agat-7 font from its 128-character ROM, with all its glyphs (note that many glyphs in this ROM are duplicates). Contains upper-case English, upper-case Russian except Yo, and some ASCII symbols, with the following placement exceptions:
- The currency sign is drawn in the place of the dollar sign (as on Agat), and duplicated at its natural codepoint U+00A4.

[Agat-7-256 7x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat-7-256.7x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat-7-256.7x8px.svg)

The exact Agat-7 font from its 256-character ROM, with all its glyphs. Contains a full ASCII set, and upper-case and lower-case Russian except Yo/yo, with the following placement exceptions:
- The currency sign is drawn in the place of the dollar sign (as on Agat), and duplicated at its natural codepoint U+00A4.

[Agat-9 7x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat-9.7x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat-9.7x8px.svg)

The exact Agat-9 font, with all its glyphs. Contains a full ASCII set, and upper-case and lower-case Russian with Yo/yo, with the following placement/glyph exceptions corresponding to the Agat usage:
- The currency sign is drawn in the place of the dollar sign, and duplicated at its natural codepoint U+00A4.
- The paragraph sign is drawn in the place of the grave (backtick).
- The tilde has a horizontal line under it.

[Agat 7x8px](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat.7x8px.ttf) [SVG](https://github.com/mike-shevchenko/retro-tools/releases/download/release-1.2/Agat.7x8px.svg)

A combined font for the above fonts, which takes all the characters and glyphs from the Agat-7-128 font, then adds missing characters from Agat-7-256, and then from Agat-9. Note that the characters which are drawn differently in the Agat-9 font, like the tilde and the grave (backtick), have their glyphs from Agat-7-256, since Agat-7-128 has neither.
