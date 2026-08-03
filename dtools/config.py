from pathlib import Path
from typing import Any, cast

import yaml

from dtools.types import (
    TypeFormatter,
    TypeSpec,
    WrapEnum,
    WrapFlags,
    resolve_type,
)


def parse_bank_name(name: str):
    idx = 0
    for ch in name:
        if ch in "1234567890":
            idx *= 10
            idx += int(ch)
    return idx


def get_enum_values(values: dict[Any, str]) -> dict[int, str]:
    return {k: v for k, v in values.items() if type(k) is int}


def load_yaml_config(path: Path):
    config = cast(dict[str, Any], yaml.safe_load(path.open()))
    if type(config) is not dict:
        raise Exception("yaml not a dictionary???")
    type_name = config.get("$TYPE", "MISSING")
    if type_name != "disassembly_tools/1.0":
        raise Exception(f"$TYPE is {type_name}")

    labels = cast(dict[str, dict[int, str]], config.get("labels", {}))
    ram_labels: dict[int, str] = {}
    rom_labels: dict[int, dict[int, str]] = {}
    for name, values in labels.items():
        if name.upper() == "RAM":
            ram_labels = values
        else:
            idx = parse_bank_name(name)
            rom_labels[idx] = values

    types: dict[str, TypeFormatter] = {}
    for name, values in config.get("enums", {}).items():
        size = cast(int, values.get("$SIZE", 1))
        types[name] = WrapEnum(name, get_enum_values(values), size)
    for name, values in config.get("flags", {}).items():
        size = cast(int, values.get("$SIZE", 1))
        types[name] = WrapFlags(name, get_enum_values(values), size)

    annotations: dict[int, dict[int, TypeSpec]] = {}
    for name, values in cast(
        dict[str, dict[int, str]], config.get("annotations", {})
    ).items():
        # TODO
        if name.upper() != "RAM":
            idx = parse_bank_name(name)
            annotations[idx] = {
                addr: resolve_type(value) for addr, value in values.items()
            }

    return ram_labels, rom_labels, types, annotations
