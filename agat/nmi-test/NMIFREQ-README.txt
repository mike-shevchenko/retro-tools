AGAT-7 NMI FREQUENCY TEST (NMIFREQ)

Files:
- NMIFREQ.hfe - HxC HFE image with the raw Agat-7 140K GCR bitstream (250 kbit/s, 35 tracks x 16 sectors). For the official FlashFloppy 3.44 Apple II firmware (and newer builds), with write-back into the image.
- NMIFREQ.nic - SDISK// nibble image (35 tracks x 16 sectors). For SDISK// (which does not read HFE) and newer FlashFloppy Apple II builds.

Usage:
Boot the disk on an Agat-7 with SuperDOS. The measurement runs automatically in about 5-6 seconds, followed by about 10-15 seconds of saving the report files, without a stopwatch, beeps or graphics. The final screen then remains static indefinitely; reset the machine to leave the test.

The test measures:
1. 128 NMI events and counts exact IRQ low-pulse edges using CLI; NOP; SEI polling.
2. 400 IRQ pulses and counts NMI events in that window.
3. NMI events during a calibrated ~1 second CPU delay with a minimal INC+RTI handler; this gives the NMI frequency in Hz.

The final 32x32 screen shows the main text in green and the numeric results in bright white:
- NMI frequency in Hz (50 Hz is standard; ~400 Hz means 8 NMI pulses per video frame).
- Average NMI/IRQ ratio (0.100 is standard for a 50 Hz NMI against a 500 Hz timer).
- NMI events per 10 IRQ pulses.

Saved files on the diskette:
- FREQREP.T (text): the exact 25-line text of the results screen.
- NMISRC.T (text): the full assembly source of the machine-code probe.
- README.T (text): a brief Russian guide to the files and the boot chain.
- FREQLOG.B (binary, 256 bytes): raw counters and vectors.

Disk write status:
- Yellow: results saved to FREQLOG.B and FREQREP.T.
- Red: write error (e.g. write-protected or full disk).

FREQLOG.B layout:
$00-$0F: original $03F0-$03FF
$10-$15: original $FFFA-$FFFF
$16: initial processor status
$20-$21: NMI/IRQ ratio x1000 (phase 1)
$22-$23: NMI/IRQ ratio x1000 (phase 2)
$24-$25: average NMI/IRQ ratio x1000
$26: NMI per 10 IRQ pulses x10
$28-$29: polling-loop iterations per 128 NMIs, scaled to cycles per NMI
$2A-$2B: measured NMI frequency in Hz
$50: original $C200 ROM-card port value
$7F: $A5 completion marker
