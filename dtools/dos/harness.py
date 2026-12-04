from dataclasses import dataclass
from io import BufferedReader, TextIOWrapper
from struct import unpack
from typing import Self

import capstone

from dtools.config import Config
from dtools.context import DisassemblerContext
from dtools.types import TypeSpec

PARAGRAPH_SZ = 16
PAGE_SZ = 512


@dataclass
class SegOff:
    seg: int
    off: int

    def __repr__(self) -> str:
        return f"{self.seg:04x}:{self.off:04x}"

    def __abs__(self) -> int:
        return self.seg * PARAGRAPH_SZ + self.off

    def __hash__(self) -> int:
        return abs(self)

    def __eq__(self, value: object) -> bool:
        if isinstance(value, SegOff):
            return abs(self) == abs(value)
        return False

    def __lt__(self, other: Self) -> bool:
        return abs(self) < abs(other)

    def __le__(self, other: Self) -> bool:
        return abs(self) <= abs(other)

    def __add__(self, bytes: int):
        return SegOff(self.seg, self.off + bytes)

    def __sub__(self, other: Self):
        return SegOff(self.seg - other.seg, self.off - other.off)

    def as_label(self):
        return f"S{self.seg:04x}_{self.off:04x}"

    def copy(self):
        return SegOff(self.seg, self.off)


@dataclass
class Section:
    start: SegOff
    end: SegOff

    def __contains__(self, item: SegOff):
        return self.start <= item < self.end

    def contains(self, addr: int):
        return abs(self.start) <= addr < abs(self.end)


class MZHeader:
    @staticmethod
    def check(f: BufferedReader):
        o = f.tell()
        b = f.read(2)
        f.seek(o)
        return b == b"MZ"

    extra: int  # bytes in last page
    pages: int  # number of whole/partial pages
    header: int  # paragraphs in header
    min_alloc: int  # paragraphs required by program
    max_alloc: int  # paragraphs requested by program
    initial_ss: int
    initial_sp: int
    checksum: int
    initial_ip: int
    initial_cs: int
    relocations: list[SegOff]
    overlay: int  # zero if main exe

    def __init__(self, f: BufferedReader):
        (
            magic,
            self.extra,
            self.pages,
            reloc_count,
            self.header,
            self.min_alloc,
            self.max_alloc,
            self.initial_ss,
            self.initial_sp,
            self.checksum,
            self.initial_ip,
            self.initial_cs,
            reloc_ptr,
            self.overlay,
        ) = unpack("<2sHHHHHHHHHHHHH", f.read(28))
        if magic != b"MZ":
            raise Exception("MZ magic not present")

        self.relocations = []
        f.seek(reloc_ptr)
        for _ in range(reloc_count):
            offset, segment = unpack("<HH", f.read(4))
            self.relocations.append(SegOff(segment, offset))

    @property
    def header_size(self):
        return self.header * PARAGRAPH_SZ

    @property
    def program_start(self):
        return SegOff(self.header, 0)

    @property
    def program_size(self):
        return (self.pages - 1) * PAGE_SZ + (self.extra or PAGE_SZ) - self.header_size


class DOSExe(DisassemblerContext[SegOff]):
    def __init__(self, config: Config, base_seg: int | None = None):
        self.config = config
        base_seg = base_seg or config.meta.load_segment or 0
        self.base = SegOff(base_seg, 0)
        self.byte_order = "little"
        f = config.meta.base_img.open("rb")
        if MZHeader.check(f):
            self.header = MZHeader(f)
            f.seek(self.header.header_size)
            self.raw = f.read(self.header.program_size)

            # automatic section guessing (stolen from Ghidra)
            segments = set[int]()
            for r in self.header.relocations:
                raw_offset = abs(r)
                seg = int.from_bytes(self.raw[raw_offset : raw_offset + 2], "little")
                segments.add(seg)
            addr = self.base.copy()
            self.sections = list[Section]()
            for seg in sorted(segments):
                new_addr = SegOff(seg + self.base.seg, 0)
                self.sections.append(Section(addr, new_addr))
                addr = new_addr.copy()

            remaining = len(self.raw) - abs(addr - self.base)
            self.sections.append(Section(addr, addr + remaining))

            # TODO use CS and SS too?

        self.cs = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
        self.cs.detail = True

    def set_memory_map(self, mapped: dict[str, int]) -> None:
        # TODO
        pass

    def byte_at(self, addr: SegOff) -> int:
        return self.raw[abs(addr - self.base)]

    def get_bytes(self, addr: SegOff, size: int) -> list[int]:
        start = abs(addr - self.base)
        return list(self.raw[start : start + size])

    def fmt_byte(self, value: int) -> str:
        return f"{value:02x}"

    def fmt_addr(self, addr: SegOff) -> str:
        for s in self.sections:
            if addr in s:
                offset = abs(addr) - abs(s.start)
                return repr(SegOff(s.start.seg, offset))
        return f"{addr:08x}"

    def disassemble_op(self, addr: SegOff) -> tuple[int, str, str]:
        raw_offset = abs(addr - self.base)
        raw_bytes = self.raw[raw_offset : raw_offset + 16]  # should be enough
        for insn in self.cs.disasm(raw_bytes, addr.off, 1):
            if insn.group(capstone.x86_const.X86_GRP_CALL) or insn.group(
                capstone.x86_const.X86_GRP_JUMP
            ):
                # long call
                if insn.op_count(capstone.CS_OP_IMM) == 2:
                    seg = insn.op_find(capstone.CS_OP_IMM, 1).imm
                    off = insn.op_find(capstone.CS_OP_IMM, 2).imm
                    target = SegOff(self.base.seg + seg, off)
                    label = self.auto_label_for(target)
                    return insn.size, insn.mnemonic, label
                elif insn.group(capstone.x86_const.X86_GRP_BRANCH_RELATIVE):
                    off = insn.op_find(capstone.CS_OP_IMM, 1).imm
                    target = SegOff(addr.seg, off)
                    label = self.auto_label_for(target)
                    return insn.size, insn.mnemonic, label
            return insn.size, insn.mnemonic, insn.op_str
        return 1, "???", ""

    def disassemble_section(
        self,
        mapped: dict[str, int],
        section: Section,
        addr: SegOff,
        f: TextIOWrapper,
    ):
        self.current_section = section
        self.disassemble_bank(mapped, addr, section.end, f)

    def get_label(self, addr: SegOff) -> str | None:
        return self.config.labels["ROM"].get(abs(addr))

    def add_auto_label(self, addr: SegOff):
        key = abs(addr)
        if key not in self.config.labels["ROM"]:
            label = addr.as_label()
            self.config.labels["ROM"][key] = label

    def auto_label_for(self, addr: SegOff) -> str:
        self.add_auto_label(addr)
        return self.config.labels["ROM"][abs(addr)]

    def get_type_annotation(self, addr: SegOff) -> TypeSpec | None:
        return self.config.type_annotations["ROM"].get(abs(addr))
