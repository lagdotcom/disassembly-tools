from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING, Any, Literal

from dtools.tools import chunk_array

if TYPE_CHECKING:
    from dtools.context import DisassemblerContext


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


size_ops = {1: ".byte", 2: ".word", 3: ".faraddr"}


base_prefixes = {2: "%", 10: "", 16: "$"}
base_widths = {2: 8, 10: 0, 16: 2}


MAX_TERMINATOR_SCAN = 0x200


def read_int(
    ctx: "DisassemblerContext",
    addr: int,
    size: int,
    byte_order: ByteOrder,
    signed: bool = False,
):
    return int.from_bytes(
        ctx.get_bytes(addr, size), byteorder=byte_order, signed=signed
    )


def resolve_count(
    spec: TypeSpec, element_size: int, addr: int, ctx: "DisassemblerContext"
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
    addr: int,
    element_size: int,
    tokens: list[str],
    ctx: "DisassemblerContext",
    op: str | None = None,
    default_wrap: int = 8,
):
    op = op or size_ops[element_size]
    for chunk in chunk_array(tokens, spec.wrap or default_wrap):
        ctx.emit(addr, op, ",".join(chunk))
        addr += len(chunk) * element_size
    return len(tokens) * element_size


class TypeFormatter:
    def process(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext") -> int:
        raise NotImplementedError

    def evaluate(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext") -> str:
        raise NotImplementedError


class ScalarType(TypeFormatter):
    size: int = 1
    signed: bool = False

    def token(self, value: int, addr: int, ctx: "DisassemblerContext") -> str:
        raise NotImplementedError

    def process(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext"):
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

    def evaluate(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext"):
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

    def token(self, value: int, addr: int, ctx: "DisassemblerContext"):
        width = base_widths[self.base] * self.size
        return base_prefixes[self.base] + int_to_base_string(value, self.base).rjust(
            width, "0"
        )


@dataclass
class Ptr(ScalarType):
    size: int = 2

    def token(self, value: int, addr: int, ctx: "DisassemblerContext"):
        return ctx.auto_label_for(value)


class LHTable(TypeFormatter):
    def process(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        if not spec.count:
            raise Exception("lhtable without count")

        lo_end = addr + spec.count
        lo_bytes = ctx.get_bytes(addr, spec.count)
        hi_bytes = ctx.get_bytes(lo_end, spec.count)
        addresses = [(hi_bytes[i] << 8) | lo_bytes[i] for i in range(spec.count)]
        addr_names = [ctx.auto_label_for(a) for a in addresses]

        size = emit_rows(spec, addr, 1, addr_names, ctx, ".lobytes")
        size += emit_rows(spec, lo_end, 1, addr_names, ctx, ".hibytes")

        if spec.sub_type is not None:
            for at in addresses:
                bank = ctx.get_mapped_bank(at)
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
    def token(self, value: int, addr: int, ctx: "DisassemblerContext") -> str:
        member = self.values.get(value)
        return f"{self.name}::{member}" if member else f"${value:x}"


class WrapFlags(EnumLike):
    def token(self, value: int, addr: int, ctx: "DisassemblerContext") -> str:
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
    def process(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        n = resolve_count(spec, 1, addr, ctx)
        raw = ctx.get_bytes(addr, n)
        at = addr
        for chunk in chunk_array(raw, spec.wrap or 48):
            ctx.emit(at, ".byte", self.as_str(chunk, ctx))
            at += len(chunk)
        return n

    def as_str(self, raw: list[int], ctx: "DisassemblerContext"):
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
    def process(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext"):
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
    def process(self, spec: TypeSpec, addr: int, ctx: "DisassemblerContext"):
        n = resolve_count(spec, 1, addr, ctx)
        raw = ctx.get_bytes(addr, n)
        if len(set(raw)) > 1:
            raise Exception(
                f"invalid padding: ${addr:04x}-${addr + n - 1:04x} is not uniform"
            )
        ctx.emit(addr, ".res", f"{n}, ${raw[0]:02x}")
        return n
