from pathlib import Path
from typing import cast

from dtools.config import BankConfig, Config, load_yaml_config
from dtools.dos.harness import DOSExe
from dtools.nes.harness import NESRom


def disassemble_nes(config: Config):
    rom = NESRom(config)
    prg = cast(dict[str, BankConfig], config.meta.banks).get("PRG")
    if not prg:
        raise Exception("PRG banks missing")

    out_dir = config.meta.base_dir / "disassembly"
    default_mapping = {"RAM": 0x0000, "PRG62": 0xC000, "PRG63": 0xE000}

    def write_disassembly(name: str, base: int):
        mapping = default_mapping.copy()
        mapping[name] = base
        out_fn = out_dir / f"{name}.s"
        rom.disassemble_bank(mapping, base, base + 0x2000, out_fn.open("w"))
        print(f"Wrote: {out_fn}")

    for idx in range(62):
        name = prg.get_name(idx)
        base = prg.get_base(name)
        if base is None:
            raise Exception(f"{name} has no base address")
        write_disassembly(name, base)

    write_disassembly("PRG62", 0xC000)
    write_disassembly("PRG63", 0xE000)


def disassemble_dos(config: Config):
    exe = DOSExe(config)

    out_dir = config.meta.base_dir / "disassembly"
    start = exe.base.offset_by(exe.header.initial_ip)

    out_file = open(out_dir / "temp.s", "w")

    for n, s in enumerate(exe.sections):
        out_file.write(f"; SECTION {n} START\n")
        if start in s:
            exe.disassemble_section({}, s, start, out_file)
        else:
            exe.disassemble_section({}, s, s.start, out_file)
        out_file.write("\n\n")


if __name__ == "__main__":
    if False:
        config = load_yaml_config(Path("adndpor_nes") / "project.yaml")
        disassemble_nes(config)
    else:
        config = load_yaml_config(Path("adndpor_dos") / "project.yaml")
        disassemble_dos(config)
