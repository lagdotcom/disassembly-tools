from dataclasses import dataclass
from math import ceil, log10
from pathlib import Path
from typing import Any, Literal, cast

import yaml

from dtools.labels import Labels
from dtools.types import (
    TypeFormatter,
    TypeSpec,
    WrapEnum,
    WrapFlags,
    resolve_type,
)

supported_platforms = ["NES"]


def get_enum_values(values: dict[Any, str]) -> dict[int, str]:
    return {k: v for k, v in values.items() if type(k) is int}


@dataclass
class BankConfig:
    name: str
    count: int
    size: int

    def get_name(self, idx: int):
        digits = ceil(log10(self.count))
        return self.name + str(idx).rjust(digits, "0")


@dataclass
class Meta:
    platform: Literal["NES"]
    base_dir: Path
    base_rom: Path
    printable: str | None = None
    banks: list[BankConfig] | None = None


def load_meta_config(base_dir: Path, meta: dict[str, Any]):
    platform = None
    base_rom = None
    printable = None
    banks: list[BankConfig] | None = None

    if "platform" not in meta:
        raise Exception("meta.platform missing")
    platform = meta["platform"]
    if platform not in supported_platforms:
        raise Exception(f"unsupported platform: {platform}")

    if "base_rom" not in meta:
        raise Exception("meta.base_rom missing")
    base_rom = base_dir / meta["base_rom"]

    if "printable" in meta:
        printable = meta["printable"]

    if "banks" in meta:
        banks = [
            BankConfig(name, values.get("count"), values.get("size"))
            for name, values in meta.get("banks", {}).items()
        ]

    return Meta(platform, base_dir, base_rom, printable, banks)


@dataclass
class Config:
    meta: Meta
    ram_labels: Labels
    rom_labels: dict[str, Labels]
    types: dict[str, TypeFormatter]
    type_annotations: dict[str, dict[int, TypeSpec]]


def load_yaml_config(path: Path):
    config = cast(dict[str, Any], yaml.safe_load(path.open()))
    if type(config) is not dict:
        raise Exception("yaml not a dictionary???")
    type_name = config.get("$TYPE", "MISSING")
    if type_name != "disassembly_tools/1.0":
        raise Exception(f"$TYPE is {type_name}")

    base_dir = path.parent
    meta = load_meta_config(base_dir, config.get("meta", {}))

    labels = cast(dict[str, dict[int, str]], config.get("labels", {}))
    ram_labels: dict[int, str] = {}
    rom_labels: dict[str, dict[int, str]] = {}
    for name, values in labels.items():
        if name.upper() == "RAM":
            ram_labels = values
        else:
            rom_labels[name] = values

    types: dict[str, TypeFormatter] = {}
    for name, values in config.get("enums", {}).items():
        size = cast(int, values.get("$SIZE", 1))
        types[name] = WrapEnum(name, get_enum_values(values), size)
    for name, values in config.get("flags", {}).items():
        size = cast(int, values.get("$SIZE", 1))
        types[name] = WrapFlags(name, get_enum_values(values), size)

    annotations: dict[str, dict[int, TypeSpec]] = {}
    for name, values in cast(
        dict[str, dict[int, str]], config.get("annotations", {})
    ).items():
        # TODO
        if name.upper() != "RAM":
            annotations[name] = {
                addr: resolve_type(value) for addr, value in values.items()
            }

    print(f"Read: {path}")

    return Config(meta, ram_labels, rom_labels, types, annotations)
