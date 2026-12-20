/* The module as an NSO wants it: code, read-only data, data, each on its own pages; the loader (rtld) finds MOD0 through the second word. */
SECTIONS {
  . = 0;
  .text : { KEEP(*(.text.head)) *(.text.entry) *(.text .text.*) }
  .plt : { *(.plt) *(.plt.*) *(.iplt) }
  . = ALIGN(0x1000);
  .rodata : { KEEP(*(.rodata.mod0)) *(.rodata .rodata.*) }
  .hash : { *(.hash) }
  .gnu.hash : { *(.gnu.hash) }
  .dynsym : { *(.dynsym) }
  .dynstr : { *(.dynstr) }
  .rela.dyn : { *(.rela.*) }
  .rela.plt : { *(.rela.plt) }
  . = ALIGN(0x1000);
  .data : { *(.data.rel.ro .data.rel.ro.*) *(.data .data.*) }
  .dynamic : { *(.dynamic) }
  .got : { *(.got) *(.got.plt) }
  . = ALIGN(16);
  __data_end = .;
  . = ALIGN(0x1000);
  .bss (NOLOAD) : { __bss_start = .; *(.bss .bss.*) *(COMMON) . = ALIGN(0x1000); __bss_end = .; }
  /DISCARD/ : { *(.comment) *(.note*) *(.eh_frame*) *(.ARM.*) *(.llvm*) *(.init_array*) *(.fini_array*) *(.interp) }
}
