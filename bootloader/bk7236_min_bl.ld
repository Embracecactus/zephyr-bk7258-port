ENTRY(reset_handler)

SECTIONS
{
  . = 0x02000000;
  .text : { *(.text*) }
}
