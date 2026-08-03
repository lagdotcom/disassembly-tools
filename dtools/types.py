from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

from dtools.tools import chunk_array

if TYPE_CHECKING:
    from dtools.context import DisassemblerContext


@dataclass
class TypeSpec:
    name: str
    count: int = 1
    wrap: int = 8
    sub_type: "TypeSpec | None" = None
    terminator: int | None = None
    endian: Literal["big", "little"] = "big"


starts_name = "qwertyuiopasdfghjklzxcvbnmQWERTYUIOPASDFGHJKLZXCVBNM"
decimal_chars = "1234567890"
hex_chars = decimal_chars + "abcdefABCDEF"
continues_name = starts_name + decimal_chars
printable_chars = continues_name + " *,.'?!"


class TypeResolver:
    def __init__(self, s: str):
        self.data = s
        self.index = 0

    def eof(self):
        return self.index >= len(self.data)

    def next(self):
        if self.eof():
            raise self.err("expected char")
        c = self.data[self.index]
        self.index += 1
        return c

    def peek(self):
        if self.eof():
            return ""
        return self.data[self.index]

    def check(self, c: str):
        n = self.peek()
        if n in c:
            self.next()
            return True
        return False

    def err(self, msg: str):
        return Exception(f"could not parse type {self.data} @{self.index}: {msg}")

    def str(self):
        s = self.next()
        if s not in starts_name:
            raise self.err("expected name")
        while not self.eof() and self.peek() in continues_name:
            s += self.next()
        return s

    def number(self):
        allowed = decimal_chars
        base = 10
        if self.check("$"):
            allowed = hex_chars
            base = 16

        s = ""
        while not self.eof():
            c = self.peek()
            if c in allowed:
                s += self.next()
            else:
                break
        if len(s) == 0:
            raise self.err("expected decimal, $hex")
        return int(s, base)

    def bag(self):
        data: dict[str, Any] = {}
        first = True

        while not self.eof():
            if self.check("}"):
                break
            if first:
                first = False
            elif not self.check(","):
                raise self.err("expected ,")
            name = self.str()
            if self.next() != "=":
                raise self.err("expected =")
            if name == "count" or name == "terminator" or name == "wrap":
                data[name] = self.number()
            elif name == "type":
                data["sub_type"] = self.resolve()
            elif name == "endian":
                data[name] = self.str()
            else:
                raise self.err(f"unknown bag field {name}")

        return data

    def resolve_verbose(self):
        i = self.index
        a = self.resolve()
        j = self.index
        print(f'resolve("{self.data[i:j]}") = {a}')
        return a

    def resolve(self):
        name = self.str()
        if self.eof() or self.check("};"):
            return TypeSpec(name)
        elif self.check(":"):
            count = self.number()
            return TypeSpec(name, count)
        elif self.check("{"):
            bag = self.bag()
            return TypeSpec(
                name,
                count=bag.get("count", 1),
                wrap=bag.get("wrap", 8),
                sub_type=bag.get("sub_type", None),
                terminator=bag.get("terminator", None),
                endian=bag.get("endian", "big"),
            )
        elif self.check(">"):
            terminator = self.number()
            return TypeSpec(name, count=0, terminator=terminator)
        elif self.check("["):
            size_x = self.number()
            if not self.check(","):
                raise self.err("expected ,")
            size_y = self.number()
            if not self.check("]"):
                raise self.err("expected ]")
            return TypeSpec(
                "array", count=size_y, sub_type=TypeSpec(name, count=size_x)
            )
        else:
            raise self.err(f"unsupported modifier char {self.peek()}")


def resolve_type(ty: str):
    return TypeResolver(ty).resolve()


class TypeFormatter:
    def process(
        self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"
    ) -> int: ...
    def evaluate(
        self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"
    ) -> str: ...


size_ops = {1: ".byte", 2: ".word", 3: ".faraddr"}


def int_to_base_string(number: int, base: int):
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = ""
    sign = ""

    if number == 0:
        return "0"

    if number < 0:
        sign = "-"
        number = -number

    while number > 0:
        remainder = number % base
        result = digits[remainder] + result
        number //= base

    return sign + result


base_prefixes = {2: "%", 10: "", 16: "$"}
base_widths = {2: 8, 10: 0, 16: 2}


@dataclass
class Num(TypeFormatter):
    size: int
    base: int
    signed: bool = False

    def process(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        def cnv(value: list[int]):
            return int.from_bytes(
                value, byteorder=annotation.endian, signed=self.signed
            )

        count = annotation.count
        if count == 0:
            if annotation.terminator is None:
                raise Exception("num: count=0 and no terminator")
            at = addr
            while True:
                count += 1
                mem = ctx.mpu.memory[at : at + self.size]
                at += self.size
                if cnv(mem) == annotation.terminator:
                    break

        size = self.size * count
        full_width = base_widths[self.base] * self.size
        mem_blocks = chunk_array(ctx.mpu.memory[addr : addr + size], self.size)

        # print(
        #     f"addr={addr:04x}, count={count}, size={self.size}, wrap={annotation.wrap}"
        # )
        # print(mem_blocks)
        # print(chunk_array(mem_blocks, annotation.wrap))

        for chunk in chunk_array(mem_blocks, annotation.wrap):
            values = ",".join(
                [
                    f"{base_prefixes[self.base]}{
                        int_to_base_string(
                            cnv(chunk[i]),
                            self.base,
                        ).rjust(full_width, '0')
                    }"
                    for i in range(0, len(chunk))
                ]
            )
            ctx.emit(addr, size_ops[self.size], values)
            addr += annotation.wrap * 1

        return size


class LHTable(TypeFormatter):
    def process(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        lo_end = addr + annotation.count
        hi_end = lo_end + annotation.count
        lo_bytes = ctx.mpu.memory[addr:lo_end]
        hi_bytes = ctx.mpu.memory[lo_end:hi_end]
        addresses = [(hi_bytes[i] << 8) | lo_bytes[i] for i in range(annotation.count)]
        addr_names = [ctx.auto_label_for(a) for a in addresses]

        a = addr
        for chunk in chunk_array(addr_names, annotation.wrap):
            ctx.emit(a, ".lobytes", ",".join(chunk))
            a += annotation.wrap
        for chunk in chunk_array(addr_names, annotation.wrap):
            ctx.emit(a, ".hibytes", ",".join(chunk))
            a += annotation.wrap

        bank = ctx.get_mapped_bank(addr)
        if bank is not None and annotation.sub_type is not None:
            for addr in addresses:
                if ctx.get_type_annotation(addr) is None:
                    ctx.type_annotations[bank][addr] = annotation.sub_type

        return annotation.count * 2


@dataclass
class EnumLike(TypeFormatter):
    name: str
    values: dict[int, str]
    size: int

    def eval(self, value: int) -> str: ...

    def process(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        def cnv(value: list[int]):
            return int.from_bytes(value, byteorder=annotation.endian)

        count = annotation.count
        if count == 0:
            if annotation.terminator is None:
                raise Exception("enum: count=0 and no terminator")
            at = addr
            while True:
                count += 1
                mem = ctx.mpu.memory[at : at + self.size]
                at += self.size
                if cnv(mem) == annotation.terminator:
                    break

        size = self.size * count
        values = [
            cnv(ctx.mpu.memory[addr + i * self.size : addr + i * self.size + self.size])
            for i in range(count)
        ]
        value_names = ",".join(self.eval(v) for v in values)

        ctx.emit(addr, size_ops[self.size], value_names)
        return size

    def evaluate(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        value = ctx.mpu.memory[addr : addr + self.size]
        return self.eval(int.from_bytes(value))


class WrapEnum(EnumLike):
    def eval(self, value: int):
        name = self.values.get(value)
        if name is None:
            name = f"${value:x}"
        else:
            name = f"{self.name}::{name}"
        return f"#{name}"


class WrapFlags(EnumLike):
    def eval(self, value: int):
        parts: list[str] = []
        remaining = value

        for flag, name in self.values.items():
            if remaining & flag:
                remaining -= flag
                parts.append(f"#{self.name}::{name}")

        if remaining:
            parts.append(f"#${remaining:x}")

        return "|".join(parts)


class Str(TypeFormatter):
    def process(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        count = annotation.count
        if annotation.count == 0:
            if annotation.terminator is None:
                raise Exception("str: count=0 and no terminator")
            while ctx.mpu.ByteAt(addr + count) != annotation.terminator:
                count += 1
            count += 1
        raw = ctx.mpu.memory[addr : addr + count]
        ctx.emit(addr, ".byte", self.as_str(raw, "$" + ctx.mpu.BYTE_FORMAT))
        return len(raw)

    def as_str(self, raw: list[int], byte_format: str):
        quoted = ""
        parts: list[str] = []
        for b in raw:
            c = chr(b)
            if c in printable_chars:
                quoted += c
            else:
                if quoted:
                    parts.append(f'"{quoted}"')
                    quoted = ""
                parts.append(byte_format % b)

        if quoted:
            parts.append(f'"{quoted}"')
        return ",".join(parts)


class Array(TypeFormatter):
    def process(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        if annotation.sub_type is None:
            raise Exception("Array with no sub_type")

        size = 0
        sub_fmt = ctx.resolve_type(annotation.sub_type)

        for _ in range(annotation.count):
            instance = sub_fmt.process(annotation.sub_type, addr, ctx)
            size += instance
            addr += instance

        return size


class Padding(TypeFormatter):
    def process(self, annotation: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        check = [ctx.mpu.memory[addr]] * annotation.count
        against = ctx.mpu.memory[addr : addr + annotation.count]
        if check != against:
            raise Exception(
                f"invalid padding: ${addr:04x}-${addr + annotation.count:04x} do not match"
            )

        ctx.emit(addr, ".res", f"{annotation.count}, ${check[0]:02x}")

        return annotation.count
