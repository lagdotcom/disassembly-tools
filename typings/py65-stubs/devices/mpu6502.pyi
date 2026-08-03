class MPU:
    RESET: int
    NMI: int
    IRQ: int
    NEGATIVE: int
    OVERFLOW: int
    UNUSED: int
    BREAK: int
    DECIMAL: int
    INTERRUPT: int
    ZERO: int
    CARRY: int
    BYTE_WIDTH: int
    BYTE_FORMAT: str
    ADDR_WIDTH: int
    ADDR_FORMAT: str

    name: str
    byteMask: int
    addrMask: int
    addrHighMask: int
    spBase: int
    excycles: int
    addcycles: bool
    processorCycles: int
    memory: list[int]
    start_pc: int | None
    disassemble: list[tuple[str, str]]
    pc: int

    def __init__(
        self, memory: list[int] | None = None, pc: int | None = None
    ) -> None: ...
    def ByteAt(self, addr: int) -> int: ...
    def WordAt(self, addr: int) -> int: ...
