from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Literal

from dtools.tools import chunk_array

if TYPE_CHECKING:
    from dtools.context import AddrT, DisassemblerContext

ByteOrder = Literal["big", "little"]


@dataclass
class TypeSpec:
    name: str
    count: int = 1
    wrap: int | None = None
    sub_type: "TypeSpec | None" = None
    terminator: int | None = None
    byte_order: ByteOrder | None = None

    def is_bare(self):
        return self.count == 1 and self.terminator is None and self.sub_type is None

    def array_wrap(self, n: int):
        if self.is_bare():
            return replace(self, count=n)
        return TypeSpec("array", count=n, sub_type=self)


starts_name = "qwertyuiopasdfghjklzxcvbnmQWERTYUIOPASDFGHJKLZXCVBNM"
decimal_chars = "1234567890"
hex_chars = decimal_chars + "abcdefABCDEF"
continues_name = starts_name + decimal_chars + "_"
default_printable = continues_name + " *,.'?!"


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
        if n and n in c:
            self.next()
            return True
        return False

    def err(self, msg: str):
        first_line = f"could not parse type: {msg}"
        second_line = self.data
        third_line = self.index * " " + "^"

        return Exception(f"{first_line}\n{second_line}\n{third_line}")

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
            elif name == "sub_type":
                data["sub_type"] = self.resolve()
            elif name == "byte_order":
                byte_order = self.str()
                if byte_order not in ["big", "little"]:
                    raise Exception(f"invalid byte order: {byte_order}")
                data[name] = byte_order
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
        spec = TypeSpec(self.str())
        while not self.eof():
            if self.peek() in "},":
                break
            elif self.check(";"):
                break
            elif self.check(":"):
                spec = spec.array_wrap(self.number())
            elif self.check("{"):
                spec = replace(spec, **self.bag())
            elif self.check(">"):
                if not spec.is_bare():
                    raise self.err("must have terminator before count")
                spec = replace(spec, count=0, terminator=self.number())
            else:
                raise self.err(f"unsupported modifier char {self.peek()}")
        return spec


def resolve_type(ty: str):
    return TypeResolver(ty).resolve()


size_ops = {1: ".byte", 2: ".word", 3: ".faraddr", 4: ".long"}


base_prefixes = {2: "%", 10: "", 16: "$"}
base_widths = {2: 8, 10: 0, 16: 2}


MAX_TERMINATOR_SCAN = 0x200


def read_int(
    ctx: "DisassemblerContext[AddrT]",
    addr: "AddrT",
    size: int,
    byte_order: ByteOrder,
    signed: bool = False,
):
    return int.from_bytes(
        ctx.get_bytes(addr, size), byteorder=byte_order, signed=signed
    )


def resolve_count(
    spec: TypeSpec, element_size: int, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
):
    if spec.count:
        return spec.count
    if spec.terminator is None:
        raise TypeError(f"{spec.name} has no terminator or count")
    byte_order = spec.byte_order or ctx.byte_order
    n, at = 0, addr
    while n * element_size < MAX_TERMINATOR_SCAN:
        n += 1
        value = read_int(ctx, at, element_size, byte_order)
        at += element_size
        if value == spec.terminator:
            return n
    raise TypeError(f"{spec.name} at ${addr:04x}: no terminator found?")


def emit_rows(
    spec: TypeSpec,
    addr: "AddrT",
    element_size: int,
    tokens: list[str],
    ctx: "DisassemblerContext[AddrT]",
    op: str | None = None,
    default_wrap: int = 8,
):
    op = op or size_ops[element_size]
    for chunk in chunk_array(tokens, spec.wrap or default_wrap):
        ctx.emit(addr, op, ",".join(chunk))
        addr += len(chunk) * element_size
    return len(tokens) * element_size


class TypeFormatter:
    def process(
        self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ) -> int:
        raise NotImplementedError(f"{self.__class__.__name__}.process")

    def evaluate(
        self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ) -> str:
        raise NotImplementedError(f"{self.__class__.__name__}.evaluate")


class ScalarType(TypeFormatter):
    size: int = 1
    signed: bool = False

    def token(
        self, value: int, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ) -> str:
        raise NotImplementedError(f"{self.__class__.__name__}.token")

    def process(self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        byte_order = spec.byte_order or ctx.byte_order
        n = resolve_count(spec, self.size, addr, ctx)
        tokens = [
            self.token(
                read_int(ctx, addr + i * self.size, self.size, byte_order, self.signed),
                addr + i * self.size,
                ctx,
            )
            for i in range(n)
        ]
        return emit_rows(spec, addr, self.size, tokens, ctx)

    def evaluate(
        self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ):
        byte_order = spec.byte_order or ctx.byte_order
        value = read_int(ctx, addr, self.size, byte_order, self.signed)
        return "#" + self.token(value, addr, ctx)


def int_to_base_string(number: int, base: int):
    if number == 0:
        return "0"

    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    result = ""
    sign = ""

    if number < 0:
        sign = "-"
        number = -number

    while number > 0:
        result = digits[number % base] + result
        number //= base

    return sign + result


@dataclass
class Num(ScalarType):
    size: int = 1
    base: int = 10
    signed: bool = False

    def token(self, value: int, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        width = base_widths[self.base] * self.size
        return base_prefixes[self.base] + int_to_base_string(value, self.base).rjust(
            width, "0"
        )


@dataclass
class Ptr(ScalarType):
    size: int = 2

    def token(self, value: int, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        return ctx.auto_label_for(ctx.resolve_raw_pointer(value))


class LHTable(TypeFormatter):
    def process(self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        if not spec.count:
            raise Exception("lhtable without count")

        lo_end = addr + spec.count
        lo_bytes = ctx.get_bytes(addr, spec.count)
        hi_bytes = ctx.get_bytes(lo_end, spec.count)
        addresses = [(hi_bytes[i] << 8) | lo_bytes[i] for i in range(spec.count)]
        addr_names = [ctx.auto_label_for(ctx.resolve_raw_pointer(a)) for a in addresses]

        size = emit_rows(spec, addr, 1, addr_names, ctx, ".lobytes")
        size += emit_rows(spec, lo_end, 1, addr_names, ctx, ".hibytes")

        if spec.sub_type is not None:
            for at in addresses:
                bank = ctx.get_mapped_bank(ctx.resolve_raw_pointer(at))
                if bank is not None:
                    ctx.config.type_annotations.setdefault(bank, {}).setdefault(
                        at, spec.sub_type
                    )

        return size


@dataclass
class EnumLike(ScalarType):
    name: str = ""
    values: dict[int, str] = field(default_factory=dict[int, str])
    size: int = 1


class WrapEnum(EnumLike):
    def token(
        self, value: int, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ) -> str:
        member = self.values.get(value)
        return f"{self.name}::{member}" if member else f"${value:x}"


class WrapFlags(EnumLike):
    def token(
        self, value: int, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ) -> str:
        parts: list[str] = []
        remaining = value
        for flag, member in self.values.items():
            if remaining & flag == flag:
                remaining &= ~flag
                parts.append(f"{self.name}::{member}")
        if remaining:
            parts.append(f"${remaining:02x}")
        if not parts:
            parts.append("0")
        return "|".join(parts)


class Str(TypeFormatter):
    def process(self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        n = resolve_count(spec, 1, addr, ctx)
        return self.emit_string(spec, addr, ctx, ctx.get_bytes(addr, n))

    def emit_string(
        self,
        spec: TypeSpec,
        addr: "AddrT",
        ctx: "DisassemblerContext[AddrT]",
        raw: list[int],
    ):
        for chunk in chunk_array(raw, spec.wrap or 48):
            ctx.emit(addr, ".byte", self.as_str(chunk, ctx))
            addr += len(chunk)
        return len(raw)

    def as_str(self, raw: list[int], ctx: "DisassemblerContext[AddrT]"):
        quoted = ""
        parts: list[str] = []
        printable = ctx.config.meta.printable or default_printable
        for b in raw:
            c = chr(b)
            if c in printable:
                quoted += c
            else:
                if quoted:
                    parts.append(f'"{quoted}"')
                    quoted = ""
                parts.append("$" + ctx.fmt_byte(b))

        if quoted:
            parts.append(f'"{quoted}"')
        return ",".join(parts)


class Array(TypeFormatter):
    def process(self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        if spec.sub_type is None:
            raise Exception("Array with no sub_type")
        size = 0
        sub_fmt = ctx.resolve_type(spec.sub_type)
        # TODO element_size here?
        for _ in range(resolve_count(spec, 1, addr, ctx)):
            instance = sub_fmt.process(spec.sub_type, addr + size, ctx)
            size += instance
        return size


class Padding(TypeFormatter):
    def process(self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        n = resolve_count(spec, 1, addr, ctx)
        raw = ctx.get_bytes(addr, n)
        if len(set(raw)) > 1:
            raise Exception(
                f"invalid padding: ${addr:04x}-${addr + (n - 1):04x} is not uniform"
            )
        ctx.emit(addr, ".res", f"{n}, ${raw[0]:02x}")
        return n


class PascalString(Str):
    def __init__(self, length_size: int):
        self.length_size = length_size

    def process(self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"):
        # TODO maybe if length_size = 1 -> .byte LEN, "..." ?
        length = read_int(ctx, addr, self.length_size, ctx.byte_order)
        ctx.emit(addr, size_ops[self.length_size], str(length), "string length")
        addr += self.length_size
        self.emit_string(spec, addr, ctx, ctx.get_bytes(addr, length))
        addr += length
        if spec.terminator is not None:
            if spec.terminator < length:
                raise ValueError(
                    f"PascalString at {addr} was {length} bytes, over the limit of {spec.terminator}"
                )
            if spec.terminator > length:
                pad_spec = TypeSpec("pad", count=spec.terminator - length)
                length += Padding().process(pad_spec, addr, ctx)
        length = spec.terminator or length  # for reserving space
        return length + self.length_size


@dataclass
class StructField:
    name: str
    type: str


@dataclass
class ResolvedField:
    name: str
    type: str
    spec: TypeSpec
    fmt: TypeFormatter


@dataclass
class Struct:
    name: str
    fields: list[StructField]

    @staticmethod
    def from_yaml(s_name: str, data: list[dict[str, Any]]):
        fields = list[StructField]()
        for f in data:
            if "name" not in f:
                raise KeyError("field does not have name")
            if "type" not in f:
                raise KeyError("field does not have type")
            fields.append(StructField(f["name"], f["type"]))
        return Struct(s_name, fields)


class WrapStruct(TypeFormatter):
    def __init__(self, struct: Struct) -> None:
        self.struct = struct
        self.resolved = list[ResolvedField]()

    def resolve_fields(self, ctx: "DisassemblerContext[AddrT]"):
        if not self.resolved:
            for f in self.struct.fields:
                spec = TypeResolver(f.type).resolve()
                fmt = ctx.resolve_type(spec)
                self.resolved.append(ResolvedField(f.name, f.type, spec, fmt))
        return self.resolved

    def process(
        self, spec: TypeSpec, addr: "AddrT", ctx: "DisassemblerContext[AddrT]"
    ) -> int:
        if spec.terminator is not None:
            raise ValueError("struct array has terminator")
        total = 0
        for _ in range(spec.count):
            # ctx.emit(addr, "", "", spec.name)
            for f in self.resolve_fields(ctx):
                # print(addr, f"{spec.name}[{i}].{f.name}: {f.fmt}")
                size = f.fmt.process(f.spec, addr, ctx)
                total += size
                addr += size
        return total
