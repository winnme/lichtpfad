"""Compare ESPHome's IDF map accounting and actual OTA images with 2.3.0."""

import json
import shlex
import subprocess
import tempfile
from pathlib import Path

from boards import BOARDS

BASELINES = {
    "esp32c3": (157170, 1668288, 90),
    "esp32": (92556, 1545424, 83),
}


def frames(build):
    # Recompile just our handlers with the exact IDF flags. Do not touch build outputs.
    with tempfile.TemporaryDirectory() as temp:
        for entry in json.loads((build / "compile_commands.json").read_text()):
            source = Path(entry["file"])
            if source.name not in {
                "steinel_web.cpp",
                "steinel_config.cpp",
                "steinel_group_entities.cpp",
                "steinel_groups.cpp",
                "steinel_backup.cpp",
                "steinel_commission.cpp",
                "steinel_models.cpp",
            }:
                continue
            args = shlex.split(entry["command"])
            obj = Path(temp) / source.with_suffix(".o").name
            args[args.index("-o") + 1] = str(obj)
            subprocess.run([*args, "-fstack-usage"], cwd=entry["directory"], check=True)
            for line in obj.with_suffix(".su").read_text().splitlines():
                name, size, _kind = line.split("\t")
                if "open_areas(" in name:
                    yield int(size), "open_areas()"
                elif "SteinelMesh::" in name:
                    yield int(size), name.split("SteinelMesh::", 1)[1][:110]


def report():
    failed = False
    for board in BOARDS.values():
        build = board.build
        ota = board.check_build()
        info = json.loads((build / "esp_idf_size.json").read_text())
        if not list(build.glob("*.map")):
            raise ValueError(f"Missing map for {board.target}")
        (region,) = (
            r for r in info["layout"] if r["name"] in ("DRAM", "DIRAM", "HP SRAM")
        )
        ram = region["used"]
        summary = f"{region['name']} {ram}/{region['total']}, OTA {ota}"
        if board.target in BASELINES:
            ram0, ota0, goal = BASELINES[board.target]
            summary = (
                f"RAM {ram0} -> {ram} ({ram - ram0:+}), OTA {ota0} -> {ota} "
                f"({ota - ota0:+}), goal {goal}%"
            )
            failed |= ram >= ram0
        print(
            f"{board.target} {summary}, {ota / board.slot:.2%}, {board.slot - ota} bytes free"
        )
        symbols = subprocess.check_output(
            ["nm", "-CS", "--size-sort", build / "firmware.elf"], text=True
        )
        for line in [s for s in symbols.splitlines() if "steinel_mesh::" in s][-6:][
            ::-1
        ]:
            print("  ELF", int(line.split()[1], 16), line.split(maxsplit=3)[3][:110])
        usage = sorted(frames(build), reverse=True)
        if not usage:
            raise ValueError("No compiler stack data")
        for size, name in usage:
            if size >= 512 or name.startswith(
                (
                    "handleRequest(",
                    "config_api_(",
                    "config_chunk_(",
                    "load_areas_(",
                    "open_areas(",
                    "setup_areas_(",
                    "publish_areas_(",
                    "commission_api_(",
                    "model_api_(",
                    "property_api_(",
                    "handle_backup_(",
                    "handle_groups_(",
                    "record_(",
                )
            ):
                print("  frame", size, name)
    if failed:
        raise SystemExit("Resource budget exceeded (RAM must decrease, OTA <= 95%)")


if __name__ == "__main__":
    report()
