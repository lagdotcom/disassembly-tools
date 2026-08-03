from pathlib import Path

from dtools.config import load_yaml_config
from dtools.nes.harness import NESRom

roms_folder = Path("C:\\") / "Other" / "ROMs"
nes_folder = roms_folder / "Nintendo" / "NES"
pool_of_radiance = (
    nes_folder / "Advanced Dungeons & Dragons - Pool of Radiance (USA).nes"
)


def main(rom_path: Path, config_path: Path):
    ram_labels, rom_labels, types, annotations = load_yaml_config(config_path)
    rom = NESRom(rom_path, ram_labels, rom_labels, types, annotations)
    rom.disassemble_bank({0: 0x8000, 31: 0xC000}, 0x8000, 0xA000)


if __name__ == "__main__":
    main(pool_of_radiance, Path("adndpor.yaml"))
