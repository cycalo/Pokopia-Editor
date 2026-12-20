/* int guest_call(fn, MtCall *regs, const void *stack, size_t bytes): x0..x7 and v0..v7 in and out, the stack arguments copied */
.section .text.guest_call, "ax", %progbits
.global guest_call
.hidden guest_call
.type guest_call, %function
guest_call:
  hint #34
  stp x29, x30, [sp, #-32]!
  mov x29, sp
  stp x19, x20, [sp, #16]
  mov x19, x1
  mov x16, x0
  sub sp, sp, x3
1:cbz x3, 2f
  sub x3, x3, #16
  add x11, x2, x3
  ldp x9, x10, [x11]
  b 3f
2:ldp q0, q1, [x19, #64]
  ldp q2, q3, [x19, #96]
  ldp q4, q5, [x19, #128]
  ldp q6, q7, [x19, #160]
  ldp x0, x1, [x19]
  ldp x2, x3, [x19, #16]
  ldp x4, x5, [x19, #32]
  ldp x6, x7, [x19, #48]
  blr x16
  stp x0, x1, [x19]
  stp x2, x3, [x19, #16]
  stp x4, x5, [x19, #32]
  stp x6, x7, [x19, #48]
  stp q0, q1, [x19, #64]
  stp q2, q3, [x19, #96]
  stp q4, q5, [x19, #128]
  stp q6, q7, [x19, #160]
  mov w0, #0
  mov sp, x29
  ldp x19, x20, [sp, #16]
  ldp x29, x30, [sp], #32
  ret
3:add x11, sp, x3
  stp x9, x10, [x11]
  b 1b
