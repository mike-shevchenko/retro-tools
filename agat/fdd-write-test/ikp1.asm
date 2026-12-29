; Agat-7 one-track data-copy test using relocated IKP disk routines.
; The test verifies or initializes a deterministic template on track 10, copies it
; to track 11, reads both tracks and verifies every byte. It does not format a blank track.

.org $6000

BUFFER_PTR = $2A
REQUESTED_SECTOR = $27
READ_CHECKSUM = $2C
READ_SECTOR = $2D
READ_TRACK_NUMBER = $2E
READ_VOLUME = $2F
GCR_STATE = $3E
GCR_PREVIOUS = $3F

RESULT_STATUS = $5D00
SOURCE_INITIALIZED = $5D01
RESULT_STAGE = $5D02
CURRENT_STAGE = $5D03
RESULT_SECTOR = $5D04
WRITE_INDEX = $5D05
WRITE_RETRIES = $5D06

PATTERN = $4000
PHYSICAL_SECTORS = $6400
DECODE_TABLE = $7400
GCR_LOW = $7400
GCR_ZERO = $7455
GCR_TABLE = $7456
GCR_HIGH = $7F00
SECTOR_CHECKSUMS = $7993

DRIVE_SLOT = $790A
DRIVE_NUMBER = $790B
VOLUME_NUMBER = $7904
CURRENT_TRACK = $790C

FDC_PHASE_BASE = $C080
FDC_MOTOR_OFF = $C088
FDC_MOTOR_ON = $C089
FDC_DRIVE_SELECT = $C08A
FDC_DATA = $C08C
FDC_DATA_LATCH = $C0BC
FDC_WRITE_DATA = $C08D
FDC_READ_MODE = $C08E
FDC_WRITE_MODE = $C08F

main:
    SEI
    CLD
    LDX #0
save_zero_page:
    LDA $00,X
    STA $5C00,X
    INX
    BNE save_zero_page
    LDA #0
    STA RESULT_STATUS
    STA SOURCE_INITIALIZED
    STA RESULT_STAGE
    STA RESULT_SECTOR
    STA BUFFER_PTR
    LDA #$0F
    STA CURRENT_STAGE
    JSR make_pattern
    JSR init_decoder
    LDA #$30
    STA DRIVE_SLOT
    LDA #0
    STA DRIVE_NUMBER
    STA $4F
    STA $7901
    STA $7932
    STA $7919
    STA $791A
    LDA #1
    STA $791B
    LDA #$10
    STA $7918
    LDA #$FE
    STA VOLUME_NUMBER
    LDA #$0A
    STA CURRENT_TRACK
    LDA #0
    STA GCR_STATE
    JSR motor_on
    CLC
    LDA #$0A
    JSR seek
    BCS fail
    LDA #5
    STA CURRENT_STAGE
    JSR read_track
    BCS fail
    JSR verify_pattern
    BCC source_ready
    JSR make_pattern
    LDA #1
    STA CURRENT_STAGE
    JSR write_track
    BCS fail
    LDA #1
    STA SOURCE_INITIALIZED
source_ready:
    LDA #2
    STA CURRENT_STAGE
    JSR read_track
    BCS fail
    JSR verify_pattern
    BCS fail
    LDA #3
    STA CURRENT_STAGE
    CLC
    LDA #$0B
    JSR seek
    BCS fail
    JSR write_track
    BCS fail
    LDA #4
    STA CURRENT_STAGE
    JSR read_track
    BCS fail
    JSR verify_pattern
    BCS fail
    LDA #0
    STA CURRENT_STAGE
    LDA #1
    JMP finish
fail:
    LDA CURRENT_STAGE
    STA RESULT_STAGE
    LDA REQUESTED_SECTOR
    STA RESULT_SECTOR
    LDA #2
finish:
    PHA
    JSR motor_off
    LDX #0
restore_zero_page:
    LDA $5C00,X
    STA $00,X
    INX
    BNE restore_zero_page
    PLA
    STA RESULT_STATUS
finished:
    CLI
    RTS

.org $6100

write_track:
    LDA #0
    STA WRITE_INDEX
write_track_loop:
    LDX WRITE_INDEX
    LDA PHYSICAL_SECTORS,X
    STA REQUESTED_SECTOR
    LDA #0
    STA BUFFER_PTR
    STA $4F
    STA WRITE_RETRIES
    LDA REQUESTED_SECTOR
    CLC
    ADC #>PATTERN
    STA BUFFER_PTR+1
    JSR write_sector
    BCC write_sector_ok
    LDA REQUESTED_SECTOR
    CMP READ_SECTOR
    BEQ write_track_end
    INC WRITE_RETRIES
    LDA WRITE_RETRIES
    CMP #$20
    BNE write_track_loop
    SEC
write_track_end:
    RTS
write_sector_ok:
    INC WRITE_INDEX
    LDA WRITE_INDEX
    CMP #$10
    BNE write_track_loop
    CLC
    RTS

.org $6180

read_track:
    LDA #0
    STA REQUESTED_SECTOR
read_track_loop:
    JSR read_address
    BCS read_track_end
    LDA READ_TRACK_NUMBER
    CMP CURRENT_TRACK
    BNE read_track_bad
    LDA VOLUME_NUMBER
    BEQ read_track_volume_ok
    CMP READ_VOLUME
    BNE read_track_bad
read_track_volume_ok:
    LDA READ_SECTOR
    CLC
    ADC #>PATTERN
    STA BUFFER_PTR+1
    LDA #0
    STA BUFFER_PTR
    STA $4F
    JSR read_data
    BCS read_track_end
    INC REQUESTED_SECTOR
    LDA REQUESTED_SECTOR
    CMP #$10
    BNE read_track_loop
    CLC
    RTS
read_track_bad:
    SEC
read_track_end:
    RTS

.org $6200

verify_pattern:
    LDA #0
    STA BUFFER_PTR
    LDA #>PATTERN
    STA BUFFER_PTR+1
verify_page:
    LDY #0
verify_byte:
    TYA
    EOR BUFFER_PTR+1
    EOR #$A5
    CMP (BUFFER_PTR),Y
    BNE verify_bad
    INY
    BNE verify_byte
    INC BUFFER_PTR+1
    LDA BUFFER_PTR+1
    CMP #>(PATTERN + $1000)
    BNE verify_page
    CLC
    RTS
verify_bad:
    LDA BUFFER_PTR+1
    SEC
    SBC #>PATTERN
    STA REQUESTED_SECTOR
    SEC
    RTS

.org $6280

make_pattern:
    LDA #0
    STA BUFFER_PTR
    LDA #>PATTERN
    STA BUFFER_PTR+1
make_page:
    LDY #0
make_byte:
    TYA
    EOR BUFFER_PTR+1
    EOR #$A5
    STA (BUFFER_PTR),Y
    INY
    BNE make_byte
    INC BUFFER_PTR+1
    LDA BUFFER_PTR+1
    CMP #>(PATTERN + $1000)
    BNE make_page
    RTS

.org $6300

init_decoder:
    LDX #0
    LDA #0
clear_decoder:
    STA GCR_TABLE + $40,X
    INX
    CPX #$6A
    BNE clear_decoder
    LDX #0
make_decoder:
    LDY GCR_TABLE,X
    TXA
    STA DECODE_TABLE,Y
    INX
    CPX #$40
    BNE make_decoder
    RTS

.org $6400
    .byte 0,13,11,9,7,5,3,1,14,12,10,8,6,4,2,15

.org $70ED

delay:
    LDY #$12
delay_inner:
    DEY
    BNE delay_inner
    NOP
    SEC
    SBC #1
    BNE delay
    RTS

.org $7293

motor_on:
    LDX DRIVE_SLOT
    JSR set_read_mode
    LDA FDC_MOTOR_ON,X
    LDA DRIVE_NUMBER
    BEQ motor_drive_selected
    INX
motor_drive_selected:
    LDA FDC_DRIVE_SELECT,X
    LDX #$28
motor_spin_up:
    JSR delay
    DEX
    BNE motor_spin_up
    LDX GCR_STATE
    BNE motor_check_state
motor_success:
    CLC
    RTS
motor_check_state:
    LDX DRIVE_SLOT
    LDY #0
motor_wait_byte:
    LDA FDC_DATA,X
    BPL motor_wait_byte
    STA GCR_STATE
motor_wait_stable:
    LDA FDC_DATA,X
    CMP GCR_STATE
    BNE motor_success
    DEY
    BNE motor_wait_stable
    SEC
    RTS

motor_off:
    LDX DRIVE_SLOT
    LDA FDC_MOTOR_OFF,X
    RTS

.org $72D2

read_address:
    LDA #$96
    LDY #$B0
    JSR find_prologue
    BCS address_fields
    JSR find_byte
    BCC address_error_20
address_fields:
    LDY #3
address_next:
    STA GCR_STATE
address_first:
    LDA FDC_DATA,X
    BPL address_first
    ROL A
    STA GCR_PREVIOUS
address_second:
    LDA FDC_DATA,X
    BPL address_second
    AND GCR_PREVIOUS
    STA READ_CHECKSUM,Y
    EOR GCR_STATE
    DEY
    BPL address_next
    TAY
    BNE address_error_80
address_epilogue:
    LDA FDC_DATA,X
    BPL address_epilogue
    CMP #$DE
    BEQ read_success
address_error_60:
    LDA #$60
    .byte $2C
address_error_20:
    LDA #$20
    .byte $2C
address_error_80:
    LDA #$80
    .byte $2C
address_error_40:
    LDA #$40
read_failure:
    SEC
    RTS

.org $7319

read_data:
    LDY #$20
    LDA #$AD
    JSR find_prologue
    BCC read_failure
    LDY #$56
read_low_loop:
    DEY
    STY GCR_STATE
read_low_wait:
    LDY FDC_DATA,X
    BPL read_low_wait
    EOR GCR_LOW,Y
    LDY GCR_STATE
    STA GCR_LOW,Y
    BNE read_low_loop
read_high_start:
    STY GCR_STATE
read_high_wait:
    LDY FDC_DATA,X
    BPL read_high_wait
    EOR GCR_LOW,Y
    LDY GCR_STATE
    STA GCR_HIGH,Y
    INY
    BNE read_high_start
read_checksum_wait:
    LDY FDC_DATA,X
    BPL read_checksum_wait
    CMP GCR_LOW,Y
    BNE address_error_40
read_data_epilogue:
    LDA FDC_DATA,X
    BPL read_data_epilogue
    EOR #$DE
    BNE address_error_60
    CLC
    LDY #0
read_decode_init:
    LDX #$56
read_decode_loop:
    ADC #0
    STA READ_CHECKSUM
    DEX
    BMI read_decode_init
    LDA GCR_HIGH,Y
    LSR GCR_LOW,X
    ROL A
    LSR GCR_LOW,X
    ROL A
    STA (BUFFER_PTR),Y
    ADC READ_CHECKSUM
    INY
    BNE read_decode_loop
    LDY READ_SECTOR
    STA SECTOR_CHECKSUMS,Y
    CLC
    RTS

.org $7380

read_success:
    CLC
    RTS

find_prologue:
    STA GCR_PREVIOUS
    LDX DRIVE_SLOT
find_byte:
    LDA FDC_DATA,X
    BPL find_byte
    CMP #$D5
    BNE find_retry
find_second:
    LDA FDC_DATA,X
    BPL find_second
    CMP #$AA
    BNE find_retry
find_third:
    LDA FDC_DATA,X
    BPL find_third
    EOR GCR_PREVIOUS
    BEQ find_done
find_retry:
    DEY
    BNE find_byte
    CLC
find_done:
    RTS

.org $7455
    .byte 0
    .byte $96,$97,$9A,$9B,$9D,$9E,$9F,$A6
    .byte $A7,$AB,$AC,$AD,$AE,$AF,$B2,$B3
    .byte $B4,$B5,$B6,$B7,$B9,$BA,$BB,$BC
    .byte $BD,$BE,$BF,$CB,$CD,$CE,$CF,$D3
    .byte $D6,$D7,$D9,$DA,$DB,$DC,$DD,$DE
    .byte $DF,$E5,$E6,$E7,$E9,$EA,$EB,$EC
    .byte $ED,$EE,$EF,$F2,$F3,$F4,$F5,$F6
    .byte $F7,$F9,$FA,$FB,$FC,$FD,$FE,$FF

.org $7500

write_sector:
    LDX #0
    LDY #2
write_encode_loop:
    DEY
    LDA (BUFFER_PTR),Y
    LSR A
    ROL GCR_LOW,X
    LSR A
    ROL GCR_LOW,X
    STA GCR_HIGH,Y
    INX
    CPX #$56
    BCC write_encode_loop
    LDX #0
    TYA
    BNE write_encode_loop
    LDX #$55
write_mask_loop:
    LDA GCR_LOW,X
    AND #$3F
    STA GCR_LOW,X
    DEX
    BPL write_mask_loop
    JSR read_address
    TXA
    BCS write_error
    LDA REQUESTED_SECTOR
    CMP READ_SECTOR
    BNE write_error
    JSR write_data

set_read_mode:
    LDA FDC_READ_MODE,X
    LDA FDC_DATA,X
    CLC
    RTS

write_data:
    LDA GCR_LOW
    STA GCR_STATE
    LDA #$AD
    LDY #5
    JSR write_prologue
    LDX GCR_ZERO
    LDY #$55
    BNE write_low_current
write_low_next:
    LDA GCR_LOW+1,Y
    EOR GCR_LOW,Y
    TAX
write_low_current:
    LDA GCR_TABLE,X
    LDX DRIVE_SLOT
    STA FDC_WRITE_DATA,X
    LDA FDC_DATA,X
    DEY
    BPL write_low_next
    LDA GCR_STATE
    INY
write_high_next:
    EOR GCR_HIGH,Y
    TAX
    LDA GCR_TABLE,X
    LDX DRIVE_SLOT
    STA FDC_WRITE_DATA,X
    LDA FDC_DATA,X
    LDA GCR_HIGH,Y
    INY
    BNE write_high_next
    CMP GCR_STATE
    TAY
    LDA GCR_TABLE,Y
    JSR write_sta
    LDY READ_SECTOR
    STA SECTOR_CHECKSUMS,Y
    LDA #$DE
    JSR write_sta
    LDA #$AA
    JSR write_nop
    JSR write_cpy
    CLC
    RTS

write_abort:
    PLA
    PLA
    PLA
    LDA #0
write_error:
    SEC
    RTS

write_prologue:
    PHA
    LDX DRIVE_SLOT
    LDA FDC_WRITE_DATA,X
    LDA FDC_READ_MODE,X
    BMI write_abort
    LDA #$FF
    STA FDC_WRITE_MODE,X
    ORA FDC_DATA,X
    BNE write_delay_loop
write_delay_loop:
    PHA
    PLA
    JSR write_pha
    DEY
    BNE write_delay_loop
    LDA #$D5
    JSR write_branch
    LDA #$AA
    JSR write_nop
    PLA
write_branch:
    BNE write_bit
    TAY
    NOP
    LSR A
    ORA #$AA
    STA FDC_WRITE_DATA,X
    ORA FDC_DATA,X
    TYA
    EOR GCR_STATE
    STA GCR_STATE
    TYA
    ORA #$AA

; These entry points deliberately share operand bytes for exact IKP timing.
write_cpy:
    .byte $CC
write_bit:
    .byte $24
write_nop:
    NOP
write_pha:
    PHA
    PLA
write_sta:
    STA FDC_WRITE_DATA,X
    CMP FDC_DATA_LATCH
    RTS

.org $75F1

seek:
    BCS seek_position
    LDY #$30
    STY CURRENT_TRACK
    PHA
    LDA #0
    JSR seek_position
    PLA
seek_position:
    LDY CURRENT_TRACK
    STY READ_VOLUME
    ASL READ_VOLUME
    STA CURRENT_TRACK
    ASL A
    STA GCR_STATE
seek_recalculate:
    LDA READ_VOLUME
    STA GCR_PREVIOUS
    SEC
    SBC GCR_STATE
    BEQ seek_settle
    BCS seek_backward
    INC READ_VOLUME
    JMP seek_move
seek_backward:
    DEC READ_VOLUME
seek_move:
    SEC
    JSR seek_phase
    LDA #1
    JSR delay
    LDA GCR_PREVIOUS
    CLC
    JSR seek_phase_output
    LDA #$70
    JSR delay
    BEQ seek_recalculate
seek_settle:
    JSR delay
    CLC
seek_phase:
    LDA READ_VOLUME
seek_phase_output:
    AND #3
    ROL A
    ORA DRIVE_SLOT
    TAX
    LDA FDC_PHASE_BASE,X
    RTS
