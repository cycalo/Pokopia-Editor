/* The start of the module, and what the game's loader looks for. */
.section .text.head, "ax", %progbits
.global module_head
.hidden module_head
module_head:
  .word 0
  .word mod0 - module_head

.section .rodata.mod0, "a", %progbits
.p2align 2
mod0:
  .ascii "MOD0"
  .word _DYNAMIC - mod0
  .word __bss_start - mod0
  .word __bss_end - mod0
  .word 0, 0
  .word module_object - mod0

.section .bss.module_object, "aw", %nobits
.p2align 4
module_object: .skip 0x200
.hidden _DYNAMIC, __bss_start, __bss_end
