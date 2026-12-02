# Disassembly Tools

It's a set of tools for making annotated disassemblies.

## Current features

- NES disassembly (through py65)
- x86 disassembly (through capstone)
- Labels (bank-aware)
- Type annotations
- Enums, Flags
- Extremely bad DOS support

## Future features

- Custom bank definitions
- More ASM customisation
- Automated entire ROM dumps
- CA65 build compatibility / exactness check
- Structures
- Blank lines after subroutine endings
- Pattern scanning (find all instructions like `LDA #nn` before `JSR DoSomething`)
- NES simulator (trace code as it runs)
