"""Compare ESPHome's IDF map accounting and actual OTA images with 2.3.0."""
import json
import shlex
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOT = 0x1C0000
BOARDS = {
    "lichtpfad-gateway": ("esp32c3", 157170, 1668288, 90),
    "lichtpfad-wroom-32": ("esp32", 92556, 1545424, 83),
}


def frames(build):
    # Recompile just our handlers with the exact IDF flags. Do not touch build outputs.
    with tempfile.TemporaryDirectory() as temp:
        for entry in json.loads((build / "compile_commands.json").read_text()):
            source = Path(entry["file"])
            if source.name not in {"steinel_web.cpp", "steinel_groups.cpp", "steinel_backup.cpp", "steinel_commission.cpp", "steinel_models.cpp"}:
                continue
            args = shlex.split(entry["command"])
            obj = Path(temp) / source.with_suffix(".o").name
            args[args.index("-o") + 1] = str(obj)
            subprocess.run([*args, "-fstack-usage"], cwd=entry["directory"], check=True)
            for line in obj.with_suffix(".su").read_text().splitlines():
                name, size, _kind = line.split("\t")
                if "SteinelMesh::" in name:
                    yield int(size), name.split("SteinelMesh::", 1)[1][:110]


def report():
    failed = False
    for folder, (target, ram0, ota0, goal) in BOARDS.items():
        build = ROOT / "esphome/.esphome/build" / folder / "build"
        info = json.loads((build / "esp_idf_size.json").read_text())
        # ESP-IDF 6 reports the chip in project_description and memory as a layout list.
        project = json.loads((build / "project_description.json").read_text())
        if project["target"] != target or not list(build.glob("*.map")):
            raise ValueError(f"Missing or mismatched map for {target}")
        ram, = (region["used"] for region in info["layout"] if region["name"] == "DRAM")
        ota = (build / "firmware.ota.bin").stat().st_size
        print(f"{target} RAM {ram0} -> {ram} ({ram-ram0:+}), OTA {ota0} -> {ota} ({ota-ota0:+}), "
              f"{ota/SLOT:.2%} (goal {goal}%), {SLOT-ota} bytes free")
        failed |= ram >= ram0 or ota * 100 > SLOT * 95
        symbols = subprocess.check_output(
            ["nm", "-CS", "--size-sort", build / "firmware.elf"], text=True)
        for line in [s for s in symbols.splitlines() if "steinel_mesh::" in s][-6:][::-1]:
            print("  ELF", int(line.split()[1], 16), line.split(maxsplit=3)[3][:110])
        usage = sorted(frames(build), reverse=True)
        if not usage:
            raise ValueError("No compiler stack data")
        for size, name in usage:
            if size >= 512 or name.startswith(("handleRequest(", "commission_api_(", "model_api_(", "property_api_(", "handle_backup_(", "handle_groups_(", "record_(")):
                print("  frame", size, name)
    if failed:
        raise SystemExit("Resource budget exceeded (RAM must decrease, OTA <= 95%)")


if __name__ == "__main__":
    report()
