; Agat-7 140K floppy smoke test.
;
; The stock boot ROM has already selected drive 1 and parked the head on track 0.
; Build one complete sector 0 with normal gaps in $1000-$11FF, then write two
; copies with leading sync bytes. The short stream avoids long-write buffering
; in floppy emulators; use a blank disk or the supplied diagnostic target.
;
; The loaded sector contains 1 at $0800 and DEC $781D at $0801, changing the
; final T's attribute from red to black. Its following zero byte enters the
; monitor through BRK, leaving AGA in the banner.

.org $0300

FDC_MOTOR_ON = $C0B9
FDC_WRITE_MODE = $C0BF
FDC_READ_MODE = $C0BE
FDC_WRITE_LATCH = $C0BD
FDC_DATA = $C0BC
ROM_DELAY = $FB94

BUFFER = $1000
DATA_PTR = $04
RECORDS = 2

    LDA #<BUFFER
    STA put+1
    LDA #>BUFFER
    STA put+2

    LDX #0
    LDY #(SEG2 - HDR)
    JSR copy

    LDX #Z1_COUNT
    LDA #$96
zero1:
    JSR put
    DEX
    BNE zero1

    LDY #(POST - SEG2)
    LDX #(SEG2 - HDR)
    JSR copy

    LDX #Z2_COUNT
    LDA #$96
zero2:
    JSR put
    DEX
    BNE zero2

    LDY #(POST_END - POST)
    LDX #(POST - HDR)
    JSR copy

    LDX #TAIL_COUNT
    LDA #$FF
tail:
    JSR put
    DEX
    BNE tail

    ; Keep write gate off during the ~2 s spin-up. WAIT(6) provides >100 us
    ; of write-mode settling before the first sync byte.
    LDA FDC_MOTOR_ON
    LDX #12
spinup:
    LDA #$FF
    JSR ROM_DELAY
    DEX
    BNE spinup
    LDA FDC_WRITE_MODE
    LDA #6
    JSR ROM_DELAY

    LDY #0
    STY DATA_PTR
    LDA #>(BUFFER + 256)
    STA DATA_PTR+1
    LDA #RECORDS
    STA record_count

record:
    LDX #16
sync:
    LDA #$FF
    JSR write_fast
    DEX
    BEQ sync_done
    NOP
    NOP
    NOP
    NOP
    BIT $00
    JMP sync
sync_done:
    NOP
    BIT $00

    LDA #$D5
    JSR write_fast
    LDX #1
    NOP
    NOP
    NOP
page1:
    LDA BUFFER,X
    JSR write_fast
    BIT $00
    INX
    BNE page1

    LDA (DATA_PTR),Y
    JSR write_fast
    LDX #1
    NOP
    NOP
    NOP
page2:
    LDA BUFFER+256,X
    JSR write_fast
    BIT $00
    INX
    BNE page2

    DEC record_count
    BNE record
    BIT $00
    LDA FDC_READ_MODE
    RTS

; Including JSR, this takes 20 cycles. Branches stay in this page and buffer
; loads avoid page crossings, keeping data at 32 cycles and sync at 40 cycles.
write_fast:
    STA FDC_WRITE_LATCH
    ORA FDC_DATA
    RTS

record_count:
    .byte 0

copy:
    LDA HDR,X
    JSR put
    INX
    DEY
    BNE copy
    RTS

; Append a byte to the buffer without tying up X or Y in the format generator.
put:
    STA BUFFER
    INC put+1
    BNE put_done
    INC put+2
put_done:
    RTS

.include "fddtest_gen.inc"
