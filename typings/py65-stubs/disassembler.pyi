from typing import overload

from py65.devices.mpu6502 import MPU

class AddressParser:
    labels: dict[str, int]

    def __init__(
        self, maxwidth: int = 16, radix: int = 16, labels: dict[str, int] = {}
    ) -> None: ...
    @overload
    def label_for(self, address: int) -> str | None: ...
    @overload
    def label_for(self, address: int, default: str) -> str: ...

class Disassembler:
    def __init__(
        self, mpu: MPU, address_parser: AddressParser | None = ...
    ) -> None: ...
    def instruction_at(self, pc: int) -> tuple[int, str]: ...
