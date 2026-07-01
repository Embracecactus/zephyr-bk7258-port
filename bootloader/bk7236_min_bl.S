.syntax unified
.cpu cortex-m33
.thumb

.section .text,"ax"
.org 0x000
.word 0x2809F700
.word reset_handler + 1
.word nmi_handler + 1
.word default_handler + 1
.rept 60
.word default_handler + 1
.endr

.org 0x100
.ascii "BK7236"
.byte 0x10, 0x00

.org 0x108
.rept 62
.word reset_handler + 1
.endr

.org 0x200
.global reset_handler
.thumb_func
reset_handler:
    cpsid i

    /* Enable SWD/debug. */
    ldr  r0, =0x440100E0
    movs r1, #1
    mvns r1, r1
    str  r1, [r0]
    str  r1, [r0, #4]

    /* Disable/feed AON WDT and APB WDT with the required key sequence. */
    ldr  r0, =0x44000600     /* AON_WDT_CTRL */
    ldr  r1, =0x005A0000     /* key1, period=0 */
    str  r1, [r0]
    ldr  r1, =0x00A50000     /* key2, period=0 */
    str  r1, [r0]

    ldr  r0, =0x44800008     /* WDT global_ctrl */
    movs r1, #1
    str  r1, [r0]
    ldr  r0, =0x44800010     /* WDT ctrl */
    ldr  r1, =0x005A0000     /* key1, period=0 */
    str  r1, [r0]
    ldr  r1, =0x00A50000     /* key2, period=0 */
    str  r1, [r0]

    /* Configure GPIO0/1 like the known-good UART1 probe state. */
    ldr  r0, =0x440100C0     /* GPIO0..7 peripheral mode */
    movs r1, #0
    str  r1, [r0]
    ldr  r0, =0x44000400     /* GPIO0: UART_ID_1 TXD */
    ldr  r1, =0x00000078
    str  r1, [r0]
    ldr  r0, =0x44000404     /* GPIO1: UART_ID_1 RXD */
    ldr  r1, =0x00150078
    str  r1, [r0]

    /* Also preserve the known-good GPIO10/11 boot UART state. */
    ldr  r0, =0x440100C4     /* GPIO8..15 peripheral mode */
    movs r1, #0
    str  r1, [r0]
    ldr  r0, =0x44000428     /* GPIO10 */
    ldr  r1, =0x0015007C
    str  r1, [r0]
    ldr  r0, =0x4400042C     /* GPIO11 */
    ldr  r1, =0x00000078
    str  r1, [r0]

    /* Enable UART1 clock. */
    ldr  r0, =0x44010030
    ldr  r1, [r0]
    movs r2, #0x400
    orrs r1, r1, r2
    str  r1, [r0]

    /* Configure UART1 like the known-good probe state. */
    ldr  r0, =0x45830008     /* UART1 global_ctrl */
    movs r1, #1
    str  r1, [r0]
    ldr  r0, =0x45830010     /* clk_div=0x37, 8-bit data, TX enable */
    ldr  r1, =0x00003719
    str  r1, [r0]

    ldr  r3, =0x4583001C

    /* Practice A: check app header only, do not jump. */

    /* Print "BL\r\n". */
    movs r4, #'B'
    str  r4, [r3]
    movs r4, #'L'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Print "APP?\r\n". */
    movs r4, #'A'
    str  r4, [r3]
    movs r4, #'P'
    str  r4, [r3]
    movs r4, #'P'
    str  r4, [r3]
    movs r4, #'?'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Read app vector table. Keep these values for J-Link regs. */
    ldr  r5, =0x02010000
    ldr  r6, [r5]        /* r6 = app MSP */
    ldr  r7, [r5, #4]    /* r7 = app Reset_Handler */

    /* Check app MSP: 0x28000000 <= r6 <= 0x280A0000. */
    ldr  r0, =0x28000000
    cmp  r6, r0
    blo  bad_app
    ldr  r0, =0x280A0000
    cmp  r6, r0
    bhi  bad_app

    /* Check app Reset_Handler Thumb bit. */
    movs r0, #1
    ands r0, r7
    beq  bad_app

    /* Check app magic at 0x02010100: "BK7236\0\0". */
    ldr  r4, =0x02010100
    ldr  r0, [r4]
    ldr  r1, =0x32374B42     /* bytes: 42 4B 37 32 = "BK72" */
    cmp  r0, r1
    bne  bad_app

    ldr  r0, [r4, #4]
    ldr  r1, =0x00003633     /* bytes: 33 36 00 00 = "36\0\0" */
    cmp  r0, r1
    bne  bad_app

valid_app:
    /* Print "OK\r\n" and stop here. */
    movs r4, #'O'
    str  r4, [r3]
    movs r4, #'K'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Print "JMP\r\n" before changing CPU state. */
    movs r4, #'J'
    str  r4, [r3]
    movs r4, #'M'
    str  r4, [r3]
    movs r4, #'P'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    /* Switch exception vector table to app. */
    ldr  r0, =0xE000ED08
    ldr  r1, =0x02010000
    str  r1, [r0]

    /* Use app stack and branch to app Reset_Handler. */
    msr  msp, r6
    bx   r7
    
valid_loop:
    /* Keep SWD/debug enabled while stopped in Practice A. */
    ldr  r0, =0x440100E0
    movs r1, #1
    mvns r1, r1
    str  r1, [r0]
    str  r1, [r0, #4]
    b    valid_loop

bad_app:
    /* Print "BAD\r\n" and stop here. */
    movs r4, #'B'
    str  r4, [r3]
    movs r4, #'A'
    str  r4, [r3]
    movs r4, #'D'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

bad_loop:
    /* Keep SWD/debug enabled while stopped in Practice A. */
    ldr  r0, =0x440100E0
    movs r1, #1
    mvns r1, r1
    str  r1, [r0]
    str  r1, [r0, #4]
    b    bad_loop
    
.global nmi_handler
.thumb_func
nmi_handler:
    b    nmi_handler

.global default_handler
.thumb_func
default_handler:
    b    default_handler
