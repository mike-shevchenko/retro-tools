; Agat-7 automatic NMI frequency probe timed by hardware IRQ pulses.

.org $6000

LOG = $5000
TEXT = $7800
KBD = $C000
KBD_RESET = $C010
INT_ENABLE = $C040
INT_DISABLE = $C050
VIDEO_TEXT = $C73E
ROMCARD_PORT = $C200

NMI_COUNT = $3100
IRQ_PULSES = $3102
IRQ_FLAG = $3104
PREV_IRQ = $3105
SAVED_BANK = $3106
CYCLE_CNT = $3108
NMI_A = $3110
IRQ_A = $3112
CYCLES_A = $3114
NMI_B = $3116
NMI_C = $3118
RATIO_A = $3120
RATIO_B = $3122
RATIO_AVG = $3124
FRAME_X10 = $3126
CYC_PER_NMI = $3128
NMI_HZ = $312A
SNAP_IDX = $3130
ARM_FLAG = $3131
SNAP_CNT = $3132
DRAW_IDX = $3134
WRITE_OK = $3214

P0 = $E0
P1 = $E2
ROW_PTR = $E4
ATTR = $E6
ROW_TMP = $E7
VAL16 = $E8
DIV_LO = $EC
DIV_MID = $ED
DIV_HI = $EE
REM_LO = $F0
REM_HI = $F1
DEN_LO = $F3
DEN_HI = $F4

LOOP_CYCLES = 190
TARGET_NMI_A = 128
TARGET_IRQ_B = 400

start:
    JMP main_init
render_final:
    JMP final_screen
wait_key:
    JMP key_loop
patch_type:
    JMP do_dump_row

main_init:
    LDX #0
save_zp:
    LDA $00,X
    STA $3200,X
    INX
    BNE save_zp
    LDX #0
save_monitor:
    LDA $03F0,X
    STA LOG,X
    INX
    CPX #16
    BNE save_monitor
    LDX #0
save_vectors:
    LDA $FFFA,X
    STA LOG+$10,X
    INX
    CPX #6
    BNE save_vectors
    LDA $45
    STA LOG+$4E
    PHP
    PLA
    STA LOG+$16
    TSX
    STX LOG+$43
    LDA ROMCARD_PORT
    STA SAVED_BANK
    STA LOG+$50
    SEI
    LDA #$10
    STA INT_DISABLE

    LDA #$4C
    STA $03FB
    LDA #<nmi_handler
    STA $03FC
    LDA #>nmi_handler
    STA $03FD
    LDA #<irq_handler
    STA $03FE
    LDA #>irq_handler
    STA $03FF

    LDA #$5A
    STA VIDEO_TEXT
    JSR clear_screen
    JSR draw_static_screen
    JSR run_phase1
    JSR run_phase2
    JSR run_phase3
    JSR run_phase4
    JSR compute_results
    JSR render_results
    JSR show_phase4
    JSR prepare_text_dump
    LDA #<str_saving
    STA P1
    LDA #>str_saving
    STA P1+1
    LDA #$36
    STA ATTR
    LDA #10
    LDY #0
    JSR print_num_at

    SEI
    LDA #$10
    STA INT_DISABLE
    LDX #0
restore_monitor:
    LDA LOG,X
    STA $03F0,X
    INX
    CPX #16
    BNE restore_monitor
    LDX #0
restore_vectors:
    LDA LOG+$10,X
    STA $FFFA,X
    INX
    CPX #6
    BNE restore_vectors
    LDA LOG+$4E
    STA $45
    LDX #0
restore_zp:
    LDA $3200,X
    STA $00,X
    INX
    BNE restore_zp
    RTS

prepare_text_dump:
    LDA #<TEXT
    STA P0
    LDA #>TEXT
    STA P0+1
    LDA #<TEXT_BUF
    STA P1
    LDA #>TEXT_BUF
    STA P1+1
    LDX #32
dump_row_loop:
    LDA #0
    STA $EA
    STA $EB
dump_col_loop:
    LDY $EA
    LDA (P0),Y
    INY
    INY
    STY $EA
    LDY $EB
    STA (P1),Y
    INC $EB
    LDA $EA
    CMP #64
    BNE dump_col_loop
    LDY $EB
    LDA #$8D
    STA (P1),Y
    INC $EB
    CLC
    LDA P0
    ADC #64
    STA P0
    LDA P0+1
    ADC #0
    STA P0+1
    CLC
    LDA P1
    ADC #33
    STA P1
    LDA P1+1
    ADC #0
    STA P1+1
    DEX
    BNE dump_row_loop
    LDY $EB
    LDA #0
    STA (P1),Y
    RTS

do_dump_row:
    LDA #<TEXT_BUF
    STA P0
    LDA #>TEXT_BUF
    STA P0+1
    LDX ROW_IDX
    BEQ row_ptr_ready
row_add_loop:
    CLC
    LDA P0
    ADC #33
    STA P0
    LDA P0+1
    ADC #0
    STA P0+1
    DEX
    BNE row_add_loop
row_ptr_ready:
    LDY #0
row_out_loop:
    LDA (P0),Y
    JSR cout_csw
    INY
    CPY #33
    BNE row_out_loop
    RTS

cout_csw:
    JMP ($0036)

nmi_snap_handler:
    PHA
    TXA
    PHA
    LDA ARM_FLAG
    BNE snap_record
    LDA #0
    STA SNAP_CNT
    STA SNAP_CNT+1
    LDA #1
    STA ARM_FLAG
    JMP snap_done
snap_record:
    LDX SNAP_IDX
    CPX #16
    BCS snap_done
    LDA SNAP_CNT
    STA LOG+$80,X
    LDA SNAP_CNT+1
    STA LOG+$90,X
    INX
    STX SNAP_IDX
snap_done:
    PLA
    TAX
    PLA
    RTI

run_phase4:
    LDA #<nmi_snap_handler
    STA $03FC
    LDA #>nmi_snap_handler
    STA $03FD
    LDA #0
    STA ARM_FLAG
    STA SNAP_IDX
    STA SNAP_CNT
    STA SNAP_CNT+1
    STA INT_ENABLE
snap_poll:
    INC SNAP_CNT
    BNE snap_no_carry
    INC SNAP_CNT+1
snap_no_carry:
    LDA SNAP_IDX
    CMP #16
    BNE snap_poll
    SEI
    LDA #$10
    STA INT_DISABLE
    RTS

ROW_IDX = $3210

nmi_handler:
    INC NMI_COUNT
    BNE nmi_done
    INC NMI_COUNT+1
nmi_done:
    RTI

irq_handler:
    LDA #1
    STA IRQ_FLAG
    PLA
    ORA #$04
    PHA
    LDX SAVED_BANK
    STA $C200,X
    LDA $45
    RTI

run_phase1:
    JSR reset_counters
    LDA #0
    STA INT_ENABLE
poll_loop:
    INC CYCLE_CNT
    BNE poll_no_carry
    INC CYCLE_CNT+1
poll_no_carry:
    LDA #0
    STA IRQ_FLAG
    CLI
    NOP
    SEI
    LDA IRQ_FLAG
    BEQ poll_high
    LDA #1
poll_high:
    CMP PREV_IRQ
    BEQ poll_same
    STA PREV_IRQ
    CMP #1
    BNE poll_same
    INC IRQ_PULSES
    BNE poll_same
    INC IRQ_PULSES+1
poll_same:
    LDX #30
poll_delay:
    DEX
    BNE poll_delay
    LDA NMI_COUNT
    CMP #TARGET_NMI_A
    BCC poll_loop
    SEI
    LDA #$10
    STA INT_DISABLE
    LDA NMI_COUNT
    STA NMI_A
    LDA NMI_COUNT+1
    STA NMI_A+1
    LDA IRQ_PULSES
    STA IRQ_A
    LDA IRQ_PULSES+1
    STA IRQ_A+1
    LDA CYCLE_CNT
    STA CYCLES_A
    LDA CYCLE_CNT+1
    STA CYCLES_A+1
    LDA #2
    LDX #27
    LDA #<str_ok
    STA P1
    LDA #>str_ok
    STA P1+1
    LDA #$2A
    STA ATTR
    JSR print_at
    JSR show_phase1
    RTS

run_phase2:
    JSR reset_counters
    LDA #0
    STA INT_ENABLE
poll_b_loop:
    LDA #0
    STA IRQ_FLAG
    CLI
    NOP
    SEI
    LDA IRQ_FLAG
    BEQ poll_b_high
    LDA #1
poll_b_high:
    CMP PREV_IRQ
    BEQ poll_b_same
    STA PREV_IRQ
    CMP #1
    BNE poll_b_same
    INC IRQ_PULSES
    BNE poll_b_same
    INC IRQ_PULSES+1
poll_b_same:
    LDX #30
poll_b_delay:
    DEX
    BNE poll_b_delay
    LDA IRQ_PULSES
    CMP #<TARGET_IRQ_B
    BNE poll_b_loop
    LDA IRQ_PULSES+1
    CMP #>TARGET_IRQ_B
    BNE poll_b_loop
    SEI
    LDA #$10
    STA INT_DISABLE
    LDA NMI_COUNT
    STA NMI_B
    LDA NMI_COUNT+1
    STA NMI_B+1
    LDA #5
    LDX #27
    LDA #<str_ok
    STA P1
    LDA #>str_ok
    STA P1+1
    LDA #$2A
    STA ATTR
    JSR print_at
    JSR show_phase2
    RTS

run_phase3:
    JSR reset_counters
    LDA #0
    STA INT_ENABLE
    JSR delay_second
    LDA #$10
    STA INT_DISABLE
    LDA NMI_COUNT
    STA NMI_C
    LDA NMI_COUNT+1
    STA NMI_C+1
    LDA #8
    LDX #27
    LDA #<str_ok
    STA P1
    LDA #>str_ok
    STA P1+1
    LDA #$2A
    STA ATTR
    JSR print_at
    LDA NMI_C+1
    STA VAL16+1
    LDA NMI_C
    STA VAL16
    JSR format_dec16_short
    LDA #9
    LDX #18
    JMP print_at

reset_counters:
    LDA #0
    STA NMI_COUNT
    STA NMI_COUNT+1
    STA IRQ_PULSES
    STA IRQ_PULSES+1
    STA CYCLE_CNT
    STA CYCLE_CNT+1
    STA PREV_IRQ
    BIT KBD_RESET
    RTS

compute_results:
    LDA #<128000
    STA DIV_LO
    LDA #>128000
    STA DIV_MID
    LDA #^128000
    STA DIV_HI
    LDA IRQ_A
    STA DEN_LO
    LDA IRQ_A+1
    STA DEN_HI
    JSR div_u24_u16
    LDA DIV_LO
    STA RATIO_A
    LDA DIV_MID
    STA RATIO_A+1

    LDA NMI_B
    STA DIV_LO
    LDA NMI_B+1
    STA DIV_MID
    LDA #0
    STA DIV_HI
    ASL DIV_LO
    ROL DIV_MID
    ROL DIV_HI
    ASL DIV_LO
    ROL DIV_MID
    ROL DIV_HI
    LDA DIV_LO
    CLC
    ADC NMI_B
    STA DIV_LO
    LDA DIV_MID
    ADC NMI_B+1
    STA DIV_MID
    LDA DIV_HI
    ADC #0
    STA DIV_HI
    LDA #2
    STA DEN_LO
    LDA #0
    STA DEN_HI
    JSR div_u24_u16
    LDA DIV_LO
    STA RATIO_B
    LDA DIV_MID
    STA RATIO_B+1

    CLC
    LDA RATIO_A
    ADC RATIO_B
    STA RATIO_AVG
    LDA RATIO_A+1
    ADC RATIO_B+1
    STA RATIO_AVG+1
    LSR RATIO_AVG+1
    ROR RATIO_AVG

    LDA RATIO_AVG
    STA DIV_LO
    LDA RATIO_AVG+1
    STA DIV_MID
    LDA #0
    STA DIV_HI
    LDA #100
    STA DEN_LO
    LDA #0
    STA DEN_HI
    JSR div_u24_u16
    LDA DIV_LO
    STA FRAME_X10

    LDA CYCLES_A
    STA DIV_LO
    LDA CYCLES_A+1
    STA DIV_MID
    LDA #0
    STA DIV_HI
    LDX #6
shift_cyc:
    ASL DIV_LO
    ROL DIV_MID
    ROL DIV_HI
    DEX
    BNE shift_cyc
    LDA DIV_LO
    STA $E8
    LDA DIV_MID
    STA $E9
    LDA DIV_HI
    STA $EA
    LSR DIV_HI
    ROR DIV_MID
    ROR DIV_LO
    CLC
    LDA DIV_LO
    ADC $E8
    STA DIV_LO
    LDA DIV_MID
    ADC $E9
    STA DIV_MID
    LDA DIV_HI
    ADC $EA
    STA DIV_HI
    SEC
    LDA DIV_LO
    SBC CYCLES_A
    STA DIV_LO
    LDA DIV_MID
    SBC CYCLES_A+1
    STA DIV_MID
    LDA DIV_HI
    SBC #0
    STA DIV_HI
    LDX #6
div_cyc6:
    LSR DIV_HI
    ROR DIV_MID
    ROR DIV_LO
    DEX
    BNE div_cyc6
    LDA DIV_LO
    STA CYC_PER_NMI
    LDA DIV_MID
    STA CYC_PER_NMI+1

    LDA NMI_C
    STA DIV_LO
    LDA NMI_C+1
    STA DIV_MID
    LDA #0
    STA DIV_HI
    JSR mul_1000
    CLC
    LDA DIV_LO
    ADC #<503
    STA DIV_LO
    LDA DIV_MID
    ADC #>503
    STA DIV_MID
    LDA DIV_HI
    ADC #0
    STA DIV_HI
    LDA #<1006
    STA DEN_LO
    LDA #>1006
    STA DEN_HI
    JSR div_u24_u16
    LDA DIV_LO
    STA NMI_HZ
    LDA DIV_MID
    STA NMI_HZ+1

    LDX #0
save_results:
    LDA RATIO_A,X
    STA LOG+$20,X
    INX
    CPX #12
    BNE save_results
    LDA #$A5
    STA LOG+$7F
    RTS

mul_1000:
    LDX #10
mul_shift10:
    ASL DIV_LO
    ROL DIV_MID
    ROL DIV_HI
    DEX
    BNE mul_shift10
    LDA DIV_LO
    STA $E8
    LDA DIV_MID
    STA $E9
    LDA DIV_HI
    STA $EA
    LDX #6
mul_shift_r6:
    LSR DIV_HI
    ROR DIV_MID
    ROR DIV_LO
    DEX
    BNE mul_shift_r6
    LDA DIV_LO
    STA DEN_LO
    LDA DIV_MID
    STA DEN_HI
    LSR DIV_MID
    ROR DIV_LO
    CLC
    LDA DIV_LO
    ADC DEN_LO
    STA DIV_LO
    LDA DIV_MID
    ADC DEN_HI
    STA DIV_MID
    SEC
    LDA $E8
    SBC DIV_LO
    STA DIV_LO
    LDA $E9
    SBC DIV_MID
    STA DIV_MID
    LDA $EA
    SBC #0
    STA DIV_HI
    RTS

div_u24_u16:
    LDA #0
    STA REM_LO
    STA REM_HI
    LDX #24
div_loop:
    ASL DIV_LO
    ROL DIV_MID
    ROL DIV_HI
    ROL REM_LO
    ROL REM_HI
    LDA REM_HI
    CMP DEN_HI
    BCC div_next
    BNE div_sub
    LDA REM_LO
    CMP DEN_LO
    BCC div_next
div_sub:
    LDA REM_LO
    SEC
    SBC DEN_LO
    STA REM_LO
    LDA REM_HI
    SBC DEN_HI
    STA REM_HI
    INC DIV_LO
div_next:
    DEX
    BNE div_loop
    RTS

render_results:
    LDA NMI_HZ+1
    STA VAL16+1
    LDA NMI_HZ
    STA VAL16
    JSR format_dec16_short
    LDA #12
    LDX #20
    JSR print_at

    LDA RATIO_AVG
    STA VAL16
    LDA RATIO_AVG+1
    STA VAL16+1
    JSR format_dec3
    LDA #<buf_num
    STA P1
    LDA #>buf_num
    STA P1+1
    LDA #$37
    STA ATTR
    LDA #13
    LDX #24
    JSR print_at

    LDA FRAME_X10
    STA VAL16
    LDA #0
    STA VAL16+1
    JSR format_dec1
    LDA #<buf_num
    STA P1
    LDA #>buf_num
    STA P1+1
    LDA #$37
    STA ATTR
    LDA #14
    LDX #18
    JSR print_at
    RTS

show_phase4:
    LDA #0
    STA DRAW_IDX
snap_draw_loop:
    LDX DRAW_IDX
    LDA LOG+$80,X
    STA VAL16
    LDA LOG+$90,X
    STA VAL16+1
    JSR format_dec16
    LDA #<buf_num
    STA P1
    LDA #>buf_num
    STA P1+1
    LDA #$37
    STA ATTR
    LDA DRAW_IDX
    CLC
    ADC #16
    LDY #0
    JSR print_num_at
    LDX DRAW_IDX
    CPX #0
    BEQ snap_draw_next
    LDA LOG+$80,X
    SEC
    SBC LOG+$7F,X
    STA VAL16
    LDA LOG+$90,X
    SBC LOG+$8F,X
    STA VAL16+1
    JSR format_dec16
    LDA #<buf_num
    STA P1
    LDA #>buf_num
    STA P1+1
    LDA #$37
    STA ATTR
    LDA DRAW_IDX
    CLC
    ADC #16
    LDY #20
    JSR print_num_at
snap_draw_next:
    INC DRAW_IDX
    LDA DRAW_IDX
    CMP #16
    BNE snap_draw_loop
    RTS

print_num_at:
    STY $EB
    STA ROW_TMP
    LDA #0
    STA ROW_PTR
    LDA ROW_TMP
    AND #$03
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    CLC
    ADC ROW_PTR
    STA ROW_PTR
    LDA ROW_TMP
    LSR A
    LSR A
    CLC
    ADC #$78
    STA ROW_PTR+1
    LDY $EB
    STY $EA
print_num_loop:
    LDY #0
    LDA (P1),Y
    BEQ print_num_done
    INC P1
    BNE print_num_no_carry
    INC P1+1
print_num_no_carry:
    LDY $EA
    STA (ROW_PTR),Y
    INY
    LDA ATTR
    STA (ROW_PTR),Y
    INY
    STY $EA
    BNE print_num_loop
print_num_done:
    RTS

final_screen:
    LDA WRITE_OK
    BEQ final_ok
    LDA #<str_write_err
    STA P1
    LDA #>str_write_err
    STA P1+1
    LDA #$31
    STA ATTR
    LDA #10
    LDY #0
    JMP final_show
final_ok:
    LDA #<str_write_ok
    STA P1
    LDA #>str_write_ok
    STA P1+1
    LDA #$33
    STA ATTR
    LDA #10
    LDY #0
final_show:
    JSR print_num_at
hang:
    JMP hang

key_loop:
    JMP hang

show_phase1:
    LDA NMI_A+1
    STA VAL16+1
    LDA NMI_A
    STA VAL16
    JSR format_dec16_short
    LDA #3
    LDX #7
    JSR print_at
    LDA IRQ_A+1
    STA VAL16+1
    LDA IRQ_A
    STA VAL16
    JSR format_dec16_short
    LDA #3
    LDX #19
    JMP print_at

show_phase2:
    LDA NMI_B+1
    STA VAL16+1
    LDA NMI_B
    STA VAL16
    JSR format_dec16_short
    LDA #6
    LDX #18
    JMP print_at

format_dec16_short:
    JSR format_dec16
    LDX #3
    LDA #<buf_num
    STA P1
    LDA #>buf_num
    STA P1+1
    LDA #$37
    STA ATTR
    RTS

format_dec16:
    LDA #0
    STA P0
    LDA #<10000
    STA P0+1
    LDA #>10000
    STA P0+2
    JSR format_digit
    LDA #1
    STA P0
    LDA #<1000
    STA P0+1
    LDA #>1000
    STA P0+2
    JSR format_digit
    LDA #2
    STA P0
    LDA #100
    STA P0+1
    LDA #>100
    STA P0+2
    JSR format_digit
    LDA #3
    STA P0
    LDA #10
    STA P0+1
    LDA #>10
    STA P0+2
    JSR format_digit
    LDA #4
    STA P0
    LDA #1
    STA P0+1
    LDA #>1
    STA P0+2
    JSR format_digit
    LDA #0
    STA buf_num+5
    RTS

format_digit:
    LDY #0
    LDX P0
dig_loop:
    LDA VAL16
    SEC
    SBC P0+1
    STA $E7
    LDA VAL16+1
    SBC P0+2
    BCC dig_done
    STA VAL16+1
    LDA $E7
    STA VAL16
    INY
    BNE dig_loop
dig_done:
    TYA
    ORA #$B0
    STA buf_num,X
    RTS

format_dec3:
    ; VAL16 -> "0.XXX" into buf_num
    JSR format_dec16
    LDA buf_num+4
    STA $E7
    LDA buf_num+2
    STA buf_num+2
    LDA buf_num+3
    STA buf_num+3
    LDA $E7
    STA buf_num+4
    LDA #$AE
    STA buf_num+1
    LDA #$B0
    STA buf_num
    LDA #0
    STA buf_num+5
    RTS

format_dec1:
    ; VAL16 -> "XX.X" into buf_num
    JSR format_dec16
    LDA buf_num+4
    STA $E7
    LDA buf_num+3
    STA buf_num+1
    LDA buf_num+2
    STA buf_num
    LDA #$AE
    STA buf_num+2
    LDA $E7
    STA buf_num+3
    LDA #0
    STA buf_num+4
    RTS

clear_screen:
    LDA #<TEXT
    STA P0
    LDA #>TEXT
    STA P0+1
    LDX #8
clear_outer:
    LDY #0
clear_inner:
    LDA #$A0
    STA (P0),Y
    INY
    LDA #$2A
    STA (P0),Y
    INY
    BNE clear_inner
    INC P0+1
    DEX
    BNE clear_outer
    RTS

draw_static_screen:
    LDX #0
draw_loop:
    TXA
    PHA
    ASL A
    TAY
    LDA screen_rows,Y
    STA P1
    LDA screen_rows+1,Y
    STA P1+1
    PLA
    JSR print_row
    INX
    CPX #32
    BNE draw_loop
    RTS

print_row:
    STA ROW_TMP
    LDA #0
    STA ROW_PTR+1
    TXA
    PHA
    LDA ROW_TMP
    AND #$03
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    STA ROW_PTR
    PLA
    LSR A
    LSR A
    CLC
    ADC #$78
    STA ROW_PTR+1
    LDY #0
print_row_loop:
    LDA (P1),Y
    STA (ROW_PTR),Y
    INY
    CPY #64
    BNE print_row_loop
    RTS

print_at:
    STA ROW_TMP
    TXA
    ASL A
    STA ROW_PTR
    LDA ROW_TMP
    AND #$03
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    ASL A
    CLC
    ADC ROW_PTR
    STA ROW_PTR
    LDA ROW_TMP
    LSR A
    LSR A
    CLC
    ADC #$78
    STA ROW_PTR+1
    LDY #0
    STY $EA
print_at_loop:
    LDY #0
    LDA (P1),Y
    BEQ print_at_done
    INC P1
    BNE print_at_no_carry
    INC P1+1
print_at_no_carry:
    LDY $EA
    STA (ROW_PTR),Y
    INY
    LDA ATTR
    STA (ROW_PTR),Y
    INY
    STY $EA
    BNE print_at_loop
print_at_done:
    RTS

delay_second:
    LDA #4
    STA P0
delay_outer:
    LDY #200
delay_middle:
    LDX #250
delay_inner:
    DEX
    BNE delay_inner
    DEY
    BNE delay_middle
    DEC P0
    BNE delay_outer
    RTS

screen_rows:
    .word row00, row01, row02, row03, row04, row05, row06, row07, row08, row09
    .word row10, row11, row12, row13, row14, row15, row16, row17, row18, row19
    .word row20, row21, row22, row23, row24, row25, row26, row27, row28, row29
    .word row30, row31

row00: .row "ТЕСТ ПРЕРЫВАНИЙ АГАТ-7", $2A
row01: .row "ЧАСТОТА NMI ПО ТАЙМЕРУ IRQ", $2A
row02: .row "ЭТАП 1: ЗАМЕР 128 NMI...", $2A
row03: .row "  NMI=        IRQ=", $2A
row04: .row "", $2A
row05: .row "ЭТАП 2: ЗАМЕР 400 IRQ...", $2A
row06: .row "  IRQ=400  NMI=", $2A
row07: .row "", $2A
row08: .row "ЭТАП 3: КОНТРОЛЬ 1 СЕК...", $2A
row09: .row "  NMI ЗА 1 СЕК:", $2A
row10: .row "", $2A
row11: .row "РЕЗУЛЬТАТЫ:", $2A
row12: .row "  ЧАСТОТА NMI:            ГЦ", $2A
row13: .row "  ОТНОШЕНИЕ NMI/IRQ: 0.", $2A
row14: .row "  NMI НА 10 IRQ:", $2A
row15: .row "SNAP      DELTA (ТИК=18 ТАКТОВ)", $36
row16: .row "", $2A
row17: .row "", $2A
row18: .row "", $2A
row19: .row "", $2A
row20: .row "", $2A
row21: .row "", $2A
row22: .row "", $2A
row23: .row "", $2A
row24: .row "", $2A
row25: .row "", $2A
row26: .row "", $2A
row27: .row "", $2A
row28: .row "", $2A
row29: .row "", $2A
row30: .row "", $2A
row31: .row "", $2A

str_ok: .str "OK"
str_saving: .str "ИДЕТ ЗАПИСЬ РЕЗУЛЬТАТОВ"
str_write_ok: .str "ЗАПИСАНЫ LOG.B И REPORT.T"
str_write_err: .str "ОШИБКА ЗАПИСИ LOG.B!"

buf_num = $5300
TEXT_BUF = $5400
