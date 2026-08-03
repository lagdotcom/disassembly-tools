from typing import TYPE_CHECKING

from dtools.builtin_types import builtin_types

if TYPE_CHECKING:
    from py65.devices.mpu6502 import MPU
    from py65.disassembler import AddressParser

    from dtools.labels import Labels
    from dtools.types import TypeFormatter, TypeSpec


class DisassemblerContext:
    mpu: "MPU"
    parser: "AddressParser"
    ram_labels: "Labels"
    rom_labels: dict[int, "Labels"]
    types: dict[str, "TypeFormatter"]
    type_annotations: dict[int, dict[int, "TypeSpec"]]

    def add_auto_label(self, addr: int): ...
    def auto_label_for(self, addr: int) -> str: ...

    def get_mapped_bank(self, addr: int) -> int | None: ...

    def get_type_annotation(self, addr: int) -> "TypeSpec | None": ...

    def set_memory_map(self, mapped: dict[int, int]): ...

    def disassemble_op(self, addr: int) -> tuple[int, str, str]: ...

    def resolve_type(self, annotation: "TypeSpec"):
        fmt = self.types.get(annotation.name) or builtin_types.get(annotation.name)
        if not fmt:
            raise Exception(f"unknown type: {annotation.name}")
        return fmt

    def emit_type(
        self,
        annotation: "TypeSpec",
        addr: int,
    ):
        return self.resolve_type(annotation).process(annotation, addr, self)

    def get_immediate(
        self,
        annotation: "TypeSpec",
        addr: int,
    ):
        return self.resolve_type(annotation).evaluate(annotation, addr, self)

    def disassemble_bank(self, mapped: dict[int, int], start_addr: int, end_addr: int):
        self.set_memory_map(mapped)
        self.mpu.pc = start_addr
        self.disassembly: dict[int, str] = {}

        addr = start_addr
        while addr < end_addr:
            ty = self.get_type_annotation(addr)
            if ty:
                size = self.emit_type(ty, addr)
            else:
                size, op, operands = self.disassemble_op(addr)
                if op == "???":
                    op = ".byte"
                    operands = "$" + self.mpu.BYTE_FORMAT % self.mpu.ByteAt(addr)
                self.emit(addr, op, operands)
            addr += size

        for addr, asm in self.disassembly.items():
            label = self.parser.label_for(addr)
            prefix = " " * 10
            if label:
                if len(label) < 9:
                    print(f"{label + ':':9} ", end="")
                    prefix = ""
                else:
                    print(f"{label}:")
            print(f"{prefix}{asm}".rstrip())

    def emit(self, addr: int, op: str, operands: str, comment: str | None = None):
        comment_addr = self.mpu.ADDR_FORMAT % addr
        self.disassembly[addr] = (
            f"{op:9} {operands:31} ; {comment_addr} {comment if comment else ''}"
        )
