from pathlib import Path
from typing import cast

from dtools.config import BankConfig, Config, load_yaml_config
from dtools.nes.harness import NESRom


def disassemble(config: Config):
    rom = NESRom(config)
    prg = cast(BankConfig, config.meta.banks[0])  # TODO hax
    out_dir = config.meta.base_dir / "disassembly"
    default_mapping = {"PRG62": 0xC000, "PRG63": 0xE000}

    def write_disassembly(name: str, base: int):
        mapping = default_mapping.copy()
        mapping[name] = base
        out_fn = out_dir / f"{name}.s"
        rom.disassemble_bank(mapping, base, base + 0x2000, out_fn.open("w"))
        print(f"Wrote: {out_fn}")

    for idx in range(62):
        name = prg.get_name(idx)
        base = 0x8000
        write_disassembly(name, base)

    write_disassembly("PRG62", 0xC000)
    write_disassembly("PRG63", 0xE000)


if __name__ == "__main__":
    config = load_yaml_config(Path("adndpor") / "project.yaml")
    disassemble(config)
