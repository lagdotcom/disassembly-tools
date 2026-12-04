from io import BufferedReader, TextIOWrapper
from typing import TYPE_CHECKING, Generic, Protocol, Self, TypeVar

from dtools.builtin_types import builtin_types

if TYPE_CHECKING:
    from dtools.config import BankConfig, Config
    from dtools.types import ByteOrder, TypeSpec


class Address(Protocol):
    def __abs__(self) -> int: ...
    def __add__(self, value: int, /) -> Self: ...
    def __eq__(self, value: object, /) -> bool: ...
    def __hash__(self) -> int: ...
    def __lt__(self, value: Self, /) -> bool: ...


AddrT = TypeVar("AddrT", bound=Address)


class DisassemblerContext(Generic[AddrT]):
    byte_order: "ByteOrder"
    config: "Config"

    def add_auto_label(self, addr: AddrT) -> None: ...
    def auto_label_for(self, addr: AddrT) -> str: ...
    def byte_at(self, addr: AddrT) -> int: ...
    def disassemble_op(self, addr: AddrT) -> tuple[int, str, str]: ...
    def fmt_addr(self, addr: AddrT) -> str: ...
    def fmt_byte(self, value: int) -> str: ...
    def get_bytes(self, addr: AddrT, size: int) -> list[int]: ...
    def get_label(self, addr: AddrT) -> str | None: ...
    def get_mapped_bank(self, addr: AddrT) -> str | None: ...
    def get_type_annotation(self, addr: AddrT) -> "TypeSpec | None": ...
    def resolve_raw_pointer(self, value: int) -> AddrT: ...
    def set_memory_map(self, mapped: dict[str, int]) -> None: ...
    def set_pc(self, addr: AddrT): ...

    def resolve_type(self, annotation: "TypeSpec"):
        fmt = self.config.types.get(annotation.name) or builtin_types.get(
            annotation.name
        )
        if not fmt:
            raise Exception(f"unknown type: {annotation.name}")
        return fmt

    def emit_type(
        self,
        annotation: "TypeSpec",
        addr: AddrT,
    ):
        return self.resolve_type(annotation).process(annotation, addr, self)

    def get_immediate(
        self,
        annotation: "TypeSpec",
        addr: AddrT,
    ):
        return self.resolve_type(annotation).evaluate(annotation, addr, self)

    def disassemble_bank(
        self,
        mapped: dict[str, int],
        start_addr: AddrT,
        end_addr: AddrT,
        f: TextIOWrapper,
    ):
        self.set_memory_map(mapped)
        self.set_pc(start_addr)
        self.disassembly: dict[AddrT, str] = {}

        addr = start_addr
        while addr < end_addr:
            ty = self.get_type_annotation(addr)
            if ty:
                size = self.emit_type(ty, addr)
            else:
                size, op, operands = self.disassemble_op(addr)
                if op == "???":
                    op = ".byte"
                    operands = "$" + self.fmt_byte(self.byte_at(addr))
                self.emit(addr, op, operands)
            addr += size

        for addr, asm in self.disassembly.items():
            label = self.get_label(addr)
            prefix = " " * 10
            if label:
                if len(label) < 9:
                    f.write(f"{label + ':':9} ")
                    prefix = ""
                else:
                    f.write(f"{label}:\n")
            f.write(f"{prefix}{asm}".rstrip() + "\n")

    def emit(self, addr: AddrT, op: str, operands: str, comment: str | None = None):
        self.disassembly[addr] = (
            f"{op:9} {operands:31} ; {self.fmt_addr(addr)} {comment if comment else ''}"
        )

    def read_rom(self, f: BufferedReader, banks: dict[str, "BankConfig"]):
        self.banks: dict[str, bytes] = {}
        for config in banks.values():
            for idx in range(config.count):
                name = config.get_name(idx)
                if config.ram:
                    raw = bytes(config.size)
                else:
                    raw = f.read(config.size)
                    if len(raw) != config.size:
                        raise Exception(
                            f"failed to read {name}: got {len(raw):x} bytes instead of {config.size:x}"
                        )
                self.banks[name] = raw
