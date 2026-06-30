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

loop:
    movs r4, #'B'
    str  r4, [r3]
    movs r4, #'3'
    str  r4, [r3]
    movs r4, #'\r'
    str  r4, [r3]
    movs r4, #'\n'
    str  r4, [r3]

    ldr  r2, =0x00100000

delay:
    subs r2, r2, #1
    bne  delay

    /* Keep SWD/debug enabled while looping. */
    ldr  r0, =0x440100E0
    movs r1, #1
    mvns r1, r1
    str  r1, [r0]
    str  r1, [r0, #4]

    b    loop

.global nmi_handler
.thumb_func
nmi_handler:
    b    nmi_handler

.global default_handler
.thumb_func
default_handler:
    b    default_handler
