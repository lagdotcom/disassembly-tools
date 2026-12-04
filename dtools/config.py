from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal, cast

import yaml

from dtools.labels import Labels
from dtools.types import (
    Struct,
    TypeFormatter,
    TypeSpec,
    WrapEnum,
    WrapFlags,
    WrapStruct,
    resolve_type,
)

supported_platforms = {"DOS", "NES"}


def get_enum_values(values: dict[Any, str]) -> dict[int, str]:
    return {k: v for k, v in values.items() if type(k) is int}


@dataclass
class BankConfig:
    name: str
    count: int
    size: int
    ram: bool
    default_mount: int | None = None
    mounts: dict[str, int] | None = None

    @staticmethod
    def read_from_yaml(name: str, values: dict[str, Any]):
        count = values.get("count")
        if count is None:
            raise TypeError(f"{name}.count is None")
        size = values.get("size")
        if size is None:
            raise TypeError(f"{name}.size is None")
        ram = values.get("ram", False)
        default_mount = values.get("default_mount")
        mounts = values.get("mounts")
        return BankConfig(
            name, count, size, ram, default_mount=default_mount, mounts=mounts
        )

    def get_name(self, idx: int):
        if self.count == 1:
            return self.name

        digits = len(str(self.count - 1))
        return self.name + str(idx).rjust(digits, "0")

    def get_base(self, name: str):
        if self.mounts:
            return self.mounts.get(name, self.default_mount)
        return self.default_mount


@dataclass
class Meta:
    platform: Literal["DOS", "NES"]
    base_dir: Path
    base_img: Path
    load_segment: int | None = None
    printable: str | None = None
    banks: dict[str, BankConfig] | None = None


def load_meta_config(base_dir: Path, meta: dict[str, Any]):
    platform = None
    base_img = None
    printable = None
    banks: dict[str, BankConfig] | None = None

    if "platform" not in meta:
        raise Exception("meta.platform missing")
    platform = meta["platform"]
    if platform not in supported_platforms:
        raise Exception(f"unsupported platform: {platform}")

    if "base_img" not in meta:
        raise Exception("meta.base_img missing")
    base_img = base_dir / meta["base_img"]

    load_segment = None
    if "load_segment" in meta:
        load_segment = int(meta["load_segment"])

    if "printable" in meta:
        printable = meta["printable"]

    if "banks" in meta:
        banks = {
            name: BankConfig.read_from_yaml(name, values)
            for name, values in meta.get("banks", {}).items()
        }

    return Meta(platform, base_dir, base_img, load_segment, printable, banks)


@dataclass
class Config:
    meta: Meta
    labels: dict[str, Labels]
    structs: dict[str, Struct]
    types: dict[str, TypeFormatter]
    type_annotations: dict[str, dict[int, TypeSpec]]


def resolve_dos_addr_key(key: int | str):
    if isinstance(key, str):
        seg, off = [int(n, 16) for n in key.split(":")]
        return seg * 16 + off
    else:
        return key


addr_key_resolvers: dict[str, Callable[[int | str], int]] = {
    "DOS": resolve_dos_addr_key,
    "NES": int,
}


def load_yaml_config(path: Path):
    config = cast(dict[str, Any], yaml.safe_load(path.open()))
    if type(config) is not dict:
        raise Exception("yaml not a dictionary???")
    type_name = config.get("$TYPE", "MISSING")
    if type_name != "disassembly_tools/1.0":
        raise Exception(f"$TYPE is {type_name}")

    base_dir = path.parent
    meta = load_meta_config(base_dir, config.get("meta", {}))
    resolve_addr_key = addr_key_resolvers[meta.platform]

    labels = dict[str, dict[int, str]]()
    for scope, contents in cast(
        dict[str, dict[int | str, str]], config.get("labels", {})
    ).items():
        labels[scope] = {}
        for key, value in contents.items():
            labels[scope][resolve_addr_key(key)] = value

    types: dict[str, TypeFormatter] = {}

    structs: dict[str, Struct] = {}
    for name, fields in config.get("structs", {}).items():
        s = Struct.from_yaml(name, fields)
        structs[name] = s
        types[name] = WrapStruct(s)

    for name, values in config.get("enums", {}).items():
        size = cast(int, values.get("$SIZE", 1))
        types[name] = WrapEnum(name, get_enum_values(values), size)
    for name, values in config.get("flags", {}).items():
        size = cast(int, values.get("$SIZE", 1))
        types[name] = WrapFlags(name, get_enum_values(values), size)

    annotations: dict[str, dict[int, TypeSpec]] = {}
    for name, values in cast(
        dict[str, dict[int | str, str]], config.get("annotations", {})
    ).items():
        annotations[name] = {
            resolve_addr_key(addr): resolve_type(value)
            for addr, value in values.items()
        }

    print(f"Read: {path}")

    return Config(meta, labels, structs, types, annotations)
