from enum import IntEnum, IntFlag
from io import BufferedReader
from struct import unpack

from py65.devices.mpu6502 import MPU
from py65.disassembler import AddressParser

from dtools.config import BankConfig, Config
from dtools.context import DisassemblerContext
from dtools.labels import rebase_labels
from dtools.nes.disassembler import disassemble_op


class Flags6(IntFlag):
    HORIZONTAL_NAMETABLE = 0x01
    HAS_PRG_RAM = 0x02
    HAS_TRAINER = 0x04
    ALT_NAMETABLE_LAYOUT = 0x08


class SystemType(IntEnum):
    NES = 0
    VC_UNISYSTEM = 1
    PLAYCHOICE_10 = 2
    EXTENDED = 3


class Mapper(IntEnum):
    NROM = 0
    SxROM = 1  # MMC1
    UxROM = 2
    CNROM = 3
    TxROM = 4  # MMC3/6
    ExROM = 5  # MMC5
    AxROM = 7
    PxROM = 9  # MMC2
    FxROM = 10  # MMC4
    CPROM = 13
    BNROM = 34
    GxROM = 66
    TxSROM = 118  # MMC3
    TQROM = 119  # MMC3
    DxROM = 206


class Flags9(IntFlag):
    PAL = 1


PRG_ROM_SIZE = 0x4000
CHR_ROM_SIZE = 0x2000


class iNESHeader:
    @staticmethod
    def check(f: BufferedReader):
        o = f.tell()
        b = f.read(4)
        f.seek(o)
        return b == b"NES\x1a"

    def __init__(self, f: BufferedReader):
        magic, prg_count, chr_count, f6, f7, f8, f9, _f10, _unused = unpack(
            "<4sbbbbbbb5s", f.read(16)
        )
        if magic != b"NES\x1a":
            raise Exception("NES magic not present")
        self.prg_count, self.chr_count, self.prg_ram_count = prg_count, chr_count, f8
        self.f6 = Flags6(f6 & 0x0F)
        self.system = SystemType(f7 & 0x03)
        self.header_ver = (f7 & 0x0C) >> 2
        self.mapper = Mapper((f7 & 0xF0) | ((f6 & 0xF0) >> 4))
        self.f9 = Flags9(f9)

    def print(self):
        print(f"PRG ROM: {self.prg_count} * 16kb")
        print(f"CHR ROM: {self.chr_count} * 8kb")
        print(f"Flags 6: {self.f6.name}")
        print(f"System: {self.system.name}")
        print(f"Header: v{self.header_ver}")
        print(f"Mapper: {self.mapper.value} ({self.mapper.name})")
        print(
            f"PRG RAM: {1 if (self.prg_ram_count == 0 and self.f6 & Flags6.HAS_PRG_RAM) else self.prg_ram_count} * 8kb"
        )
        print(f"Flags 9: {self.f9.name}")

    def get_bank_config(self):
        config: list[BankConfig] = []
        config.append(BankConfig("PRG", self.prg_count, PRG_ROM_SIZE))
        config.append(BankConfig("CHR", self.chr_count, CHR_ROM_SIZE))
        return config


class NESRom(DisassemblerContext):
    def __init__(self, config: Config):
        self.config = config
        self.byte_order = "big"
        f = config.meta.base_rom.open("rb")
        if iNESHeader.check(f):
            self.header = iNESHeader(f)
            if self.header.f6 & Flags6.HAS_TRAINER:
                self.trainer = f.read(512)
            self.read_roms(f, config.meta.banks or self.header.get_bank_config())
        self.mpu = MPU()
        self.set_memory_map({})

    def fmt_byte(self, value: int):
        return self.mpu.BYTE_FORMAT % value

    def fmt_addr(self, addr: int):
        return self.mpu.ADDR_FORMAT % addr

    def set_pc(self, addr: int):
        self.mpu.pc = addr

    def read_roms(self, f: BufferedReader, banks: list[BankConfig]):
        self.banks: dict[str, bytes] = {}
        for config in banks:
            for idx in range(config.count):
                name = config.get_name(idx)
                self.banks[name] = f.read(config.size)

    def get_parser(self, mapped: dict[str, int]):
        all_labels = self.config.ram_labels
        for name, base in mapped.items():
            bank = self.banks[name]
            all_labels |= rebase_labels(
                self.config.rom_labels.get(name, {}), base, len(bank)
            )
        return AddressParser(labels={v: k for k, v in all_labels.items()})

    def set_memory_map(self, mapped: dict[str, int]):
        self.memory_map = mapped
        memory = [0] * 0x10000
        for name, base in mapped.items():
            raw = self.banks[name]
            memory[base : base + len(raw)] = raw
        self.memory = memory
        self.mpu.memory = memory
        self.parser = self.get_parser(mapped)

    def byte_at(self, addr: int) -> int:
        return self.mpu.ByteAt(addr)

    def get_bytes(self, addr: int, size: int):
        return self.mpu.memory[addr : addr + size]

    def get_label(self, addr: int):
        return self.parser.label_for(addr)

    def add_auto_label(self, addr: int):
        if not self.parser.label_for(addr) and addr >= 0x8000:
            self.parser.labels["L" + self.mpu.ADDR_FORMAT % addr] = addr

    def auto_label_for(self, addr: int):
        self.add_auto_label(addr)
        return self.parser.label_for(addr, "$" + self.mpu.ADDR_FORMAT % addr)

    def get_mapped_bank(self, addr: int):
        for name, base in self.memory_map.items():
            end = base + len(self.banks[name])
            if addr >= base and addr < end:
                return name

    def get_type_annotation(self, addr: int):
        bank_name = self.get_mapped_bank(addr)
        if bank_name is None:
            return
        bank = self.banks[bank_name]
        for offset, name in self.config.type_annotations.get(bank_name, {}).items():
            if addr % len(bank) == offset % len(bank):
                return name

    def disassemble_op(self, addr: int) -> tuple[int, str, str]:
        return disassemble_op(self, self.mpu, self.parser, addr)
