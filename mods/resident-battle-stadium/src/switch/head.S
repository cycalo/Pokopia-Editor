/* The start of the module, and what the game's loader looks for. */
.section .text.head, "ax", %progbits
.global module_head
.hidden module_head
module_head:
  .word 0
  .word mod0 - module_head

/* After the module object come three ranges, as in the system's own modules: read-only after start (none), the name, the build ID. The
 * system's library reads them when a game asks for the list of its modules (kaiHEN pull request 80: games crashed without them). */
.section .rodata.mod0, "a", %progbits
.p2align 2
name:
  .word 0, name_end - name_text
name_text:
  .ascii "battle_stadium"
name_end:
.p2align 2
build_note:
  .word 4, 20, 3
  .ascii "GNU\0"
  .ascii "ResidentBattleStadim"
build_note_end:
.global mod0
.hidden mod0
mod0:
  .ascii "MOD0"
  .word _DYNAMIC - mod0
  .word __bss_start - mod0
  .word __bss_end - mod0
  .word 0, 0
  .word module_object - mod0
  .word 0, 0
  .word name - mod0, name_end - mod0
  .word build_note - mod0, build_note_end - mod0
  .skip 40

.section .bss.module_object, "aw", %nobits
.p2align 4
module_object: .skip 0x200
.hidden _DYNAMIC, __bss_start, __bss_end
