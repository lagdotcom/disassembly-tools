from dtools.types import Array, LHTable, Num, Padding, Ptr, Str, TypeFormatter

builtin_types: dict[str, TypeFormatter] = {
    "h8": Num(1, 16),
    "h16": Num(2, 16),
    "u8": Num(1, 10),
    "u16": Num(2, 10),
    "u24": Num(3, 10),
    "s8": Num(1, 10, True),
    "s16": Num(2, 10, True),
    "s24": Num(3, 10, True),
    "ptr": Ptr(),
    "lhtable": LHTable(),
    "str": Str(),
    "array": Array(),
    "pad": Padding(),
}
