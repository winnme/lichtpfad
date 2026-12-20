"""Lichtpfad build targets and checks shared by packaging, upload and size reports."""

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]


class Board(NamedTuple):
    name: str
    target: str
    chip_id: int
    folder: str
    flash_mb: int

    @property
    def slot(self):
        return (self.flash_mb * 1024 * 1024 - 0x80000) // 2

    @property
    def nvs_offset(self):
        return 0x10000 + 2 * self.slot

    @property
    def prefix(self):
        return f"lichtpfad-esp32-{self.name}-gateway-v"

    @property
    def build(self):
        return ROOT / "esphome/.esphome/build" / self.folder / "build"

    def check_image(self):
        return self.validate_image((self.build / "firmware.ota.bin").read_bytes())

    def validate_image(self, image):
        if (
            len(image) < 36
            or image[0] != 0xE9
            or int.from_bytes(image[12:14], "little") != self.chip_id
            or image[32:36] != bytes.fromhex("3254cdab")
            or self.prefix.encode() not in image
        ):
            raise ValueError(
                f"{self.name}: wrong OTA chip, descriptor or release channel"
            )
        if len(image) * 100 > self.slot * 95:
            raise ValueError(f"{self.name}: OTA image exceeds 95% of the slot")
        return image

    def check_build(self):
        image = self.check_image()
        factory = (self.build / "firmware.factory.bin").read_bytes()
        if factory[0x10000 : 0x10000 + len(image)] != image:
            raise ValueError(f"{self.name}: factory and OTA images differ")
        # ESP-IDF partition records start with magic, type, subtype, offset and size.
        expected = (
            (1, 0, 0x9000, 0x2000),
            (1, 1, 0xB000, 0x1000),
            (0, 16, 0x10000, self.slot),
            (0, 17, 0x10000 + self.slot, self.slot),
            (1, 2, self.nvs_offset, 0x70000),
        )
        for index, fields in enumerate(expected):
            record = struct.unpack_from("<HBBII", factory, 0x8000 + 32 * index)
            if record != (0x50AA, *fields):
                raise ValueError(f"{self.name}: unexpected partition layout")
        project = json.loads((self.build / "project_description.json").read_text())
        if project["target"] != self.target:
            raise ValueError(f"{self.name}: IDF target mismatch")
        options = json.loads((self.build / "config/sdkconfig.json").read_text())
        if options["ESPTOOLPY_FLASHSIZE"] != f"{self.flash_mb}MB":
            raise ValueError(f"{self.name}: wrong flash size")
        for key in (
            "BLE_MESH",
            "BLE_MESH_PROVISIONER",
            "BT_BLUEDROID_ENABLED",
            "BLE_MESH_PB_ADV",
            "ESP_WIFI_ENABLED",
        ):
            if not options.get(key):
                raise ValueError(f"{self.name}: missing CONFIG_{key}")
        return len(image)

    def check_device(self, status):
        # Older Lichtpfad builds already advertise the channel but lack the ID.
        legacy = self.name in ("c3", "wroom-32")
        if (
            not isinstance(status, dict)
            or status.get("release_asset_prefix") != self.prefix
            or status.get("firmware_chip_id", self.chip_id if legacy else None)
            != self.chip_id
            or status.get("ota_slot_size", self.slot if legacy else None) != self.slot
        ):
            raise ValueError(
                f"{self.name}: gateway reports a different or unknown target"
            )


def read_boards():
    boards = []
    for line in Path(__file__).with_name("boards.txt").read_text().splitlines():
        name, target, chip, folder, flash = line.split()
        boards.append(Board(name, target, int(chip), folder, int(flash)))
    if not boards or any(
        len(set(column)) != len(boards) for column in list(zip(*boards))[:4]
    ):
        raise ValueError("Empty or ambiguous ESP32 target list")
    return {board.name: board for board in boards}


BOARDS = read_boards()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", choices=BOARDS)
    parser.add_argument(
        "--device", action="store_true", help="Check gateway status from stdin"
    )
    args = parser.parse_args()
    selected = BOARDS[args.board]
    try:
        if args.device:
            selected.check_device(json.load(sys.stdin))
        else:
            selected.check_build()
    except (OSError, ValueError, KeyError) as error:
        parser.exit(1, f"Firmware check failed: {error}\n")
